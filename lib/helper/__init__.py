"""helper: the portable helper's run, built beside today's installer (lib/install), which it replaces at the switch.

  run.plan(person, fetched, home)    the plan: its records (changes) and notes; nothing written
  run.apply(plan)                    that plan, written
  run.render(plan)                   the plan as text, a view over its records and notes

A person's folder holds `config.json` (what they want), `config.lock.json` (what was installed, committed) and
`.local/installed.json` (the receipt: what this machine got, git-ignored); docs/helper-folder.md names their
fields. Design: spec issue #191 and its tickets. Python 3.11+, stdlib only.
"""
