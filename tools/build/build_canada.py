#!/usr/bin/env python3
"""Smart Hunt - build the Canada data pack.

Reads the raw government files in data/raw/ca/ (fetched by the
"Fetch Canada data" GitHub job) and writes the compact files the app loads:

  data/ca/occupations.json  one record per NOC 2021 unit group (516)
  data/ca/keywords.json     word statistics used for matching

Sources (see data/ca/SOURCES.md for the credit lines):
  NOC 2021 Version 1.0 - Statistics Canada
  OaSIS 2022 Version 1.0 - Employment and Social Development Canada
  NOC 2016 V1.3 -> NOC 2021 V1.0 and NOC 2016 V1.3 -> SOC 2018 (US)
    correspondence tables - Statistics Canada
  O*NET 31.x Database, software_skills.csv - U.S. Department of Labor,
    Employment and Training Administration (USDOL/ETA), CC BY 4.0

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
    raw = open(path, "rb").read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252")
    rows = list(csv.reader(text.splitlines()))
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


    # --- US O*NET software terms, linked through Statistics Canada crosswalks ---
    # NOC 2021 -> NOC 2016 V1.3 -> SOC 2018 (US) -> O*NET-SOC occupations.
    # These are hints from US data, kept separate from the Canadian fields.
    cw = os.path.join(RAW, "crosswalk")
    onet_dir = os.path.join(ROOT, "data", "raw", "us", "onet")
    onet_version = None
    software_terms = []
    if os.path.isdir(cw) and os.path.isdir(onet_dir):
        n21_to_16 = defaultdict(set)
        for r in read_csv(os.path.join(cw, "noc2016_noc2021.csv")):
            a, b = r.get("NOC 2016 V1.3 Code", ""), r.get("NOC 2021 V1.0 Code", "")
            if a and b:
                n21_to_16[b].add(a)
        n16_to_soc = defaultdict(set)
        partial = set()
        for r in read_csv(os.path.join(cw, "noc2016_soc2018.csv")):
            a = r.get("NOC 2016  Version 1.3 Code") or r.get("NOC 2016 Version 1.3 Code", "")
            soc = r.get("SOC 2018 (US) Code", "")
            if a and soc:
                n16_to_soc[a].add(soc)
                if r.get("Partial"):
                    partial.add((a, soc))
        soc_to_onet = defaultdict(set)
        term_info = {}
        onet_terms = defaultdict(set)
        for r in read_csv(os.path.join(onet_dir, "software_skills.csv")):
            code, term = r["O*NET-SOC Code"], clean(r["Workplace Example"])
            if not term:
                continue
            soc_to_onet[code[:7]].add(code)
            onet_terms[code].add(term)
            info = term_info.setdefault(term, {"cat": clean(r["Element Name"]), "hot": False})
            info["hot"] = info["hot"] or r.get("Hot Technology") == "Y"
        mpath = os.path.join(onet_dir, "manifest.json")
        if os.path.exists(mpath):
            with open(mpath, encoding="utf-8") as f:
                onet_version = json.load(f).get("database_version")
        import math
        links = {}
        support_by_occ = {}
        for code in occ:
            n16 = sorted(n21_to_16.get(code, ()))
            socs = sorted(set().union(*[n16_to_soc[x] for x in n16])) if n16 else []
            onets = sorted(set().union(*[soc_to_onet[s] for s in socs])) if socs else []
            support = defaultdict(int)
            for o in onets:
                for t in onet_terms[o]:
                    support[t] += 1
            links[code] = (n16, socs, onets)
            support_by_occ[code] = support
        # How many Canadian occupations each term is linked to: common office
        # software (Excel, Outlook) is linked to nearly all of them, so it
        # ranks below terms that are distinctive for the occupation.
        term_df = defaultdict(int)
        for support in support_by_occ.values():
            for t in support:
                term_df[t] += 1
        n_occ = len(occ)
        software_terms = []
        index_of = {}

        def term_index(t):
            if t not in index_of:
                index_of[t] = len(software_terms)
                software_terms.append({"t": t, "cat": term_info[t]["cat"], "hot": term_info[t]["hot"],
                                       "occupations": term_df[t]})
            return index_of[t]

        for code, rec in occ.items():
            n16, socs, onets = links[code]
            support = support_by_occ[code]
            def score(t):
                return (support[t] / max(len(onets), 1)) * math.log(n_occ / term_df[t])
            ranked = sorted(support, key=lambda t: (-score(t), not term_info[t]["hot"], t.lower()))
            rec["us_link"] = {
                "noc2016": n16,
                "soc2018": socs,
                "onet": onets,
                "partial": any((x, s) in partial for x in n16 for s in socs),
            }
            # [term index, how many linked O*NET occupations list it], most
            # distinctive first; terms themselves are stored once in software_terms
            rec["software"] = [[term_index(t), support[t]] for t in ranked]
    else:
        print("NOTE: crosswalk or O*NET files missing; software terms skipped")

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
                    "OaSIS 2022 Version 1.0 (Employment and Social Development Canada)",
                    "NOC 2016 V1.3 - NOC 2021 V1.0 and NOC 2016 V1.3 - SOC 2018 (US) correspondence tables (Statistics Canada)",
                    f"O*NET {onet_version or '?'} Database (USDOL/ETA), software_skills, CC BY 4.0"],
        "raw_fetched_at_utc": fetched,
        "normaliser_version": NORMALISER_VERSION,
    }
    with open(os.path.join(OUT, "occupations.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "skill_names": skill_names,
                   "software_terms": software_terms,
                   "occupations": list(occ.values())},
                  f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, "keywords.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "n_occupations": len(occ),
                   "stopwords": sorted(STOPWORDS), "df": dict(sorted(df.items()))},
                  f, ensure_ascii=False, separators=(",", ":"))

    n_titles = sum(len(r["titles"]) for r in occ.values())
    n_duties = sum(len(r["duties"]) for r in occ.values())
    missing = [c for c, r in occ.items() if not r["duties"] or not r["titles"]]
    n_sw = sum(1 for r in occ.values() if r.get("software"))
    print(f"occupations: {len(occ)}  titles: {n_titles}  duties: {n_duties}  terms: {len(df)}  with US software terms: {n_sw}")
    if missing:
        print(f"WARNING: {len(missing)} occupations lack titles or duties: {missing[:10]}")


if __name__ == "__main__":
    main()
