"""Run in an isolated folder, archiving each attempt under Downloads."""
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def run():
    os.umask(0o077)
    now = datetime.now(ZoneInfo("Europe/London"))
    root = Path.home() / "Downloads" / "Racing Post Tips"
    folder = root / now.strftime("%Y-%m-%d") / now.strftime("%H-%M-%S")
    folder.mkdir(parents=True, exist_ok=False)
    print(f"Saving results to {folder}", flush=True)
    script = Path(__file__).resolve().with_name("collect.py")
    with (folder / "run.log").open("w", encoding="utf8") as log:
        result = subprocess.run(
            [sys.executable, "-u", str(script)], cwd=folder,
            stdout=log, stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if result.returncode:
        print("Incomplete collection. Check run.log and reports in the results folder.")
    else:
        print("Collection complete. Open the data folder for your CSVs.")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(run())
