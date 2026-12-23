"""Playwright monitor. Read-only unless --monitor is supplied."""
import argparse
from monitoring import ListingError
import os
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
from tracker import BASE, ITEMS, classify, reject_challenge, monitor


def read_page(page, asin, mode):
    response = page.goto(BASE + asin, wait_until="domcontentloaded", timeout=30000)
    dest = urlsplit(page.url)
    reject_challenge(dest.path)
    if dest.hostname not in ("amazon.com.tr", "www.amazon.com.tr") or asin not in dest.path.split("/"):
        raise ValueError("Unexpected redirect")
    if not response or not response.ok:
        delay = response.headers.get("retry-after") if response else None
        try:
            reject_challenge(page.content())
        except ValueError as exc:
            raise ListingError(str(exc), delay) from exc
        raise ListingError(f"HTTP {response.status}" if response else "No response", delay)
    reject_challenge(page.content())
    try:
        page.locator("#add-to-cart-button, #buy-now-button, #outOfStock, "
                     "#outOfStockBuyBox_feature_div, #availability, #captchacharacters"
                     ).filter(visible=True).first.wait_for(timeout=5000)
    except BrowserTimeout:
        pass
    return classify(page.content(), asin, mode)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--monitor", action="store_true")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("PW_CHANNEL") or None)
        context = browser.new_context(locale="tr-TR")
        def read(asin):
            page = context.new_page()
            try:
                return read_page(page, asin, ITEMS[asin][1])
            finally:
                page.close()

        try:
            monitor(dry=not args.monitor, reader=read, spacing=3)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
