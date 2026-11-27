---
name: crunchbase-visible-results
description: Use when someone wants to collect organization rows and visible columns from an already-open Crunchbase results page with this repository's Python scraper.
---

# Crunchbase Visible Results Scraper

Help the user collect the Crunchbase organization results that are already visible in their signed-in browser and save them to a dated CSV.

## Before running

1. Confirm the user has opened the desired Crunchbase results page in the browser session used by this scraper and can view the data with their own account.
2. Explain that the scraper reads the visible results grid. It does not create a Crunchbase account, unlock unavailable data, or open each organization profile for hidden details.
3. Do not bypass CAPTCHA, verification, access challenges, or account restrictions. If one appears, stop and ask the user to resolve it in the browser.
4. Do not change the browser connection setup while making unrelated scraper improvements. The browser connection is a known working part of this project.

## Run

From the repository root, install the Python dependency if needed:

```bash
python3 -m pip install -r requirements.txt
```

Then run:

```bash
python3 upgraded_crunchbase_scraper.py
```

When prompted for a page count, a positive number limits the run to that many pages; `0` continues until the results page has no Next page. Let the user choose the page count. Keep the browser open while the scraper runs.

## Results and troubleshooting

- The scraper writes one CSV per run in the repository folder. The filename includes the local date and time; the CSV itself has no extra timestamp column.
- It saves after each page, and pauses between pages. A full run can take a while.
- The visible Crunchbase headers determine the data columns. The CSV also has `Page Number` and `Organization Profile URL` metadata columns.
- If no Crunchbase tab is found, confirm the expected remote-debugging browser session is open and contains the results tab. Do not replace the CDP connection behavior as a first troubleshooting step.
- If rows are missing, check that the page finished loading and that the intended results page is open. Report the actual captured count; do not claim every result was captured unless the run confirms it.
- Never include a user's full scrape exports in a public repository. Use only a deliberately selected, safe example file.
