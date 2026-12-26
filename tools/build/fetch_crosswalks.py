#!/usr/bin/env python3
"""Smart Hunt - download the occupation crosswalks and O*NET software terms.

Saves, unchanged:
  data/raw/ca/crosswalk/  Statistics Canada correspondence tables
                          NOC 2016 V1.3 -> NOC 2021 V1.0
                          NOC 2016 V1.3 -> SOC 2018 (US)
  data/raw/us/onet/       O*NET software_skills.csv and occupation_data.csv
plus a manifest.json in each folder (source page, file URL, size, sha256, date).

Run by the "Fetch Canada data" GitHub job. Needs internet access that can
reach statcan.gc.ca and onetcenter.org.
"""
import datetime
import hashlib
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HEAD = {"User-Agent": "smart-hunt-data-fetch (github.com/hemanbab/smart-hunt)"}
NOW = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

# Pages that link to the CSV files we want, and a pattern the CSV link must match.
STATCAN = [
    {
        "key": "noc2016_noc2021",
        "pages": ["https://www.statcan.gc.ca/en/subjects/standard/noc/2021/indexV1"],
        "follow": r"noc2016v1_3-noc2021v1_0",
        "csv": r"noc.?2016.*2021.*\.csv|2016.*2021.*\.csv",
    },
    {
        "key": "noc2016_soc2018",
        "pages": ["https://www.statcan.gc.ca/en/statistical-programs/document/noc2016v1_3-soc2018US"],
        "follow": None,
        "csv": r"noc.*2016.*soc.*2018.*\.csv|soc.*2018.*\.csv",
    },
]


def get(url, binary=False):
    req = urllib.request.Request(url, headers=HEAD)
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    return data if binary else data.decode("utf-8", "replace")


def links(page_url, html):
    found = re.findall(r'href="([^"]+)"', html)
    return [urllib.parse.urljoin(page_url, h) for h in found]


def save(folder, name, data, meta, manifest):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "wb") as f:
        f.write(data)
    manifest["files"].append({"file": name, "bytes": len(data),
                              "sha256": hashlib.sha256(data).hexdigest(), **meta})


def fetch_statcan(report):
    folder = os.path.join(ROOT, "data", "raw", "ca", "crosswalk")
    manifest = {"fetched_at_utc": NOW, "publisher": "Statistics Canada",
                "licence": "Statistics Canada Open Licence", "files": []}
    for item in STATCAN:
        csv_url, source_page = None, None
        pages = list(item["pages"])
        visited = set()
        while pages and not csv_url:
            page = pages.pop(0)
            if page in visited:
                continue
            visited.add(page)
            try:
                html = get(page)
            except Exception as e:
                report.append(f"- {item['key']}: could not open {page}: {e}")
                continue
            for link in links(page, html):
                if re.search(item["csv"], link, re.I) and link.lower().endswith(".csv") and "fra" not in link.lower():
                    csv_url, source_page = link, page
                    break
                if item["follow"] and re.search(item["follow"], link, re.I) and not link.lower().endswith(".csv"):
                    pages.append(link)
        if not csv_url:
            report.append(f"- {item['key']}: FAILED, no CSV link found (looked at {sorted(visited)})")
            continue
        data = get(csv_url, binary=True)
        name = item["key"] + ".csv"
        save(folder, name, data, {"url": csv_url, "source_page": source_page}, manifest)
        report.append(f"- {item['key']}: saved {name} ({len(data)/1e3:.0f} KB) from {csv_url}")
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    return len(manifest["files"]) == len(STATCAN)


def fetch_onet(report):
    folder = os.path.join(ROOT, "data", "raw", "us", "onet")
    page = get("https://www.onetcenter.org/database.html")
    m = re.search(r"dl_files/database/(db_(\d+)_(\d+)_csv)", page)
    if not m:
        report.append("- O*NET: FAILED, could not find the CSV release folder")
        return False
    folder_name, major, minor = m.group(1), m.group(2), m.group(3)
    version = f"{major}.{minor}"
    zurl = f"https://www.onetcenter.org/dl_files/database/{folder_name}.zip"
    z = zipfile.ZipFile(io.BytesIO(get(zurl, binary=True)))
    manifest = {"fetched_at_utc": NOW, "publisher": "O*NET Resource Center, U.S. Department of Labor, Employment and Training Administration",
                "database_version": version, "licence": "CC BY 4.0",
                "zip_url": zurl, "files": []}
    ok = True
    for wanted in ["software_skills.csv", "occupation_data.csv"]:
        members = [n for n in z.namelist() if n.endswith("/" + wanted) or n == wanted]
        if not members:
            report.append(f"- O*NET: FAILED, {wanted} not in {zurl}")
            ok = False
            continue
        data = z.read(members[0])
        save(folder, wanted, data, {"zip_member": members[0]}, manifest)
        report.append(f"- O*NET {version}: saved {wanted} ({len(data)/1e6:.2f} MB)")
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    return ok


def main():
    report = ["## Crosswalks and O*NET"]
    ok1 = fetch_statcan(report)
    ok2 = fetch_onet(report)
    text = "\n".join(report)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    if not (ok1 and ok2):
        sys.exit("Some downloads failed; see the report above.")


if __name__ == "__main__":
    main()
