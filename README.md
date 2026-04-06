# Car Finder (Email Alert Ingestion)

This project ingests car listing alert emails (e.g. Autotrader/Carvana/CarMax/CARFAX) from a Gmail label, extracts listing URLs, and filters them against your rules.

## Why email alerts
Most large car sites prohibit scraping. Email alerts are reliable, free, and compliant while still giving timely listings.

## Setup

### 1) Create your Gmail label
- Create a label called `car-alerts` (or change it in `config.toml`).
- Set each site alert to send to this inbox.
- Create filters in Gmail to apply the label to those alert emails.

### 2) Create a Gmail App Password
- Enable 2FA in Gmail.
- Create an App Password for this script.

Export these environment variables (add to your shell profile if you want):

```bash
export CARFINDER_GMAIL_USER="you@gmail.com"
export CARFINDER_GMAIL_APP_PASSWORD="your_app_password"
```

### 3) Configure filters
Edit `/Users/brittaniepolasek/Projects/car-finder/config.toml` for your models, price, miles, colors, and label.

### 4) Run the CLI

```bash
python main.py run
```

Matches are printed to stdout, and all listings are stored in `data/car_finder.db`.

For CARFAX URLs, the ingest path can also open the live vehicle page in a real browser session and pull page-only fields like exterior and interior color. To enable that, install Playwright and its Chromium browser:

```bash
pip install -e .
playwright install chromium
```

Set `CARFINDER_HEADFUL=1` if you want to watch the browser while debugging page extraction locally.

### 5) Preview a shortlist report

Once you have listings in the database, you can render the current matches without sending any email:

```bash
python main.py report --db data/car_finder.db --html-out data/report.html
```

This prints a plain-text shortlist to stdout and writes an HTML preview file you can inspect locally.
The report includes the listing details plus the email received timestamp for each match.

## Scheduling (twice daily)
Below is a macOS `launchd` setup that runs at 8:00 AM and 6:00 PM.

1) Edit `/Users/brittaniepolasek/Projects/car-finder/scripts/car-finder.plist` to set your email and app password.
2) Create a logs folder:

```bash
mkdir -p /Users/brittaniepolasek/Projects/car-finder/logs
```

3) Copy the plist into LaunchAgents:

```bash
cp /Users/brittaniepolasek/Projects/car-finder/scripts/car-finder.plist ~/Library/LaunchAgents/com.car-finder.ingest.plist
```

4) Load it:

```bash
launchctl load -w ~/Library/LaunchAgents/com.car-finder.ingest.plist
```

5) To unload:

```bash
launchctl unload -w ~/Library/LaunchAgents/com.car-finder.ingest.plist
```

## Data model
- `emails` table stores raw email text.
- `listings` stores extracted listing URLs and parsed attributes.

## Notes
- Parsing is heuristic; emails differ by site. You can extend `/Users/brittaniepolasek/Projects/car-finder/car_finder/parser.py` for site-specific parsing if desired.
- CARFAX live-page enrichment is optional. If Playwright is not installed, the script still runs and falls back to email-only parsing.
