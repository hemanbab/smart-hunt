# Data sources — Canada pack

Smart Hunt's Canada data is built from Government of Canada open data, plus software terms from the US O\*NET database. The raw files are kept unchanged in `data/raw/`, each folder with a `manifest.json` recording where and when each file was downloaded. `tools/build/build_canada.py` turns them into the files in this folder.

## National Occupational Classification (NOC) 2021 Version 1.0
- Publisher: Statistics Canada
- Dataset: https://open.canada.ca/data/en/dataset/1feee3b5-8068-4dbb-b361-180875837593
- Licence: Statistics Canada Open Licence — https://www.statcan.gc.ca/en/reference/licence
- Credit: Adapted from Statistics Canada, National Occupational Classification (NOC) 2021 Version 1.0. This does not constitute an endorsement by Statistics Canada of this product.

## NOC correspondence tables
- Correspondence Table: NOC 2016 V1.3 to NOC 2021 V1.0 based on GSIM; Correspondence Tables NOC 2016 Version 1.3 – SOC 2018 (US)
- Publisher: Statistics Canada — https://www.statcan.gc.ca/en/subjects/standard/noc/2021/indexV1 and https://www.statcan.gc.ca/en/statistical-programs/document/noc2016v1_3-soc2018US
- Licence: Statistics Canada Open Licence
- Credit: Adapted from Statistics Canada, NOC 2016 V1.3 – NOC 2021 V1.0 and NOC 2016 V1.3 – SOC 2018 (US) correspondence tables. This does not constitute an endorsement by Statistics Canada of this product.

## Occupational and Skills Information System (OaSIS) 2022 Version 1.0
- Publisher: Employment and Social Development Canada
- Dataset: https://open.canada.ca/data/en/dataset/eeb3e442-9f19-4d12-8b38-c488fe4f6e5e
- Licence: Open Government Licence – Canada — https://open.canada.ca/en/open-government-licence-canada
- Credit: Contains information licensed under the Open Government Licence – Canada.

## O\*NET Database (software terms)
- File used: software_skills.csv from the O\*NET Database download (version recorded in `data/raw/us/onet/manifest.json`)
- Licence: Creative Commons Attribution 4.0 International — https://creativecommons.org/licenses/by/4.0/ (see https://www.onetcenter.org/license_db.html)
- Credit: This product includes information from the O\*NET Database by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA). Used under the CC BY 4.0 license. O\*NET® is a trademark of USDOL/ETA. Smart Hunt has modified all or some of this information. USDOL/ETA has not approved, endorsed, or tested these modifications.

## What was changed
- NOC 2021 and OaSIS: joined by occupation code; spacing trimmed; duplicate titles and duties removed; the "This group performs some or all of the following duties" lead-in lines dropped; OaSIS skill ratings averaged across the profiles within each NOC unit group; only the fields the app uses are kept. No wording is rewritten.
- O\*NET software terms: attached to Canadian NOC 2021 occupations through the chain NOC 2021 → NOC 2016 V1.3 → SOC 2018 (US) → O\*NET-SOC occupations, using the Statistics Canada tables above. For each Canadian occupation, Smart Hunt keeps every linked term, counts how many of the linked US occupations list it, and orders the terms so that ones distinctive to the occupation come before ones used almost everywhere (such as office software). US occupations are not identical to Canadian ones, so these terms are hints, shown separately from the Canadian data. Links flagged "Partial" by Statistics Canada are marked in the data (`us_link.partial`). Term wording is not changed.
