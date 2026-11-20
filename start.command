#!/bin/bash
# macOS: double-click this file in Finder. It opens Terminal and runs start.sh.
# (If macOS says it cannot be opened: right-click the file, choose Open, then Open again. If nothing happens: in Terminal run  chmod +x start.command start.sh )
cd "$(dirname "$0")" || exit 1
# Homebrew puts python3 and node here; Finder-launched shells often do not have it on PATH
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
bash ./start.sh
status=$?
echo
[ $status -ne 0 ] && echo "Backtesting Studio stopped with an error (see above). Press Return to close this window." && read -r _
exit $status
