# Car Finder (Email Alert Ingestion)

This project ingests car listing alert emails (e.g. Autotrader/Carvana/CarMax/CARFAX) from a Gmail label, extracts listing URLs, and filters them against your rules.
It can also email you a daily shortlist containing only newly found matches that have not been emailed before.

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

Create a repo-local `.env` file from the example and add your Gmail credentials:

```bash
cp /Users/brittaniepolasek/Projects/car-finder/.env.example /Users/brittaniepolasek/Projects/car-finder/.env
```

Then edit `/Users/brittaniepolasek/Projects/car-finder/.env`:

```bash
CARFINDER_GMAIL_USER="you@gmail.com"
CARFINDER_GMAIL_APP_PASSWORD="your_app_password"
```

`main.py run` will load that `.env` automatically. Exporting the variables in your shell still works too.

### 3) Configure filters
Edit `/Users/brittaniepolasek/Projects/car-finder/config.toml` for your models, price, miles, colors, and label.

### 4) Run the CLI

```bash
uv run python main.py run
```

Matches are printed to stdout, and all listings are stored in `data/car_finder.db`.
For CARFAX alert emails, the report also uses the vehicle thumbnail that is already embedded in the email HTML, so the preview can stay fully automated without scraping the live site.

### 5) Turn on email delivery for new matches
Edit the `[email]` block in `/Users/brittaniepolasek/Projects/car-finder/config.toml`:

```toml
[email]
enabled = true
recipients = ["you@gmail.com", "someone-else@gmail.com"]
smtp_host = "smtp.gmail.com"
smtp_port = 465
from_address = ""
subject_prefix = "Car Finder"
```

`recipients` is the preferred format now. The older single `recipient = "you@gmail.com"` still works for backward compatibility, but new setups should use the list.

By default, outbound SMTP reuses `CARFINDER_GMAIL_USER` and `CARFINDER_GMAIL_APP_PASSWORD`.
If you want separate SMTP credentials, add `CARFINDER_SMTP_USER` and `CARFINDER_SMTP_PASSWORD` to `/Users/brittaniepolasek/Projects/car-finder/.env`.

When enabled, each `python main.py run` sends only matches from the current ingest run whose URLs have never been emailed before, then marks those URLs as sent in SQLite so future runs do not resend them.

If you already have matched cars in the database that were never emailed, you can send that backlog once with:

```bash
uv run python main.py backfill-email
```

That command does not fetch new IMAP emails. It only sends matched rows already stored in SQLite where `email_sent_at` is still empty, then marks those rows as sent.

### 6) Preview a shortlist report

Once you have listings in the database, you can render the current matches without sending any email:

```bash
uv run python main.py report --db data/car_finder.db --html-out data/report.html
```

This prints a plain-text shortlist to stdout and writes an HTML preview file you can inspect locally.
The report includes the listing details plus the email received timestamp for each match.

## Scheduling (daily or twice daily)
Below is a macOS `launchd` setup that runs at 8:00 AM and 6:00 PM. If you only want one daily email, keep the script scheduled once per day instead.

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

## Scheduling With GitHub Actions
If you want the job to run without your computer being on, this repo now includes a workflow at `/Users/brittaniepolasek/Projects/car-finder/.github/workflows/car-finder.yml`.

What it does:
- runs on a daily GitHub Actions schedule
- can also be started manually from the GitHub Actions tab
- restores the previous `data/car_finder.db` from the last successful workflow run
- runs `uv run python main.py run`
- uploads the updated database as a workflow artifact so the next run keeps state

Before it will work, you need to:
1. Push this repository to GitHub.
2. In GitHub, add these repository secrets:
   - `CARFINDER_GMAIL_USER`
   - `CARFINDER_GMAIL_APP_PASSWORD`
   - `CARFINDER_SMTP_USER` if you want a separate SMTP login
   - `CARFINDER_SMTP_PASSWORD` if you want a separate SMTP password
3. Confirm GitHub Actions is enabled for the repository.

Important notes:
- The current workflow schedule is `5 13 * * *`, which is 1:05 PM UTC.
- On April 5, 2026, that is 8:05 AM in America/Chicago while daylight saving time is active.
- GitHub Actions schedules use UTC, so local-clock times can shift by an hour when daylight saving time changes.
- The workflow artifact keeps your SQLite state between runs, but artifact retention is currently set to 90 days.
- The database contains stored email contents, so keep the repository private and treat the workflow artifacts as sensitive data.

## Data model
- `emails` table stores raw email text.
- `listings` stores extracted listing URLs and parsed attributes.
- `listings.email_sent_at` tracks which matched URLs have already been emailed, so only new finds are sent later.

## Notes
- Parsing is heuristic; emails differ by site. You can extend `/Users/brittaniepolasek/Projects/car-finder/car_finder/parser.py` for site-specific parsing if desired.
- CARFAX live-page scraping was intentionally removed so the workflow stays fully automated and email-only.
