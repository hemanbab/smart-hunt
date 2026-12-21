# Data sources — Canada pack

Smart Hunt's Canada data is built from two Government of Canada open datasets. The raw files are kept unchanged in `data/raw/ca/`, with a `manifest.json` recording where and when each was downloaded. `tools/build/build_canada.py` turns them into the files in this folder.

## National Occupational Classification (NOC) 2021 Version 1.0
- Publisher: Statistics Canada
- Dataset: https://open.canada.ca/data/en/dataset/1feee3b5-8068-4dbb-b361-180875837593
- Licence: Statistics Canada Open Licence — https://www.statcan.gc.ca/en/reference/licence
- Credit: Adapted from Statistics Canada, National Occupational Classification (NOC) 2021 Version 1.0. This does not constitute an endorsement by Statistics Canada of this product.

## Occupational and Skills Information System (OaSIS) 2022 Version 1.0
- Publisher: Employment and Social Development Canada
- Dataset: https://open.canada.ca/data/en/dataset/eeb3e442-9f19-4d12-8b38-c488fe4f6e5e
- Licence: Open Government Licence – Canada — https://open.canada.ca/en/open-government-licence-canada
- Credit: Contains information licensed under the Open Government Licence – Canada.

## What was changed
The build script joins the two datasets by occupation code, trims spacing, removes duplicate titles and duties, drops the "This group performs some or all of the following duties" lead-in lines, averages OaSIS skill ratings across the profiles within each NOC unit group, and keeps only the fields the app uses. No wording is rewritten.
