"""Claude Code Stop hook: run the test suite when Python code changed.

When Claude finishes a turn and any uncommitted .py file under src/ or tests/ (or
app.py) differs from HEAD, run `pytest -q`. If tests fail, block the stop and hand
the failure back to Claude so it fixes the code before anyone commits it. If the
hook already blocked once this turn (stop_hook_active), report instead of blocking
again, so it can never loop. Exits 0 and prints nothing when there is nothing to do.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WATCHED = ['src', 'tests', 'app.py']


def changed_python_files():
    out = subprocess.run(['git', 'status', '--porcelain', '--', *WATCHED], cwd=ROOT,
                         capture_output=True, text=True).stdout
    return [line[3:].strip().strip('"') for line in out.splitlines() if line.rstrip().endswith('.py')]


def main():
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        payload = {}
    changed = changed_python_files()
    if not changed:
        return
    result = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-x', '--no-header'], cwd=ROOT,
                            capture_output=True, text=True, timeout=540)
    summary = (result.stdout.strip().splitlines() or ['(no pytest output)'])[-1]
    if result.returncode == 0:
        print(json.dumps({'systemMessage': f'Tests pass after code changes: {summary}'}))
        return
    tail = '\n'.join((result.stdout + result.stderr).strip().splitlines()[-40:])
    files = ', '.join(changed[:8])
    if payload.get('stop_hook_active'):
        print(json.dumps({'systemMessage': f'Tests still failing ({summary}). Not blocking again; fix before committing.'}))
        return
    print(json.dumps({
        'decision': 'block',
        'reason': f'The test suite fails after changes to {files}. Fix the code (do not weaken tests) '
                  f'and rerun pytest before finishing.\n\n{tail}',
    }))


if __name__ == '__main__':
    main()
