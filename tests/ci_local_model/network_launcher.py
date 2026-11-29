"""Bring up loopback inside an already-created empty CI network namespace."""
import json
import os
import subprocess
import sys
subprocess.run(['ip','link','set','lo','up'],check=True)
links=json.loads(subprocess.check_output(['ip','-json','link','show']))
if [x['ifname'] for x in links]!=['lo']:raise SystemExit('Private loopback namespace required')
# The target is fixed by the reviewed CI script, never model output.
os.execv(sys.argv[1],sys.argv[1:])
