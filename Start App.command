#!/bin/zsh
cd "$(dirname "$0")"
python3 -m commsim.server #for macos
python -m commsim.server #for windows