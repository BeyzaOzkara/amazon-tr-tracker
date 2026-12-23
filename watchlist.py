import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from urllib.error import HTTPError

FILE = Path(__file__).with_name("watchlist.json")
BASE = "https://www.amazon.com.tr/dp/"


def product_id(url):
    if not isinstance(url, str):
        raise ValueError("Expected a product URL")
    if re.fullmatch("[A-Za-z0-9]{10}", url):
        return url.upper()
    parts = urlsplit(url)
    match = re.search(r"/(?:dp|gp/product|gp/aw/d)/([a-zA-Z0-9]{10})(?:/|$)", parts.path)
    if parts.scheme != "https" or parts.netloc.lower() not in ("amazon.com.tr", "www.amazon.com.tr") or not match:
        raise ValueError("Use a full Amazon Türkiye product URL or ASIN. For short links run python watchlist.py")
    return match[1].upper()


def validate(rows):
    if not isinstance(rows, list):
        raise ValueError("Expected a JSON list")
    items = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"name", "url", "alert", "target_tl"}:
            raise ValueError("Unexpected watchlist fields")
        asin = product_id(row.get("url"))
        if asin in items:
            raise ValueError(f"Duplicate product {asin}")
        mode = row.get("alert")
        name = row.get("name", asin)
        if mode not in ("stock", "price") or not isinstance(name, str) or not name.strip():
            raise ValueError(f"{asin}: provide a name and choose stock or price")
        target = None
        if "target_tl" in row:
            value = str(row["target_tl"]).replace(",", ".")
            if mode != "price" or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", value):
                raise ValueError(f"{asin}: use price mode and a target such as 1250.50")
            whole, _, fraction = value.partition(".")
            target = int(whole) * 100 + int(fraction.ljust(2, "0"))
            if not target:
                raise ValueError("Target must be positive")
        items[asin] = (name.strip(), mode, target)
    return items


def load():
    return validate(json.loads(FILE.read_text(encoding="utf-8-sig")))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def resolve(url):
    if not re.fullmatch(r"https://amzn\.eu/d/[a-zA-Z0-9]+(?:\?[^\s]*)?", url):
        return product_id(url)
    try:
        with build_opener(NoRedirect).open(url, timeout=15):
            pass
    except HTTPError as exc:
        with exc:
            if exc.code in (301, 302, 303, 307, 308):
                return product_id(exc.headers.get("Location"))
    raise ValueError("Paste the full Amazon Türkiye link from your browser")


def add():
    rows = json.loads(FILE.read_text(encoding="utf-8-sig"))
    asin = resolve(input("Amazon TR link or ASIN: ").strip())
    print(BASE + asin)
    name = input("Product name: ").strip() or asin
    mode = input("Alert (stock/price): ").strip().lower()
    row = dict(name=name, url=BASE + asin, alert=mode)
    if mode == "price":
        amount = input("Target TL (blank for every price change): ").strip()
        if amount:
            row["target_tl"] = amount
    rows.append(row)
    validate(rows)
    FILE.write_text("[\n" + ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n", encoding="utf-8")
    print("Added. Commit and push watchlist.json to activate.")


if __name__ == "__main__":
    try:
        add()
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc))
