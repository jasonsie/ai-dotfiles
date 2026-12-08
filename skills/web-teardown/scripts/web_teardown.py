#!/usr/bin/env python3
"""web-teardown: take a running website apart and explain how it is built.

  web-teardown tools install [--yes] | check | remove [--yes]    the pinned tools, in their own folder
  web-teardown start <url> [--report-dir DIR] [--page URL ...]   a run: its private folder and notes
                    [--journey NAME ...] [--headed] [--sign-in] [--mobile] [--extra-checks] [--crawl-budget N]
  web-teardown ab <agent-browser args ...>                       the pinned browser, kept in the run's folder
  web-teardown capture [<page> ...]                              the baseline pass on each named page
  web-teardown journey <name>                                    open a journey; its steps follow
  web-teardown step begin <label> [--by owner] | end             one step, with the requests it caused
  web-teardown checks                                            the extra checks, only after the owner's yes
  web-teardown crawl [--budget N] [--stop]                       extra checks: one page per kind of address
  web-teardown analyze                                           numbered evidence, secrets removed
  web-teardown unpack <script>                                   one served bundle as modules (wakaru), private
  web-teardown inspect anatomy|timeline|diff <page>              one page template's analysis, short
  web-teardown inspect why <url> | code <script> --find <text>   what asked for a request; code around a text
  web-teardown source add <url> --supports <text>                a documented source, recorded in the run
  web-teardown end                                               close the browser, delete its profile
  web-teardown sweep                                             delete runs older than 14 days
  web-teardown wipe [<host>] [--yes]                             delete the private data, after an OK

The skill beside this script (SKILL.md) says when each one runs. Private data lives under
~/.local/state/web-teardown/ (owner-only), the tools under ~/.local/share/web-teardown/tools/,
and each run's report in the folder the run was started with. Python 3.11+, standard library only.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the command runs through a symlink on PATH

from teardown.cli import main  # noqa: E402

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
