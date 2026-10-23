#!/usr/bin/env python3
"""Invoke a configured optional local tool; no remote fallback or implicit downloads."""
import json
import os
from pathlib import Path
import sys

project = Path(__file__).resolve().parents[2]
try:
    config = json.loads((project/'resources/tldr-tools/runtime.json').read_text())
except (OSError, ValueError):
    print(json.dumps({'status':'unavailable','fallback':'Use existing PLOS tools; local tool configuration is unavailable.'}))
    sys.exit(2)
runtime = Path.home()/config['runtime_root']
alias = Path(sys.argv[0]).name
aliases = {'plos-archify':'archify','plos-pdf':'pdf','plos-hister':'hister'}
arguments = sys.argv[1:]
tool = aliases.get(alias)
if tool is None:
    tool = arguments.pop(0) if arguments else 'help'
if tool == 'archify':
    target = runtime/config['archify']
    command = ['node',str(target),*arguments]
elif tool in ('pdf','hister'):
    artifact_root = runtime/config['retrieval']
    # PDF adapter follows the deployed source; installed artifacts stay pinned.
    target = project/'scripts/tldr-tools/retrieval.py' if tool == 'pdf' else artifact_root/'retrieval.py'
    command = [sys.executable,str(target),'--root',str(artifact_root)]
    if tool == 'hister' and arguments and arguments[0] in ('search', 'import', 'start'):
        arguments[0] = 'hister-' + arguments[0]
    command += (['pdf',*arguments] if tool=='pdf' else arguments)
else:
    print(json.dumps({'status':'unavailable','tool':tool,'available':['archify','pdf','hister'],
                      'fallback':config['fallback']}))
    sys.exit(2)
if not target.is_file():
    print(json.dumps({'status':'unavailable','tool':tool,'fallback':config['fallback']}))
    sys.exit(2)
try:
    os.execvp(command[0],command)
except OSError:
    print(json.dumps({'status':'unavailable','tool':tool,'fallback':config['fallback']}))
    sys.exit(2)
