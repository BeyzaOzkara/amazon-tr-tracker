"""Run locally after messaging your new Telegram bot."""
from getpass import getpass
import json
import re
from urllib.error import HTTPError, URLError
from ssl import SSLCertVerificationError
from urllib.request import urlopen

if __name__ == "__main__":
    token = getpass("Bot token (hidden): ").strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise SystemExit("Invalid format. Paste only the token, without quotes or backslashes.")
    try:
        with urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15) as response:
            updates = json.load(response)["result"]
    except HTTPError as exc:
        hint = {
            401: "Token rejected. Use the latest token from BotFather.",
            404: "Check the token for missing characters.",
            409: "Another poller or a webhook is active. Check your bot setup.",
            429: "Too many requests. Wait and try again.",
        }.get(exc.code, "Check Telegram access on this network.")
        raise SystemExit(f"HTTP {exc.code}: {hint}") from None
    except URLError as exc:
        if isinstance(exc.reason, SSLCertVerificationError):
            raise SystemExit("TLS certificate verification failed. Check system time and trusted certificates.") from None
        raise SystemExit(f"Network error ({type(exc.reason).__name__}). Check DNS, proxy or firewall.") from None
    except TimeoutError:
        raise SystemExit("Telegram timed out. Check your connection.") from None
    except Exception as exc:
        raise SystemExit(f"Unexpected response ({type(exc).__name__}).") from None
    for entry in reversed(updates):
        msg = entry.get("message", {})
        if msg.get("text") == "/stockid" and msg["chat"]["type"] == "private":
            print("Check that this is your Telegram account:", msg["chat"].get("first_name"))
            print("TELEGRAM_CHAT_ID =", msg["chat"]["id"])
            break
    else:
        print("Send /stockid in a private chat to your new bot and try again.")
