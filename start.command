#!/bin/bash
# macOS: double-click this file in Finder. It opens Terminal and runs start.sh.
# (If macOS blocks it as from an unidentified developer: System Settings > Privacy & Security > Open Anyway.
#  On older macOS, right-click the file and choose Open. If it says you lack permission: chmod +x start.command start.sh )
cd "$(dirname "$0")" || exit 1
# Homebrew puts python3 and node here; Finder-launched shells often do not have it on PATH
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
bash ./start.sh
status=$?
echo
[ $status -ne 0 ] && echo "Backtesting Studio stopped with an error (see above). Press Return to close this window." && read -r _
exit $status
