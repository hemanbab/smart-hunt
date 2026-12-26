#!/usr/bin/env python3
"""Smart Hunt research test: does meaning-based matching (embeddings) find the
right NOC occupation for resume-style lines better than keyword matching?

Test lines are invented examples, written to avoid the official wording.
For each line, both methods rank all 516 NOC occupations; a "hit" is when an
expected occupation is in the top 5. Reports per-line results and totals.
Saves nothing. Run by the "Embedding test" GitHub job.
"""
import json, math, os, re, sys, time
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "build"))
from build_canada import terms  # same text normaliser as the converter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TESTS = [
    ("Designed suspension components in CATIA and validated them with FEA", {"21301", "22301"}),
    ("Ran launch-readiness gate reviews with suppliers before production start", {"21301", "21321", "22301", "22302"}),
    ("Assessed patients, gave medications and updated care plans on a busy ward", {"31301", "32101"}),
    ("Wired residential panels and installed lighting circuits to code", {"72200"}),
    ("Prepared month-end statements and reconciled the general ledger", {"11100", "12200"}),
    ("Hauled freight across provinces and kept my daily logbook", {"73300"}),
    ("Prepped ingredients and cooked menu items during dinner rush", {"63200", "62200"}),
    ("Picked, packed and loaded customer orders in a distribution centre", {"75101", "14400"}),
    ("Built REST APIs and deployed microservices to the cloud", {"21231", "21232", "21234"}),
    ("Taught grade 10 science and marked lab reports", {"41220"}),
    ("Handled inbound calls and sorted out billing complaints", {"64400", "64409"}),
    ("Helped shoppers find products and kept the sales floor stocked", {"64100", "65102"}),
]
TOP = 5


def load():
    d = json.load(open(os.path.join(ROOT, "data", "ca", "occupations.json"), encoding="utf-8"))
    return d["occupations"]


def keyword_rank(occs, line):
    df = defaultdict(int)
    docs = {}
    for o in occs:
        t = terms(" ".join([o["title"]] + o["titles"] + o["duties"]))
        docs[o["noc"]] = t
        for x in t:
            df[x] += 1
    n = len(occs)
    q = terms(line)
    scores = {c: sum(math.log(n / df[x]) for x in q if x in t) for c, t in docs.items()}
    return sorted(scores, key=lambda c: -scores[c])


def embed_rank(model, occs, line, cache):
    import numpy as np
    if "texts" not in cache:
        texts, owner = [], []
        for o in occs:
            for t in [o["title"]] + o["duties"]:
                texts.append(t)
                owner.append(o["noc"])
        t0 = time.time()
        vecs = np.array(list(model.embed(texts)))
        cache.update(texts=texts, owner=owner,
                     vecs=vecs / np.linalg.norm(vecs, axis=1, keepdims=True),
                     secs=time.time() - t0)
    q = np.array(list(model.embed([line])))[0]
    q = q / np.linalg.norm(q)
    sims = cache["vecs"] @ q
    best = {}
    for s, c in zip(sims, cache["owner"]):
        if s > best.get(c, -1):
            best[c] = float(s)
    return sorted(best, key=lambda c: -best[c])


def main():
    from fastembed import TextEmbedding
    occs = load()
    title = {o["noc"]: o["title"] for o in occs}
    out = ["# Embedding test", "", f"{len(TESTS)} test lines; hit = an expected occupation in the top {TOP}.", ""]
    methods = {"keywords": None,
               "all-MiniLM-L6-v2": "sentence-transformers/all-MiniLM-L6-v2",
               "bge-small-en-v1.5": "BAAI/bge-small-en-v1.5"}
    results = {}
    rankings = {}
    for name, model_id in methods.items():
        model, cache = (TextEmbedding(model_name=model_id), {}) if model_id else (None, {})
        rows, hits = [], 0
        for line, expected in TESTS:
            ranked = keyword_rank(occs, line) if model is None else embed_rank(model, occs, line, cache)
            rankings.setdefault(name, []).append(ranked)
            top = ranked[:TOP]
            hit = bool(expected & set(top))
            hits += hit
            first = next((i + 1 for i, c in enumerate(ranked) if c in expected), None)
            rows.append((line, hit, first, top[0]))
        results[name] = (hits, rows, cache.get("secs"))
    # Hybrid: reciprocal rank fusion of keywords + each embedding model
    for emb in ["all-MiniLM-L6-v2", "bge-small-en-v1.5"]:
        name = f"keywords + {emb}"
        rows, hits = [], 0
        for i, (line, expected) in enumerate(TESTS):
            score = defaultdict(float)
            for m in ["keywords", emb]:
                for r, c in enumerate(rankings[m][i]):
                    score[c] += 1 / (60 + r + 1)
            ranked = sorted(score, key=lambda c: -score[c])
            top = ranked[:TOP]
            hit = bool(expected & set(top))
            hits += hit
            first = next((k + 1 for k, c in enumerate(ranked) if c in expected), None)
            rows.append((line, hit, first, top[0]))
        results[name] = (hits, rows, None)
    out.append("| Method | Hits (top 5) | Time to embed 6,300 official lines |")
    out.append("|---|---|---|")
    for name, (hits, rows, secs) in results.items():
        out.append(f"| {name} | {hits} of {len(TESTS)} | {'-' if secs is None else f'{secs:.0f} s'} |")
    out.append("")
    out.append("| Test line | " + " | ".join(results) + " |")
    out.append("|---|" + "---|" * len(results))
    for i, (line, expected) in enumerate(TESTS):
        cells = []
        for name in results:
            _, rows, _ = results[name]
            _, hit, first, top1 = rows[i]
            cells.append(f"{'✓' if hit else '✗'} rank {first}; #1 {title[top1][:28]}")
        out.append(f"| {line[:60]} | " + " | ".join(cells) + " |")
    text = "\n".join(out)
    print(text)
    s = os.environ.get("GITHUB_STEP_SUMMARY")
    if s:
        open(s, "a", encoding="utf-8").write(text + "\n")


if __name__ == "__main__":
    main()
