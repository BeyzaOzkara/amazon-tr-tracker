import argparse
import monitoring as health
import json
import os
import re
import time
from urllib.error import HTTPError
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from watchlist import BASE, load

ITEMS = load()
LABEL = "apex-pricetopay-accessibility-label"
SELLER = "sellerProfileTriggerId"
MERCHANT = "merchant-info"
HEALTH = Path("monitor-health.json")


def reject_challenge(html):
    if re.search(r"validateCaptcha|opfcaptcha\.amazon|id=['\"]captchacharacters|<title>Robot Check", html, re.I):
        raise ValueError("CAPTCHA challenge. Stock unknown.")


def amazon_seller(seller, merchant):
    name = " ".join(" ".join(seller).casefold().split())
    if name:
        return name == "amazon.com.tr"
    text = " ".join(" ".join(merchant).casefold().split())
    if re.search(r"^amazon\.com\.tr tarafından satılır|^ships from and sold by amazon\.com\.tr", text):
        return True
    raise ValueError("Cannot verify seller")


class Product(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = {"productTitle": [], "outOfStockBuyBox_feature_div": [], "unavailableMessage_feature_div": [], "availability": [], "availabilityInsideBuyBox_feature_div": []}
        self.fields[LABEL] = []
        self.fields["mainPrice"] = []
        self.fields.update({SELLER: [], MERCHANT: []})
        self.stack = []
        self.buy = False
        self.asin = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        key = a.get("id")
        classes = (a.get("class") or "").split()
        if "priceToPay" in classes and "a-price" in classes:
            key = "priceWrapper"
        if "a-offscreen" in classes and any(k == "priceWrapper" for _, k, _ in self.stack):
            key = "mainPrice"
        hidden = ("hidden" in a or "aok-hidden" in a.get("class", "").split()
                  or "display:none" in a.get("style", "").replace(" ", "")
                  or any(h for _, _, h in self.stack))
        if key == "ASIN":
            self.asin = a.get("value")
        if (key in ("add-to-cart-button", "buy-now-button") and not hidden
                and "disabled" not in a and a.get("aria-disabled") != "true"):
            self.buy = True
        if tag not in "area base br col embed hr img input link meta param source track wbr".split():
            self.stack.append((tag, key, hidden))

    def handle_endtag(self, tag):
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.stack and not self.stack[-1][2] and self.stack[-1][0] not in ("script", "style"):
            for _, key, _ in self.stack:
                if key in self.fields:
                    self.fields[key].append(data)


def classify(html, asin, mode):
    reject_challenge(html)
    p = Product()
    p.feed(html)
    if p.asin and p.asin != asin:
        raise ValueError("Redirected to a different product")
    if not "".join(p.fields["productTitle"]).strip():
        raise ValueError("Missing or unexpected product page")
    seller, merchant = p.fields.pop(SELLER), p.fields.pop(MERCHANT)
    primary = " ".join(p.fields.pop(LABEL)).strip()
    prices = primary or " ".join(p.fields["mainPrice"])
    del p.fields["mainPrice"]
    if mode == "price":
        amounts = set(re.findall(r"(?<![\d.])(\d{1,3}(?:\.\d{3})+|\d+),(\d{2})\s*(?:TL|₺)", prices))
        if len(amounts) == 1 and p.buy:
            whole, fraction = amounts.pop()
            return int(whole.replace(".", "") + fraction)
        if p.buy:
            raise ValueError("No unambiguous main TRY price")
    status = " ".join(" ".join(p.fields[k]) for k in list(p.fields)[1:])
    status = " ".join(status.lower().replace("\u0307", "").split())
    negative = re.search(r"stokta (?:yok|bulunmuyor|mevcut değil)|şu anda mevcut değil|tükendi|currently unavailable|out of stock|geçici olarak temin edilemiyor", status)
    positive = re.search(r"\bstokta\b|\bin stock\b|son \d+ ürün|kargoya verilir", status)
    if negative and not p.buy:
        return "out"
    if re.search(r"ön sipariş|pre.?order|stokta olacak|henüz satışa sunulmadı", status):
        return "out"
    if mode == "stock" and positive and p.buy and not negative:
        if os.getenv("AMAZON_ONLY", "").lower() == "true" and not amazon_seller(seller, merchant):
            return "third-party"
        return "in"
    raise ValueError("Unclear stock or purchase controls. Check the listing manually.")


def check(asin):
    try:
        return fetch(asin)
    except HTTPError as exc:
        if exc.code not in (502, 503, 504):
            raise
        delay = (exc.headers or {}).get("Retry-After", "12").strip()
        if not delay.isdecimal() or int(delay) > 20:
            raise
        seconds = max(12, int(delay))
        print(f"{asin}: HTTP {exc.code}. Retrying once in {seconds}s.", flush=True)
        time.sleep(seconds)
    return fetch(asin)


def fetch(asin):
    req = Request(BASE + asin, headers={"Accept-Language": "tr-TR,tr;q=0.9",
                                       "Accept": "text/html", "User-Agent": "AmazonTRStockMonitor/2.1"})
    try:
        response = urlopen(req, timeout=15)
    except HTTPError as exc:
        with exc:
            reject_challenge(exc.read(65536).decode("utf-8", "replace"))
        raise
    with response:
        dest = urlsplit(response.url)
        reject_challenge(dest.path)
        if dest.hostname not in ("www.amazon.com.tr", "amazon.com.tr") or asin not in dest.path.split("/"):
            raise ValueError("Unexpected redirect")
        return classify(response.read().decode("utf-8", "replace"), asin, ITEMS[asin][1])


def notify(message, asin=None):
    token = os.environ["TELEGRAM_BOT_TOKEN"].strip()
    chat = os.environ["TELEGRAM_CHAT_ID"].strip()
    if not token or not chat:
        raise ValueError("Set both Telegram secrets")
    try:
        text = message if asin is None else f"{message}\n{ITEMS[asin][0]}\n{BASE}{asin}"
        data = urlencode({"chat_id": chat, "text": text}).encode()
        with urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=15) as r:
            if json.load(r)["ok"]:
                return
    except Exception:
        pass
    raise RuntimeError("Telegram delivery failed. Check secrets and bot access.")


