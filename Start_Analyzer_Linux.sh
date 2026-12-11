#!/bin/sh
cd -- "$(dirname -- "$0")" || exit 1
if command -v python3.12 >/dev/null 2>&1; then
    exec python3.12 launch_local.py
elif command -v python3 >/dev/null 2>&1; then
    exec python3 launch_local.py
else
    echo 'Install 64-bit Python 3.12 and the corresponding venv package first.' >&2
    exit 1
fi
