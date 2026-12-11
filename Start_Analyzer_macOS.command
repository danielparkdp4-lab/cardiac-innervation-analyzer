#!/bin/bash
cd -- "$(dirname -- "$0")" || exit 1
export PATH="/Library/Frameworks/Python.framework/Versions/3.12/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if command -v python3.12 >/dev/null 2>&1; then
    python3.12 launch_local.py
elif command -v python3 >/dev/null 2>&1; then
    python3 launch_local.py
else
    echo 'Install 64-bit Python 3.12 from https://www.python.org/downloads/ first.' >&2
    exit 1
fi
