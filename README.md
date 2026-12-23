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
3. Choose a dedicated GitHub repository. Public repositories expose the watchlist, run summaries and history. Under Settings → Secrets and variables → Actions → New repository secret, add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID separately. Never put the token in files or chat.
4. Upload the extracted contents to the default branch, including .github/workflows/stock.yml at the repository root. Use a dedicated repository allowing Actions to push state changes. Check your Actions minute allowance before enabling scheduled runs.
5. Open Actions → Amazon TR stock → Run workflow on the default branch. Run telegram-test and confirm receipt. Run check-only and inspect the log for in or out. Run monitor to start with a real check. This workflow uses external dispatch. Keep the existing 15-minute cron-job.org job set to monitor. There is no second GitHub schedule.

## Seller filter and failed checks

To restrict stock alerts to Amazon, set the Actions repository variable AMAZON_ONLY to true under Settings → Secrets and variables → Actions → Variables. Leave it unset for any seller. Only the featured offer is checked. An unverified seller fails the check when filtering is enabled. Mockingjay price monitoring remains independent.

Monitor mode persists UTC timestamps and per-product read counts in monitor-health.json. A successful read resets the failure streak and becomes eligible at the next UTC quarter-hour. Consecutive failures wait 30 minutes, 1 hour, 2 hours, 4 hours, then 6 hours. Longer Retry-After values take precedence. Checks occur on the first dispatch after eligibility. A brief restock during a pause can be missed.

The second consecutive failure sends a grouped Telegram warning. A successful read after a warning sends a recovery notice. Skipped products do not count as attempts. Telegram delivery errors are separate from read failures. The Actions summary shows each result, historical success rate and next eligibility. Statistics start with the first monitored run after migration. Check-only explicitly checks all products without updating history or notifying.

The scheduled monitor and check-only use one browser navigation per product. Browser checks are sequential and wait three seconds between products. CAPTCHA, unexpected redirects and unknown pages preserve the last known stock and price. Preorders are excluded from stock alerts.

## Behavior and limits

The first confirmed available result alerts immediately. Further alerts require a confirmed unavailable result in between. A failed send leaves the state unchanged for retry. State changes commit stock-<ASIN>.txt and price history to the default branch. Failed pushes may cause duplicate alerts.

Successful items are saved even if another fails. A partial browser result produces warnings. A green run may have skipped products. All checks failing or a notification or state update error fails the job. Enable GitHub Actions failure notifications and check the run history. If Amazon consistently rejects GitHub runners, disable the workflow and try python tracker.py --check-only locally. Check Amazon's current terms before running automated checks. No block bypass is included.

Only the main public offer is checked, with no price or seller filter by default. Delivery location, other offers and signed-in availability may differ. Brief restocks can be missed. GitHub may delay or skip scheduled runs. Adjust the external scheduler for longer intervals.

Run python -m unittest for offline tests. Local monitoring uses the same two environment variables as GitHub and python tracker.py. Keep a single active monitor to avoid duplicate alerts.
