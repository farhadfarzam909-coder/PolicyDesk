#!/bin/zsh
cd -- "${0:A:h}" || exit 1
if [[ ! -x .venv/bin/python ]]; then
  echo "Install the app first using the instructions in README.md."
  read "?Press Enter to close."
  exit 1
fi
.venv/bin/python launch_demo.py
if [[ $? -ne 0 ]]; then
  read "?Press Enter to close."
fi