def update(stock, path, asin):
    previous = path.read_text().strip() if path.exists() else None
    print(f"Previous: {previous}, current: {stock}")
    if previous != stock:
        if stock == "in":
            notify("📚 Stokta! / In stock!", asin)
        path.write_text(stock + "\n")


def record_price(amount, path, asin, target):
    marker = path.with_suffix(".target")
    if target is not None:
        state = f"{target}:{'met' if amount is not None and amount <= target else 'waiting'}"
        if not marker.exists() or marker.read_text() != state:
            if state.endswith(":met"):
                notify(f"Target reached: {amount / 100:.2f} TL (target {target / 100:.2f} TL)", asin)
            marker.write_text(state)
    elif marker.exists() and marker.read_text() != "all":
        marker.write_text("all")
    if amount is None:
        return
    from datetime import datetime, timezone
    previous = None
    if path.exists():
        previous = int(path.read_text().strip().splitlines()[-1].split(",")[-1])
    if amount == previous:
        return
    def fmt(n):
        return f"{n // 100},{n % 100:02d} TL"
    message = "Initial price: " if previous is None else f"Price change: {fmt(previous)} → "
    if target is None:
        notify(message + fmt(amount), asin)
    with path.open("a", encoding="ascii") as f:
        if previous is None:
            f.write("utc,kurus\n")
        f.write(f"{datetime.now(timezone.utc).isoformat()},{amount}\n")


def monitor(dry, reader=None, spacing=0):
    history = health.load_history(HEALTH, ITEMS)
    labels = {}
    failures = []
    delivery_errors = []
    for asin, (_, mode, target) in ITEMS.items():
        row = history[asin]
        if not dry and health.epoch(row.get("next_check")) > time.time():
            print(f"{asin} skipped until {row['next_check']}")
            continue
        if labels and spacing:
            time.sleep(spacing)
        try:
            result = (reader or check)(asin)
        except Exception as exc:
            failures.append(asin)
            info = {} if dry else row
            health.record(info, int(time.time()), exc)
            labels[asin] = info["last_error"]
            print(f"::warning::{asin} {labels[asin]}", flush=True)
            continue
        labels[asin] = f"{result / 100:.2f} TL" if isinstance(result, int) else result
        print(f"::notice::{asin} {labels[asin]}", flush=True)
        if dry:
            continue
        health.record(row, int(time.time()))
        try:
            if mode == "stock":
                update(result, Path(f"stock-{asin}.txt"), asin)
            else:
                amount = result if isinstance(result, int) else None
                record_price(amount, Path(f"price-{asin}.csv"), asin, target)
        except Exception as exc:
            delivery_errors.append(asin)
            labels[asin] += " (alert or state update failed)"
            print(f"::error::{asin} update failed: {type(exc).__name__}")
    print(f"{len(labels) - len(failures)}/{len(labels)} successful reads, {len(ITEMS)-len(labels)} skipped")
    health.summary(ITEMS, history, labels, dry)
    if not dry:
        health.save_history(HEALTH, history)
        health.send_changes(history, ITEMS, labels, notify)
        health.save_history(HEALTH, history)
    if delivery_errors or (failures and (len(failures) == len(labels) or reader is None)):
        raise SystemExit("Failed checks or updates: " + ", ".join(failures + delivery_errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if args.test:
        notify("✅ Telegram test")
    else:
        monitor(args.check_only)

