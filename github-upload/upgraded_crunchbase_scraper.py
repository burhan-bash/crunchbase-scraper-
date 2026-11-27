"""Scrape visible organization results from the active, signed-in Crunchbase tab."""

from __future__ import annotations

import csv
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

from playwright.sync_api import Browser, Page, sync_playwright

PAGE_DELAY_MS = 7_000
EXPECTED_ROWS_PER_PAGE = 50
GRID_LOAD_TIMEOUT_MS = 30_000
OUTPUT_DIR = Path(__file__).parent
RUN_STARTED_AT = datetime.now().astimezone()
RUN_TIMESTAMP = RUN_STARTED_AT.strftime("%Y-%m-%d_%H-%M-%S_%z")
OUTPUT_CSV = OUTPUT_DIR / f"crunchbase_results_{RUN_TIMESTAMP}.csv"
if OUTPUT_CSV.exists():
    run_suffix = 2
    while (OUTPUT_DIR / f"crunchbase_results_{RUN_TIMESTAMP}_{run_suffix}.csv").exists():
        run_suffix += 1
    OUTPUT_CSV = OUTPUT_DIR / f"crunchbase_results_{RUN_TIMESTAMP}_{run_suffix}.csv"
CSV_METADATA_COLUMNS = ["Page Number", "Organization Profile URL"]


def prompt_page_limit() -> int:
    while True:
        value = input(
            "How many pages do you want to scrape? (Enter 0 for all pages): "
        ).strip()
        try:
            page_limit = int(value)
        except ValueError:
            print("Please enter a non-negative whole number.")
            continue
        if page_limit < 0:
            print("Please enter a non-negative whole number.")
            continue
        return page_limit


def find_crunchbase_page(browser: Browser) -> Page:
    for context in browser.contexts:
        for page in reversed(context.pages):
            host = urlparse(page.url).hostname or ""
            if host in {"crunchbase.com", "www.crunchbase.com"}:
                return page
    raise RuntimeError(
        "No Crunchbase tab found. Open your filtered results in the signed-in, "
        "remote-debugging Chrome window first."
    )


def check_for_access_challenge(page: Page) -> None:
    body = page.locator("body").inner_text().lower()
    if re.search(r"access denied|verify you are human|captcha|unusual traffic", body):
        raise RuntimeError(
            "Crunchbase presented an access challenge. Stop here; this script "
            "does not bypass challenges or access controls."
        )


def has_enabled_next_page(page: Page) -> bool:
    selectors = [
        "button[aria-label*='next' i]",
        "a[aria-label*='next' i]",
        "[role='button'][aria-label*='next' i]",
        "button[title*='next' i]",
        "a[title*='next' i]",
    ]
    for selector in selectors:
        controls = page.locator(selector)
        for index in range(controls.count()):
            control = controls.nth(index)
            if (
                control.is_visible()
                and control.is_enabled()
                and control.get_attribute("aria-disabled") != "true"
            ):
                return True

    next_button = page.get_by_role("button", name=re.compile(r"^next(?: page)?$", re.I))
    return any(
        next_button.nth(index).is_visible() and next_button.nth(index).is_enabled()
        for index in range(next_button.count())
    )


def wait_for_page_rows(page: Page) -> int:
    """Wait for the paged Crunchbase grid to finish rendering its result rows."""
    locator = page.locator("grid-row")
    has_next = has_enabled_next_page(page)
    deadline_ms = GRID_LOAD_TIMEOUT_MS
    last_count = -1
    stable_polls = 0
    elapsed_ms = 0

    while elapsed_ms < deadline_ms:
        count = locator.count()
        if count >= EXPECTED_ROWS_PER_PAGE:
            return count

        if count == last_count and count > 0:
            stable_polls += 1
        else:
            stable_polls = 0
        last_count = count

        # The last page may legitimately contain fewer than 50 organizations.
        # Wait for its row count to stop changing rather than rejecting it.
        if not has_next and stable_polls >= 4:
            return count

        page.wait_for_timeout(500)
        elapsed_ms += 500

    if has_next:
        raise TimeoutError(
            f"Crunchbase rendered {last_count} of {EXPECTED_ROWS_PER_PAGE} expected "
            "organization rows before the page-load timeout."
        )
    if last_count > 0:
        return last_count
    raise TimeoutError("Crunchbase did not render any organization rows.")


