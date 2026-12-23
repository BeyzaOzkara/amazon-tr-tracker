"""Read-only Chromium trial. No credentials or tracker state required."""
import os
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
from tracker import BASE, ITEMS, classify, reject_challenge


def read_page(page, asin, mode):
    response = page.goto(BASE + asin, wait_until="domcontentloaded", timeout=30000)
    dest = urlsplit(page.url)
    reject_challenge(dest.path)
    if dest.hostname not in ("amazon.com.tr", "www.amazon.com.tr") or asin not in dest.path.split("/"):
        raise ValueError("Unexpected redirect")
    if not response or not response.ok:
        reject_challenge(page.content())
        raise ValueError(f"HTTP {response.status}" if response else "No response")
    reject_challenge(page.content())
    try:
        page.locator("#add-to-cart-button, #buy-now-button, #outOfStock, "
                     "#outOfStockBuyBox_feature_div, #availability, #captchacharacters"
                     ).filter(visible=True).first.wait_for(timeout=5000)
    except BrowserTimeout:
        pass
    return classify(page.content(), asin, mode)


def main():
    failed = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("PW_CHANNEL") or None)
        context = browser.new_context(locale="tr-TR")
        for asin, (_, mode, _) in ITEMS.items():
            page = context.new_page()
            try:
                result = read_page(page, asin, mode)
                label = f"{result / 100:.2f} TL" if isinstance(result, int) else result
                print(f"::notice::{asin} {label}", flush=True)
            except Exception as exc:
                failed += 1
                reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                print(f"::error::{asin} {reason}", flush=True)
            finally:
                page.close()
        browser.close()
    if failed:
        raise SystemExit(f"{failed} of {len(ITEMS)} checks failed")


if __name__ == "__main__":
    main()
