# Racing Post daily selections

The script reads public racecards using Playwright. The live tipster layout still needs verification. The supplied Naas HTML contained runner counts and no names. Treat the scraper as experimental until a live card matches.

## Run locally

Use Python 3.12 in this directory.

    python -m pip install -r requirements.txt
    python -m playwright install chromium
    python -m unittest
    python collect.py --headed --sample

Compare the first race in reports/ with the website. Run the full day with `python collect.py`. To inspect saved HTML offline, use `python collect.py --html "racecard.html"`. Offline mode blocks external requests and disables page scripts.

## Daily schedule

Place the workflow on the default branch of a private GitHub repository. Enable GitHub Actions and allow the workflow to write repository contents. Choose Actions → Daily Racing Post tips → Run workflow to test. The schedule requests 08:17 Europe/London each day. GitHub may delay runs. Change the cron line in .github/workflows/daily.yml to adjust the time.

Alternatively, on a local machine set to UK time, use a daily Task Scheduler job or this crontab entry with your own absolute paths.

    17 8 * * * cd /path/to/racing-post-tips && /path/to/python collect.py >> daily.log 2>&1

## Files and troubleshooting

* data/races_YYYY-MM-DD.csv lists discovered races.
* data/counts_YYYY-MM-DD.csv lists runners from cards read successfully. A failed day can have incomplete coverage. Null counts are treated as zero for validation.
* data/tips_YYYY-MM-DD.csv records date, course, time, race ID, tipster, horse and source URL. A fresh file requires at least one selection, no race errors and matching counts for each horse. A failed rerun leaves an earlier successful tips file intact.
* Failed runs return a nonzero status. See the collection-report artifact for issues, any partial selections and an available screenshot. Download within seven days. Keep diagnostics private.
* Check that automated access is permitted for your use. An access denial stops collection. If the site only shows totals, names cannot be inferred. Inspect the visible Tips panel and update selections() to match it before relying on this archive.

The test suite uses synthetic pages without contacting Racing Post. The archived CSV files are snapshots at collection time. Later changes and withdrawals may affect the published tips.