def scrape_current_page(
    page: Page, page_number: int
) -> tuple[list[dict[str, str | int]], list[str]]:
    page.locator("a[href*='/organization/']").first.wait_for(
        state="visible", timeout=30_000
    )
    rendered_rows = wait_for_page_rows(page)
    print(f"Grid ready: {rendered_rows} organization rows rendered.")

    # Crunchbase renders its results as custom GRID-* elements (not <table>
    # rows/cells or ARIA grid roles). Match each header and cell by its stable
    # column-id class, never by the order of text fragments in the row.
    grid = page.evaluate(
        """() => {
          const clean = value => (value || '').replace(/\\s+/g, ' ').trim();
          const columnId = element => [...element.classList]
            .find(name => name.startsWith('column-id-'))
            ?.slice('column-id-'.length) || '';
          const headers = [...document.querySelectorAll('grid-column-header')]
            .filter(element => !element.classList.contains('select-header') &&
                               !element.classList.contains('add-column-header'))
            .map(element => {
              const main = clean(element.querySelector('.main-content')?.innerText || element.innerText);
              const suffix = clean(element.querySelector('.suffix')?.innerText);
              return {id: columnId(element), label: suffix ? `${main}\\n${suffix}` : main};
            })
            .filter(header => header.id && header.label);
          const rows = [...document.querySelectorAll('grid-row')].map(row => {
            const cells = {};
            for (const cell of row.querySelectorAll(':scope > grid-cell')) {
              const id = columnId(cell);
              if (!id || id === 'select' || id === 'add_column') continue;
              let value = clean(cell.innerText);
              if (id === 'website') {
                const website = [...cell.querySelectorAll('a[href]')]
                  .map(link => link.href)
                  .find(href => {
                    if (!/^https?:\\/\\//i.test(href)) return false;
                    const host = new URL(href).hostname.toLowerCase();
                    return host !== 'crunchbase.com' && !host.endsWith('.crunchbase.com');
                  });
                if (website) value = website;
              }
              cells[id] = value;
            }
            const orgLink = row.querySelector('grid-cell.column-id-identifier a[href*="/organization/"]') ||
                            row.querySelector('a[href*="/organization/"]');
            return {organizationUrl: orgLink?.href || '', cells};
          }).filter(row => row.organizationUrl);
          return {headers, rows};
        }"""
    )

    if not grid["headers"]:
        raise RuntimeError(
            "Crunchbase result headers were not found. Expected its GRID-COLUMN-HEADER structure."
        )

    headers_by_id: dict[str, str] = {}
    used_labels: set[str] = set()
    for header in grid["headers"]:
        label = header["label"]
        if label in used_labels:
            suffix = 2
            while f"{label} ({suffix})" in used_labels:
                suffix += 1
            label = f"{label} ({suffix})"
        headers_by_id[header["id"]] = label
        used_labels.add(label)

    seen: set[str] = set()
    results: list[dict[str, str | int]] = []

    for row in grid["rows"]:
        url = urljoin(page.url, row["organizationUrl"])
        parsed = urlparse(url)
        if parsed.hostname not in {"crunchbase.com", "www.crunchbase.com"}:
            continue
        if not parsed.path.startswith("/organization/"):
            continue

        canonical_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        if canonical_url in seen:
            continue
        seen.add(canonical_url)
        record: dict[str, str | int] = {
            "Page Number": page_number,
            "Organization Profile URL": canonical_url,
        }
        for column_id, label in headers_by_id.items():
            record[label] = row["cells"].get(column_id, "")
        results.append(record)

    return results, list(headers_by_id.values())


def click_next_page(page: Page) -> bool:
    selectors = [
        "button[aria-label*='next' i]:not([disabled])",
        "a[aria-label*='next' i]",
        "[role='button'][aria-label*='next' i]:not([aria-disabled='true'])",
        "button[title*='next' i]:not([disabled])",
        "a[title*='next' i]",
    ]
    for selector in selectors:
        controls = page.locator(selector)
        for index in range(controls.count()):
            control = controls.nth(index)
            if control.is_visible() and control.is_enabled():
                before = page.locator("a[href*='/organization/']").evaluate_all(
                    "links => links.map(link => link.href).join('|')"
                )
                control.click()
                page.wait_for_function(
                    "previous => { const links = [...document.querySelectorAll("
                    "\"a[href*='/organization/']\")].map(link => link.href).join('|'); "
                    "return links && links !== previous; }",
                    arg=before,
                    timeout=20_000,
                )
                return True

    # Also support a visible button whose accessible name is simply “Next”.
    next_button = page.get_by_role("button", name=re.compile(r"^next(?: page)?$", re.I))
    for index in range(next_button.count()):
        button = next_button.nth(index)
        if button.is_visible() and button.is_enabled():
            before = page.locator("a[href*='/organization/']").evaluate_all(
                "links => links.map(link => link.href).join('|')"
            )
            button.click()
            page.wait_for_function(
                "previous => { const links = [...document.querySelectorAll("
                "\"a[href*='/organization/']\")].map(link => link.href).join('|'); "
                "return links && links !== previous; }",
                arg=before,
                timeout=20_000,
            )
            return True

    return False


