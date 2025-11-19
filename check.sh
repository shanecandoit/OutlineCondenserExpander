#!/usr/bin/env bash
set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"
echo "Running checks in $ROOT_DIR"


echo
echo "1) Syntax check: compile all .py files"
# find python files excluding common virtualenv folders and __pycache__
python -m compileall -q .

echo
echo "2) Linting: flake8"
python -m flake8 .

# echo
# echo "3) Type checking: mypy - TODO"
# python -m mypy .


echo
echo "4) Run tests: pytest"
python -m pytest -q --maxfail=1

echo
echo "All checks passed"
exit 0
