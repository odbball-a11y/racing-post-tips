# Racing Post daily tips

Collect public selections from the racecard Tips panel using Python and Playwright. The script writes local files. This public repository contains code and synthetic tests only. Keep your outputs private.

## Run from a private working directory

Use Python 3.12 and a virtual environment. From the checkout run

    python -m pip install -r requirements.txt
    python -m playwright install chromium
    python -m unittest
    python collect.py --headed --sample
    python collect.py

The sample checks one race and writes to reports/. To examine a saved page without loading external resources, run `python collect.py --html "racecard.html"`. A saved page may only contain counts if the Tips tab was closed.

## Daily collection

Run the script on a private machine or in a private scheduled task. For example, on a machine set to UK time, add this to crontab with your own paths.

    17 8 * * * cd /path/to/racing-post-tips && /path/to/venv/bin/python collect.py >> daily.log 2>&1

The race date uses Europe/London. For Windows Task Scheduler use a daily trigger, the virtual environment's python.exe, argument collect.py and the checkout as the start directory. Use only where automated access is permitted. Access errors stop the run. No account cookies or subscription credentials are required or collected.

## Output

* data/races_YYYY-MM-DD.csv lists the races discovered.
* data/counts_YYYY-MM-DD.csv records each runner from cards read successfully. Null counts are treated as zero.
* data/tips_YYYY-MM-DD.csv contains one row per named selection with date, course, time, race ID, tipster, designation (NAP, NB or blank), horse and source URL.
* reports/ contains issues, partial selections and an optional diagnostic screenshot. A nonzero exit means the run was incomplete. An earlier successful file from the same day can remain, so check the exit status and use a fresh directory per run.

Only public names are read. The scraper checks totals against the racecard before marking a file complete. The site may include withheld selections in its totals. Review partial files separately. A matching count cannot guarantee every name is correct. Tests simulate the panel and do not verify live access. Never publish the output directories or upload them as public Actions artifacts.
