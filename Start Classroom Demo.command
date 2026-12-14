#!/bin/zsh
cd -- "${0:A:h}" || exit 1
if [[ ! -x .venv/bin/python ]]; then
  echo "Install the app first using README.md."
  read "?Press Enter to close."
  exit 1
fi
.venv/bin/python classroom_demo.py
if [[ $? -ne 0 ]]; then
  echo "If the demo is already running, open http://127.0.0.1:5052/workspace/"
  read "?Press Enter to close."
fi
