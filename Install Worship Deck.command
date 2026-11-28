#!/bin/bash
# Double-click to install or repair Worship Deck (#158).
cd "$(dirname "$0")" || exit 1
bash scripts/install.sh
status=$?
echo; read -r -p "Press Enter to close." _
exit $status
