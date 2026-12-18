# Google Places (optional): setup with cost safeguards

**You don't need this.** Sample mode and OpenStreetMap mode are free and need no account. Google adds real ratings and price levels, but Google requires a billing account with a card on file.

> **No setting makes a charge impossible.** A wrong quota, a pricing change or a leaked key could still cost money. If you must never be charged, don't enable this. Use `--source osm`.

## Layers of protection

1. **Off by default.** The code refuses to call Google unless `DINNER_AGENT_ENABLE_GOOGLE=1` *and* `GOOGLE_PLACES_API_KEY` are set.
2. **Hard quota in Google Cloud (the one that really matters).** Requests past a quota are refused, not billed.
3. **Local cap in this app.** A ledger in `~/.dinner-agent/google_usage.json` refuses requests past 25 a day and 900 a month (`GOOGLE_DAILY_CAP` and `GOOGLE_MONTHLY_CAP` can lower these caps but never raise them). It runs before anything is sent.
4. **One request per search.** All cuisines go in one query, up to 20 results. Repeat searches in the same run come from memory.
5. **Minimal field mask.** No reviews, photos, phone, website or "atmosphere" fields, which bill at higher tiers.
6. **Tests never call Google.** CI uses fake responses and has no key.

## Steps

1. In Google Cloud Console, create a project and enable **Places API (New)** only.
2. **Set a hard quota:** Google Maps Platform → Quotas → Places API (New) → edit the Text Search requests limit. Set a per-day cap well below the free monthly allowance divided by 31. Check Google's [pricing page](https://developers.google.com/maps/billing-and-pricing/pricing) for the current free allowance of the SKU your field mask triggers (rating and price are likely in a higher tier).
3. **Restrict the key:** Credentials → your key → API restrictions → *Places API (New)* only. Add an application restriction if you can.
4. Optional: add a budget alert. Note that **alerts only email you; they don't stop charges.**
5. Put the key in `.env` (git-ignored), never in code:
   ```
   DINNER_AGENT_ENABLE_GOOGLE=1
   GOOGLE_PLACES_API_KEY=...
   ```
6. Run: `dinner-agent search --source google --area "Hyde Park, Chicago" ...`

To turn it off, delete `DINNER_AGENT_ENABLE_GOOGLE` from `.env`, or delete the key in Cloud Console.

Google's terms limit storing Places content. This app keeps Google results in memory only and writes nothing from Google to disk; the ledger stores only request counts.
