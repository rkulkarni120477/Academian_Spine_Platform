"""Exercise audit events without actually writing files or making connections."""

import os
import subprocess
import sys

from runner import HERE


def test_oracle_rejects_external_side_effects():
    script = """
import os
import sys
from oracle import REFERENCE, install_guards
install_guards()
events = [
    ('socket.connect', (None, ('127.0.0.1', 1))),
    ('socket.getaddrinfo', ('example.invalid', 443, 0, 0, 0)),
    ('subprocess.Popen', ('unused', [], None, None)),
    ('open', (str(REFERENCE / 'untouched-test-file'), 'w', os.O_WRONLY)),
    ('open', (str(REFERENCE / '.env'), 'r', 0)),
    ('os.remove', (str(REFERENCE / 'untouched-test-file'), -1)),
]
for event, args in events:
    try:
        sys.audit(event, *args)
    except RuntimeError:
        continue
    raise AssertionError(f'Guard did not reject {event}')
print('All guards rejected the synthetic audit events.')
"""
    env = {
        key: value
        for key, value in os.environ.items()
        if key.lower() in {"systemroot", "windir", "path", "temp", "tmp"}
    }
    result = subprocess.run(
        [sys.executable, "-B", "-c", script],
        cwd=HERE,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
