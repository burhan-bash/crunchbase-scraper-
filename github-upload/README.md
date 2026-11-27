# Crunchbase Visible Results Scraper

Collect organization details that are already visible in a Crunchbase results page and save them to a CSV file. The scraper uses your open, signed-in browser tab; it does not sign in for you or unlock data that your Crunchbase account cannot view.

> **Access:** You need a Crunchbase account/session that can view the results you want to collect. A trial may provide access to some results; access depends on what Crunchbase makes available to your account.

## What it does

- Reads the visible organization rows and column headers from your current Crunchbase results page.
- Keeps each value under its matching visible column header.
- Waits for the results grid to render before collecting rows and pauses between pages.
- Saves all pages from one run in one CSV, updating it after each page.
- Gives each run a date-and-time filename so an earlier run’s CSV is not replaced.
- Lets you choose how many pages to collect. Enter `0` to continue until there is no next page.

The columns and values depend on the results page you have open. This tool collects what is visible; it does not open every organization profile to retrieve additional hidden details.

## What you need

- A computer with Python 3 installed.
- Google Chrome with a Crunchbase results page open and signed in.
- Access to the results you want to collect.
- The Python packages listed in [`requirements.txt`](./requirements.txt).

The current browser connection setup is configured for this project's existing local Chrome debugging session. The included local Node runtime path is for macOS Intel; people on other systems may need to adjust the local setup before running the scraper.

## Setup

1. Download or clone this project to your computer.
2. Open a terminal in the project folder.
3. Install the required Python package:

   ```bash
   python3 -m pip install -r requirements.txt
   ```

4. Start Chrome in remote debugging mode on port `9222`, sign in to Crunchbase, and open the filtered results page you want to collect. Keep that Chrome window open while the scraper runs.

   The way to start Chrome in debugging mode depends on your operating system. The scraper connects to the existing browser; it does not launch or sign in to Chrome itself.

## Run it

In the project folder, run:

```bash
python3 upgraded_crunchbase_scraper.py
```

When asked:

```text
How many pages do you want to scrape? (Enter 0 for all pages):
```

Enter a positive number to collect that many pages, or `0` to continue until Crunchbase has no next page. Negative numbers and non-numeric answers are rejected.

Keep the browser on the first page of the results before starting. The scraper follows the page's Next control. It waits between pages, so a full run can take time.

## Find your CSV

The CSV is saved in the same folder as the script. Its name includes the run's local date, time, and UTC offset, for example:

```text
crunchbase_results_2026-11-27_15-10-51_+0500.csv
```

All pages from that run are saved in this one file. The scraper saves after each page, so results collected so far remain available if the run stops early. A later run creates a different dated file.

The CSV contains the visible Crunchbase column headers and values, plus `Page Number` and `Organization Profile URL` columns. Open it in Excel, Google Sheets, or another spreadsheet program.

## Example

This screenshot shows the Crunchbase results page. The sample CSV shows how the visible rows and columns are saved, with each value kept under its matching header.

![Example Crunchbase results page](docs/crunchbase-results-example.png)

[Open or download the sample CSV](examples/scrape-example.csv).

## Troubleshooting

### “No Crunchbase tab found”

Make sure Chrome is running with remote debugging enabled, the Crunchbase page is open in that Chrome window, and the browser connection endpoint is available on port `9222`.

### The scraper reports an access challenge

Complete any Crunchbase verification in the browser yourself. The scraper does not bypass CAPTCHA, access challenges, or account restrictions.

### Fewer than 50 rows are collected

Confirm the results page finished loading and that the browser is showing the expected page before starting. The final results page may contain fewer than 50 organizations.

## Responsible use

Use this tool only with data your Crunchbase account is allowed to view and collect. Follow Crunchbase's terms and your organization's privacy and data-handling rules. Do not publish scraped personal or confidential data in this repository.

## Using this with AI coding assistants

The scraper is a Python program and can be run without an AI assistant. Reusable instructions are included in [`skills/crunchbase-visible-results/SKILL.md`](skills/crunchbase-visible-results/SKILL.md). Assistants differ in how they install skills, so use that assistant's instructions to add this skill; the Python scraper and README remain usable on their own.