def load_master_csv() -> tuple[dict[str, dict[str, str | int]], list[str]]:
    """Load the canonical CSV so each new scrape updates one row per organization."""
    if not OUTPUT_CSV.exists() or OUTPUT_CSV.stat().st_size == 0:
        return {}, []

    with OUTPUT_CSV.open("r", newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        headers = reader.fieldnames or []
        rows = list(reader)

    if "Organization Profile URL" not in headers:
        if rows:
            raise ValueError(
                f"{OUTPUT_CSV.name} contains rows in the old schema. "
                "Move that file aside before starting the new master CSV."
            )
        return {}, []

    table_headers = [
        header for header in headers if header not in CSV_METADATA_COLUMNS
    ]
    records: dict[str, dict[str, str | int]] = {}
    for row in rows:
        profile_url = (row.get("Organization Profile URL") or "").strip()
        if profile_url:
            records[profile_url] = {
                key: value or "" for key, value in row.items() if key is not None
            }
    return records, table_headers


def save_csv(
    records: dict[str, dict[str, str | int]], table_headers: list[str]
) -> None:
    columns = [*CSV_METADATA_COLUMNS, *table_headers]
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            newline="",
            encoding="utf-8-sig",
            dir=OUTPUT_CSV.parent,
            prefix=f".{OUTPUT_CSV.name}.",
            suffix=".tmp",
            delete=False,
        ) as output:
            temporary_path = Path(output.name)
            writer = csv.DictWriter(output, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(records.values())
        os.replace(temporary_path, OUTPUT_CSV)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()


def main() -> int:
    page_limit = prompt_page_limit()

    # Playwright's bundled driver uses a newer Node build that needs macOS 13.5+.
    # Prefer the compatible Node 22 runtime installed locally for this workspace.
    local_node = (
        Path(__file__).parent
        / ".tools"
        / "node-v22.23.5-darwin-x64"
        / "bin"
        / "node"
    )
    if local_node.is_file():
        os.environ.setdefault("PLAYWRIGHT_NODEJS_PATH", str(local_node))

    endpoint = os.environ.get(
        "PLAYWRIGHT_CDP_ENDPOINT", "http://127.0.0.1:9222"
    )
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(endpoint)
            page = find_crunchbase_page(browser)
            master_records, all_table_headers = load_master_csv()
            print(
                f"Loaded {len(master_records)} existing organizations from {OUTPUT_CSV}."
            )
            page_count = 0
            while page_limit == 0 or page_count < page_limit:
                page_number = page_count + 1
                check_for_access_challenge(page)
                page_records, table_headers = scrape_current_page(page, page_number)
                if not page_records:
                    print(f"No organization results found on page {page_number}; stopping.")
                    break

                for header in table_headers:
                    if header not in all_table_headers:
                        all_table_headers.append(header)
                for incoming in page_records:
                    profile_url = str(incoming["Organization Profile URL"])
                    record = master_records.setdefault(profile_url, {})
                    for key, value in incoming.items():
                        # Keep earlier populated fields if a later page/run has
                        # an empty cell, while refreshing page metadata.
                        if key in CSV_METADATA_COLUMNS or value != "" or key not in record:
                            record[key] = value
                page_count = page_number
                save_csv(master_records, all_table_headers)
                print(
                    f"Page {page_number}: captured {len(page_records)} organizations; "
                    f"master file now has {len(master_records)} unique organizations."
                )

                if page_limit != 0 and page_count >= page_limit:
                    break

                # A fixed pause limits request rate; no stealth or randomized behavior.
                page.wait_for_timeout(PAGE_DELAY_MS)
                if not click_next_page(page):
                    print("No enabled Next page control found; stopping at the last available page.")
                    break

            print(
                f"Saved {len(master_records)} unique organizations across "
                f"{page_count} page(s) to {OUTPUT_CSV}"
            )
            browser.close()
        return 0
    except Exception as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
