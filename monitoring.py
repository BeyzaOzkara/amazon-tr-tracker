"""Persistent per-product read statistics and cooldowns. All timestamps are UTC."""
import json
import os
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


class ListingError(ValueError):
    def __init__(self, message, retry_after=None):
        super().__init__(message)
        self.retry_after = retry_after


def stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def epoch(value):
    return int(datetime.fromisoformat(value).timestamp()) if value else 0


def retry_time(exc, now):
    value = getattr(exc, "retry_after", None) or (getattr(exc, "headers", None) or {}).get("Retry-After")
    if not value:
        return 0
    try:
        value = value.strip()
        return now + int(value) if value.isdecimal() else int(parsedate_to_datetime(value).timestamp())
    except (ValueError, TypeError, OverflowError):
        return 0


def load_history(path, items):
    data = json.loads(path.read_text()) if path.exists() else {}
    history = {}
    for asin in items:
        row = data.get(asin, {})
        if "since" in row:
            row = {"warned": row.get("sent", False), "consecutive_failures": 1,
                   "next_check": stamp(row["since"] + 1800), "last_error": "Previous failure"}
        history[asin] = row
    return history


def save_history(path, history):
    content = json.dumps(history, indent=2) + "\n"
    if not path.exists() or path.read_text() != content:
        temp = path.with_suffix(".tmp")
        temp.write_text(content)
        temp.replace(path)


def record(row, now, error=None):
    row["total_checks"] = row.get("total_checks", 0) + 1
    row.setdefault("successful_checks", 0)
    if error is None:
        row["successful_checks"] += 1
        row.update(last_success=stamp(now), consecutive_failures=0, last_error=None,
                   next_check=stamp((now // 900 + 1) * 900))
        return
    count = row.get("consecutive_failures", 0) + 1
    minutes = (30, 60, 120, 240, 360)[min(count - 1, 4)]
    reason = str(error) if isinstance(error, ValueError) else type(error).__name__
    if hasattr(error, "code"):
        reason = f"HTTP {error.code}"
    row.update(consecutive_failures=count, last_error=reason,
               next_check=stamp(max(now + minutes * 60, retry_time(error, now))))


def send_changes(history, items, labels, notify):
    changed = {}
    lines = []
    for asin, row in history.items():
        count = row.get("consecutive_failures", 0)
        name = items[asin][0]
        if count >= 2 and not row.get("warned"):
            lines.append(f"Paused: {name} — {row['last_error']}\nRetry after {row['next_check']}")
            changed[asin] = True
        elif not count and row.get("warned") and asin in labels:
            lines.append(f"Monitoring resumed: {name} — {labels[asin]}")
            changed[asin] = False
    if lines:
        notify("Amazon TR\n" + "\n\n".join(lines))
        for asin, warned in changed.items():
            history[asin]["warned"] = warned


def summary(items, history, labels, dry):
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if not path:
        return
    def clean(text):
        return " ".join(text.split()).replace("|", "&#124;").replace("<", "&lt;")
    with open(path, "a", encoding="utf8") as f:
        title = "Read-only check" if dry else "Amazon TR monitoring"
        print(f"## {title}\n\n| Product | Result | Successful reads | Next eligible (UTC) |\n|---|---|---|---|", file=f)
        for asin, (name, _, _) in items.items():
            row = history[asin]
            n, ok = row.get("total_checks", 0), row.get("successful_checks", 0)
            rate = f"{ok}/{n} ({ok/n:.1%})" if n else "—"
            result = labels.get(asin, "Cooldown — " + str(row.get("last_error") or "waiting"))
            print(f"| {clean(name)} ({asin}) | {clean(result)} | {rate} | {row.get('next_check','—')} |", file=f)
