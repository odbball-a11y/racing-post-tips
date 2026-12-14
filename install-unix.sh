#!/bin/sh
set -eu
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
.venv/bin/python -m unittest
.venv/bin/python - <<'PY'
import os, plistlib, shlex, subprocess, sys
from pathlib import Path

root = Path.cwd()
command = [sys.executable, str(root / 'daily.py')]
if sys.platform == 'darwin':
    label = 'local.racingpost.daily'
    path = Path.home() / 'Library' / 'LaunchAgents' / (label + '.plist')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(dict(Label=label, ProgramArguments=command,
                                         StartCalendarInterval=dict(Hour=8, Minute=17))))
    domain = f'gui/{os.getuid()}'
    subprocess.run(['launchctl', 'bootout', domain + '/' + label], capture_output=True)
    subprocess.run(['launchctl', 'bootstrap', domain, str(path)], check=True)
elif sys.platform.startswith('linux'):
    old = subprocess.run(['crontab', '-l'], capture_output=True, text=True, env={**os.environ, 'LC_ALL':'C'})
    if old.returncode and 'no crontab for' not in old.stderr:
        raise SystemExit(old.stderr)
    if '%' in str(root) or '\n' in str(root):
        raise SystemExit('Use a directory without percent signs or newlines.')
    marker = ' # local.racingpost.daily'
    lines = [s for s in old.stdout.splitlines() if not s.endswith(marker)]
    lines.append('17 8 * * * ' + shlex.join(command) + marker)
    subprocess.run(['crontab', '-'], input='\n'.join(lines)+'\n', text=True, check=True)
else:
    raise SystemExit('Unsupported OS')
PY
echo 'Installed for 08:17 local time. Running the first collection now.'
.venv/bin/python daily.py
