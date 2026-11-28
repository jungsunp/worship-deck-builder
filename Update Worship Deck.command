#!/bin/bash
# Double-click to update Worship Deck (#275). Pulls the latest code, re-runs the installer's
# dependency steps, restarts the server. Never touches data/ or .env.
cd "$(dirname "$0")" || exit 1
if ! git pull --ff-only; then
  echo; echo "Update failed (see above). Your data/ and .env are untouched."
  read -r -p "Press Enter to close." _; exit 1
fi
bash scripts/launch.sh --stop >/dev/null 2>&1
bash scripts/install.sh
status=$?
(( status == 0 )) && bash scripts/launch.sh
echo; read -r -p "Press Enter to close." _
exit $status
