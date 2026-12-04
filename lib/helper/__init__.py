"""helper: the portable helper's run, built beside today's installer (lib/install), which it replaces at the switch.

  run.plan(person, fetched, home)    the plan as records; nothing written
  run.apply(person, fetched, home)   the plan, written; returns its records
  run.render(records)                the plan as text, a view over the records

A person's folder holds `config.json` (what they want), `config.lock.json` (what was installed, committed) and
`.local/installed.json` (the receipt: what this machine got, git-ignored); docs/helper-folder.md names their
fields. Design: docs/plans/portable-helper.md, spec issue #191. Python 3.11+, stdlib only.
"""
