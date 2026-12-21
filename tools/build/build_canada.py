#!/usr/bin/env python3
"""Smart Hunt - build the Canada data pack.

Reads the raw government files in data/raw/ca/ (fetched by the
"Fetch Canada data" GitHub job) and writes the compact files the app loads:

  data/ca/occupations.json  one record per NOC 2021 unit group (516)
  data/ca/keywords.json     word statistics used for matching

Sources (see data/ca/SOURCES.md for the credit lines):
  NOC 2021 Version 1.0 - Statistics Canada
  OaSIS 2022 Version 1.0 - Employment and Social Development Canada

Run:  python3 tools/build/build_canada.py
The text normaliser below (normalise/stem) is mirrored in the app's
JavaScript; change both together.
"""
import csv
import json
import os
import re
import sys
from collections import defaultdict, OrderedDict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "raw", "ca")
OUT = os.path.join(ROOT, "data", "ca")
NORMALISER_VERSION = 1

STOPWORDS = set("""
a an and are as at be by for from has have in into is it its of on or other
others such that the their them these this those to with within without may
all some following duties group perform performs e g eg etc also other
related various including include includes according
""".split())


# ---------- text normaliser (keep identical to the app's JS) ----------
def stem(w):
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if w.endswith("sses"):
        return w[:-2]
    if len(w) > 5 and w.endswith("ing"):
        return w[:-3]
    if len(w) > 4 and w.endswith("ed"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def normalise(text):
    """Lowercase, split into words, drop stop words, stem."""
    text = text.lower().replace("&", " and ")
    words = re.split(r"[^a-z0-9+#]+", text)
    return [stem(w) for w in words if w and w not in STOPWORDS and not w.isdigit()]


def terms(text):
    """Single words plus adjacent word pairs."""
    toks = normalise(text)
    return set(toks) | {f"{a} {b}" for a, b in zip(toks, toks[1:])}


# ---------- helpers ----------
def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    header = [h.strip() for h in rows[0]]
    return [dict(zip(header, (c.strip() for c in r))) for r in rows[1:] if any(r)]


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def add_unique(lst, seen, value):
    v = clean(value)
    key = v.lower()
    if v and key not in seen:
        seen.add(key)
        lst.append(v)


def find(folder, prefix):
    for name in sorted(os.listdir(folder)):
        if name.startswith(prefix) and name.endswith(".csv"):
            return os.path.join(folder, name)
    sys.exit(f"Missing raw file starting with '{prefix}' in {folder}")


def main():
    noc_dir = os.path.join(RAW, "noc2021")
    oasis_dir = os.path.join(RAW, "oasis")

    # --- NOC structure: titles, definitions, hierarchy ---
    structure = read_csv(find(noc_dir, "noc-2021-v1.0-classification-structure"))
    names = {r["Code - NOC 2021 V1.0"]: clean(r["Class title"]) for r in structure}
    occ = OrderedDict()
    for r in structure:
        if r["Hierarchical structure"] != "Unit Group":
            continue
        code = r["Code - NOC 2021 V1.0"]
        occ[code] = {
            "noc": code,
            "title": clean(r["Class title"]),
            "teer": int(code[1]),
            "broad": names.get(code[0], ""),
            "major": names.get(code[:2], ""),
            "definition": clean(r["Class definition"]),
            "profiles": [],
            "lead": [],
            "titles": [],
            "duties": [],
            "requirements": [],
            "skills": [],
        }
    seen = {c: {"titles": set(), "duties": set(), "requirements": set(), "lead": set()} for c in occ}

    # --- NOC elements: example titles, duties, requirements ---
    for r in read_csv(find(noc_dir, "noc-2021-v1.0-elements")):
        code = r["Code - NOC 2021 V1.0"]
        if code not in occ:
            continue
        kind = r["Element Type Label English"]
        text = r["Element Description English"]
        if kind in ("Illustrative example(s)", "All examples"):
            add_unique(occ[code]["titles"], seen[code]["titles"], text)
        elif kind == "Main duties":
            if not text.lower().startswith("this group performs"):
                add_unique(occ[code]["duties"], seen[code]["duties"], text)
        elif kind == "Employment requirements":
            add_unique(occ[code]["requirements"], seen[code]["requirements"], text)

    # --- OaSIS: profiles, lead statements, more titles and duties ---
    for r in read_csv(find(oasis_dir, "lead-statement")):
        code = r["OaSIS profile code"][:5]
        if code in occ:
            add_unique(occ[code]["lead"], seen[code]["lead"], r["Lead statement"])
    for r in read_csv(find(oasis_dir, "example-titles")):
        code = r["OaSIS profile code"][:5]
        if code in occ:
            add_unique(occ[code]["titles"], seen[code]["titles"], r["Job title text"])
    for r in read_csv(find(oasis_dir, "main-duties")):
        code = r["OaSIS profile code"][:5]
        if code in occ:
            add_unique(occ[code]["duties"], seen[code]["duties"], r["Main duties"])

    # --- OaSIS skills: 0-5 ratings, averaged over a unit group's profiles ---
    skill_rows = read_csv(find(oasis_dir, "skills"))
    skill_names = [h for h in skill_rows[0].keys() if not h.startswith("OaSIS")]
    sums = defaultdict(lambda: [0.0] * len(skill_names))
    counts = defaultdict(int)
    for r in skill_rows:
        prof = r["OaSIS Code - Final"]
        code = prof[:5]
        if code not in occ:
            continue
        occ[code]["profiles"].append({"code": prof, "label": clean(r["OaSIS Label - Final"])})
        for i, s in enumerate(skill_names):
            try:
                sums[code][i] += float(r[s] or 0)
            except ValueError:
                pass
        counts[code] += 1
    for code, rec in occ.items():
        n = counts.get(code, 0)
        rec["skills"] = [round(v / n, 1) for v in sums[code]] if n else []

    # --- keyword statistics: in how many occupations each term appears ---
    df = defaultdict(int)
    for rec in occ.values():
        text = " ".join(rec["titles"] + rec["duties"] + [rec["title"]])
        for t in terms(text):
            df[t] += 1
    # keep words that appear anywhere, and word pairs seen in 2+ occupations
    df = {t: n for t, n in df.items() if " " not in t or n >= 2}

    os.makedirs(OUT, exist_ok=True)
    manifest_path = os.path.join(RAW, "manifest.json")
    fetched = None
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as f:
            fetched = json.load(f).get("fetched_at_utc")
    meta = {
        "pack": "ca",
        "sources": ["NOC 2021 Version 1.0 (Statistics Canada)",
                    "OaSIS 2022 Version 1.0 (Employment and Social Development Canada)"],
        "raw_fetched_at_utc": fetched,
        "normaliser_version": NORMALISER_VERSION,
    }
    with open(os.path.join(OUT, "occupations.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "skill_names": skill_names,
                   "occupations": list(occ.values())},
                  f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, "keywords.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "n_occupations": len(occ),
                   "stopwords": sorted(STOPWORDS), "df": dict(sorted(df.items()))},
                  f, ensure_ascii=False, separators=(",", ":"))

    n_titles = sum(len(r["titles"]) for r in occ.values())
    n_duties = sum(len(r["duties"]) for r in occ.values())
    missing = [c for c, r in occ.items() if not r["duties"] or not r["titles"]]
    print(f"occupations: {len(occ)}  titles: {n_titles}  duties: {n_duties}  terms: {len(df)}")
    if missing:
        print(f"WARNING: {len(missing)} occupations lack titles or duties: {missing[:10]}")


if __name__ == "__main__":
    main()
