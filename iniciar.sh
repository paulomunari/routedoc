#!/bin/sh
cd "$(dirname "$0")" || exit 1
command -v python3 >/dev/null 2>&1 || { echo "O RouteDoc precisa do Python 3.10 ou mais novo: https://www.python.org/downloads/"; exit 1; }
exec python3 routedoc.py "$@"
