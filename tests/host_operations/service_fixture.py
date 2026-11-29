"""Fixed synthetic service process, never customer commands or live state."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
root=Path(sys.argv[1]);identifier=sys.argv[2]
if (root.is_symlink() or root.stat().st_mode&0o077
        or (root/'FG-DISPOSABLE-SERVICE-LAB').read_text()!='synthetic-worker-only-v1'
        or identifier not in ('active','candidate','preflight')):raise SystemExit(2)
settings=json.loads((root/'site_config.json').read_text())
if (set(settings)!={'worker_count','interval_ms'} or type(settings['worker_count']) is not int
        or not 1<=settings['worker_count']<=4 or type(settings['interval_ms']) is not int
        or not 10<=settings['interval_ms']<=200):raise SystemExit(2)
# Explicit fixed per-worker buffer budget in this synthetic service profile.
buffers=[bytearray(65536) for _ in range(settings['worker_count'])]
with sqlite3.connect(root/'workload.sqlite',timeout=5) as db:
    db.execute('INSERT OR REPLACE INTO heartbeats VALUES(?,0)',(identifier,))
print(json.dumps({'ready':True,'workers':len(buffers)}),flush=True)
while True:
    with sqlite3.connect(root/'workload.sqlite',timeout=5) as db:
        db.execute('UPDATE heartbeats SET ticks=ticks+1 WHERE service=?',(identifier,))
    time.sleep(settings['interval_ms']/1000)
