# Racing Post daily tips

Collect public selections from the racecard Tips panel using Python and Playwright. The script writes local files. This public repository contains code and synthetic tests only. Keep your outputs private.

## Install the private daily download

Install Python 3.12, [download the code](https://github.com/odbball-a11y/racing-post-tips/archive/refs/heads/main.zip) and extract it to a permanent folder under your user account. Check that your use is permitted. GitHub runners returned HTTP 406 during testing. Run the installer on a computer with normal access to Racing Post.

* **Windows** — Double-click Install-Windows.cmd in the extracted folder. It registers Racing Post Tips in Task Scheduler for your account. To stop, disable or delete that task.
* **Mac** — Open Terminal in the extracted folder and run `sh install-unix.sh`. Allow access to Downloads if prompted. To stop, run `launchctl bootout gui/$(id -u)/local.racingpost.daily` and remove ~/Library/LaunchAgents/local.racingpost.daily.plist.
* **Linux** — With cron and Python venv available, run `sh install-unix.sh` in the extracted folder. To stop, use `crontab -e` to remove the line ending in local.racingpost.daily.

The installer sets up an isolated Python environment, Chromium, and a job at **08:17 computer local time**. It checks just one race immediately and puts the sample CSVs in reports/. The daily schedule covers all races. Leave the folder in place. Keep your computer awake and signed in for collection. Change the time in the scheduler or installation script as needed.

Look under **Downloads → Racing Post Tips → date → time**. Each attempt has its own run.log. Check the first CSV against the Tips tab on a real card. An incomplete run can still contain useful selections under reports/. If access fails, check the log. No credentials or subscription details are used.

GitHub Actions runs offline checks on push. Its optional access check discards results and only reports status. The local job runs independently and never pushes data to GitHub.

## Pacing and access errors

Playwright reuses one tab. It waits 30 seconds after processing the index or previous card before visiting the next race. It waits another five seconds before reading the Tips panel on cards with tips. The browser may still load multiple page resources at once. For 32 races with tips, budget at least 19 minutes plus page loads.

To slow down further, use `python collect.py --headed --sample --delay 60` or set RP_DELAY_SECONDS in the scheduled process environment to 60. The minimum is 30 seconds. Avoid overlapping runs. If updating an existing installation, copy the new collect.py and daily.py into your existing installation folder. The scheduled task uses them on its next run.

The script stops without retrying a 406, 403, 429 or 503 on navigation or detected first-party fetch/XHR responses from www.racingpost.com or racingpost.com. Earlier results may appear in reports/partial_*.csv. A 406 on the initial index happens before any racecard requests. Slowing down subsequent visits cannot resolve that response. Check run.log and pause the schedule if refusals persist.

## Run from a private working directory

Use Python 3.12 and a virtual environment. From the checkout run

    python -m pip install -r requirements.txt
    python -m playwright install chromium
    python -m unittest
    python collect.py --headed --sample
    python collect.py

The sample checks one race and writes to reports/. To examine a saved page without loading external resources, run `python collect.py --html "racecard.html"`. A saved page may only contain counts if the Tips tab was closed.

## Output

* data/races_YYYY-MM-DD.csv lists the races discovered.
* data/counts_YYYY-MM-DD.csv records each runner from cards read successfully. Null counts are treated as zero.
* data/tips_YYYY-MM-DD.csv contains one row per named selection with date, course, time, race ID, tipster, designation (NAP, NB or blank), horse and source URL.
* reports/ contains issues, partial selections and an optional diagnostic screenshot. A nonzero exit means the run was incomplete. An earlier successful file from the same day can remain, so check the exit status and use a fresh directory per run.

Only public names are read. The scraper checks totals against the racecard before marking a file complete. The site may include withheld selections in its totals. Review partial files separately. A matching count cannot guarantee every name is correct. Tests simulate the panel and do not verify live access. Never publish the output directories or upload them as public Actions artifacts.
