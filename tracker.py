import argparse
import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ASIN = "0702332984"
BASE = "https://www.amazon.com.tr/dp/"
URL = BASE + ASIN
STATE = Path("stock-" + ASIN + ".txt")
BOOK = "The Hunger Games Deluxe HB · Amazon Türkiye"


STOCK = {ASIN: BOOK, "0702332992": "Catching Fire Deluxe HB",
         "0702333018": "The Ballad of Songbirds and Snakes Deluxe HB"}
PRICE = "070233300X"
LABEL = "apex-pricetopay-accessibility-label"


class Product(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = {"productTitle": [], "outOfStockBuyBox_feature_div": [], "unavailableMessage_feature_div": [], "availability": [], "availabilityInsideBuyBox_feature_div": []}
        self.fields[LABEL] = []
        self.stack = []
        self.buy = False
        self.asin = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        key = a.get("id")
        hidden = ("hidden" in a or "aok-hidden" in a.get("class", "").split()
                  or "display:none" in a.get("style", "").replace(" ", "")
                  or any(h for _, _, h in self.stack))
        if key == "ASIN":
            self.asin = a.get("value")
        if key in ("add-to-cart-button", "buy-now-button") and not hidden and "disabled" not in a:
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


def classify(html, asin=ASIN):
    p = Product()
    p.feed(html)
    if not p.fields["productTitle"] or (p.asin and p.asin != asin) or "validateCaptcha" in html:
        raise ValueError("Missing or unexpected product page")
    prices = " ".join(p.fields.pop(LABEL))
    if asin == PRICE:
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
    if positive and p.buy and not negative and not re.search(r"ön sipariş|pre.order|stokta olacak", status):
        return "in"
    raise ValueError("Unclear stock or purchase controls. Check the listing manually.")


def check(asin):
    req = Request(BASE + asin, headers={"Accept-Language": "tr-TR,tr;q=0.9"})
    with urlopen(req, timeout=25) as response:
        dest = urlsplit(response.url)
        if dest.hostname not in ("www.amazon.com.tr", "amazon.com.tr") or asin not in dest.path.split("/"):
            raise ValueError("Unexpected redirect")
        return classify(response.read().decode("utf-8", "replace"), asin)


def notify(message, asin=ASIN):
    token = os.environ["TELEGRAM_BOT_TOKEN"].strip()
    chat = os.environ["TELEGRAM_CHAT_ID"].strip()
    if not token or not chat:
        raise ValueError("Set both Telegram secrets")
    try:
        data = urlencode({"chat_id": chat, "text": f"{message}\n{STOCK.get(asin, 'Mockingjay Deluxe HB')}\n{BASE}{asin}"}).encode()
        with urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data, timeout=15) as r:
            if json.load(r)["ok"]:
                return
    except Exception:
        pass
    raise RuntimeError("Telegram delivery failed. Check secrets and bot access.")


def update(stock, path=STATE, asin=ASIN):
    previous = path.read_text().strip() if path.exists() else None
    print(f"Previous: {previous}, current: {stock}")
    if previous != stock:
        if stock == "in":
            notify("📚 Stokta! / In stock!", asin)
        path.write_text(stock + "\n")


def record_price(amount, path=Path("price-070233300X.csv")):
    from datetime import datetime, timezone
    previous = None
    if path.exists():
        previous = int(path.read_text().strip().splitlines()[-1].split(",")[-1])
    if amount == previous:
        return
    def fmt(n):
        return f"{n // 100},{n % 100:02d} TL"
    message = "Initial price: " if previous is None else f"Price change: {fmt(previous)} → "
    notify(message + fmt(amount), PRICE)
    with path.open("a", encoding="ascii") as f:
        if previous is None:
            f.write("utc,kurus\n")
        f.write(f"{datetime.now(timezone.utc).isoformat()},{amount}\n")


def monitor(dry):
    errors = []
    for asin in [*STOCK, PRICE]:
        try:
            result = check(asin)
            print(asin, result, "kurus" if isinstance(result, int) else "")
            if not dry:
                if asin != PRICE:
                    update(result, Path(f"stock-{asin}.txt"), asin)
                elif isinstance(result, int):
                    record_price(result)
        except Exception as exc:
            print(asin, str(exc))
            errors.append(asin)
    if errors:
        raise SystemExit("Failed checks: " + ", ".join(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if args.test:
        notify("✅ Telegram test")
    else:
        monitor(args.check_only)

