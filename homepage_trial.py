"""One read-only visit. Stop on a challenge or HTTP failure."""
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
from browser_check import ITEMS, read_page, reject_challenge


def trial(page):
    response = page.goto("https://www.amazon.com.tr/", wait_until="domcontentloaded", timeout=30000)
    dest = urlsplit(page.url)
    reject_challenge(dest.path)
    reject_challenge(page.content())
    if not response or not response.ok:
        raise ValueError(f"Homepage HTTP {response.status}" if response else "No homepage response")
    if dest.hostname not in ("www.amazon.com.tr", "amazon.com.tr") or dest.path != "/":
        raise ValueError("Unexpected homepage redirect")
    try:
        page.locator("#twotabsearchtextbox, input[name=field-keywords]").first.wait_for(timeout=7000)
    except BrowserTimeout:
        reject_challenge(page.content())
        raise ValueError("Homepage search box missing") from None
    print("::notice::Homepage loaded", flush=True)
    for asin, (_, mode, _) in ITEMS.items():
        print(f"Reading {asin}", flush=True)
        try:
            value = read_page(page, asin, mode)
        except ValueError as exc:
            raise ValueError(f"{asin} {exc}") from exc
        label = f"{value / 100:.2f} TL" if isinstance(value, int) else value
        print(f"::notice::{asin} {label}", flush=True)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        try:
            trial(browser.new_page(locale="tr-TR"))
        except ValueError as exc:
            print(f"::error::{exc}")
            raise SystemExit(1)
        finally:
            browser.close()
