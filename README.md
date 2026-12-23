# The Hunger Games · Amazon Türkiye

GitHub Actions uses Python 3.11 and Playwright with Chrome for all products in watchlist.json.
Stock alerts cover The Hunger Games (0702332984), Catching Fire (0702332992) and The Ballad of Songbirds and Snakes (0702333018).
Mockingjay (070233300X) sends the first observed main offer price and each increase or decrease. History is in price-070233300X.csv in UTC and kuruş (100 per TL). Missing prices preserve the last value. Shipping is excluded. GitHub installs Playwright automatically.

## Add products

Run `python watchlist.py` in this folder. Paste an Amazon Türkiye product URL, amzn.eu/d/ short link or 10-character ASIN, then enter a name and choose stock or price. For price, enter a ceiling in TL without thousands separators (such as 1250.50) or press Enter for all changes. If a short link fails, copy the full product URL from your browser. Commit and push watchlist.json.

Alternatively edit watchlist.json directly on GitHub. Add an object inside the array, separating objects with commas. Use full URLs or ASINs in JSON. To modify an alert, edit its existing row. Remove a row to stop tracking. Historical files remain in the repository.

```json
{"name": "Mockingjay Deluxe HB", "url": "070233300X", "alert": "price", "target_tl": 1500}
```

A target alerts on the first available offer at or below the ceiling, then waits for a higher price or confirmed unavailability before alerting again. Changing the target starts a fresh comparison. Omit target_tl for every price change. Use "alert": "stock" without target_tl for availability only. One rule per ASIN. Unknown pages never reset a target. Browser checks log amounts in TL. Long watchlists can exceed the schedule interval.

## Set up

1. In Telegram open https://t.me/BotFather and use /newbot. Save the token privately. Open your new bot, press Start and send /stockid.
2. In a terminal in this extracted folder run `python chat_id.py`. Paste the token at the hidden prompt. Verify the first name and copy your numeric chat ID. Use a dedicated bot.
3. Choose a dedicated GitHub repository. The default five-minute schedule is free on standard public runners but exposes the watchlist, logs and history. For GitHub Free private repos change cron BEFORE upload to '17,47 * * * *' for 30-minute checks (1,488 one-minute runs in 31 days, subject to other usage and job duration). Under Settings → Secrets and variables → Actions → New repository secret, add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID separately. Never put the token in files or chat.
4. Upload the extracted contents to the default branch, including .github/workflows/stock.yml at the repository root. Use a dedicated repository allowing Actions to push state changes. Check your Actions minute allowance before enabling scheduled runs.
5. Open Actions → Amazon TR stock → Run workflow on the default branch. Run telegram-test and confirm receipt. Run check-only and inspect the log for in or out. Run monitor to start with a real check. Scheduled checks run automatically every five minutes starting at minute 02 even without manual runs.

## Seller filter and failed checks

To restrict stock alerts to Amazon, set the Actions repository variable AMAZON_ONLY to true under Settings → Secrets and variables → Actions → Variables. Leave it unset for any seller. Only the featured offer is checked. An unverified seller fails the check when filtering is enabled. Mockingjay price monitoring remains independent.

Monitor mode records the first failed check per product in monitor-health.json. A further failure after 30 minutes triggers one Telegram warning per affected book, grouped when possible. A successful check resets that book. Delivery requires working Telegram secrets, scheduled runs and permission to push state. Check-only leaves all files unchanged.

The scheduled monitor and check-only use one browser navigation per product. Failed listings wait until the next run. CAPTCHA, unexpected redirects and unknown pages preserve the last known stock and price. Preorders are excluded from stock alerts.

## Behavior and limits

The first confirmed available result alerts immediately. Further alerts require a confirmed unavailable result in between. A failed send leaves the state unchanged for retry. State changes commit stock-<ASIN>.txt and price history to the default branch. Failed pushes may cause duplicate alerts.

Successful items are saved even if another fails. A partial browser result produces warnings. A green run may have skipped products. All checks failing or a notification or state update error fails the job. Enable GitHub Actions failure notifications and check the run history. If Amazon consistently rejects GitHub runners, disable the workflow and try python tracker.py --check-only locally. Check Amazon's current terms before running automated checks. No block bypass is included.

Only the main public offer is checked, with no price or seller filter by default. Delivery location, other offers and signed-in availability may differ. Brief restocks can be missed. GitHub may delay or skip scheduled runs. Change cron to '17 * * * *' for hourly checks.

Run python -m unittest for offline tests. Local monitoring uses the same two environment variables as GitHub and python tracker.py. Keep a single active monitor to avoid duplicate alerts.
