#!/bin/sh
# The installer, run in a person's folder (the folder it is run in is theirs, D20). Two callers: `npx ai-dotfiles`,
# which fetches this package and the plugins into a temporary folder, and a person who unpacked a bundle. Both leave
# the fetched plugins beside this file, in plugins/.
#
#   <this folder>/install.sh [init|run|check]   init writes a new folder from this machine; check writes nothing
#                                               and exits 1 while the plan is not empty
set -eu

case "$(uname -s)" in
  MINGW* | MSYS* | CYGWIN* | Windows*)
    echo 'ai-dotfiles: Windows is not supported; run it in WSL' >&2
    exit 1
    ;;
esac

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
  echo 'ai-dotfiles: needs Python 3.11 or newer as python3; nothing was installed' >&2
  exit 1
fi

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
PYTHONPATH="$here/lib${PYTHONPATH:+:$PYTHONPATH}" PYTHONDONTWRITEBYTECODE=1 \
  exec python3 -m installer "$@" --fetched "$here/plugins"
