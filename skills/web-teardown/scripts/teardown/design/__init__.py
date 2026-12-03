"""The design draft: what the report's system-design parts are built on (spec #143, "System-design
structure").

`analyze` writes it after the evidence is numbered, so each row can cite it: design/<part>.md in
the report folder, with the same rows as JSON under design/ in the run's private folder. Like the
evidence it holds names, shapes, counts and anchors, never a value.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..paths import private_folder
from . import components, entities, features, product
from .site import Site

PARTS = (('features', 'Features', features), ('components', 'Components', components),
         ('entities', 'Entities', entities), ('product', 'Product', product))  # product reads the others


def write(run: Path, report: Path, questions: dict[str, list[dict]], notes: dict) -> str:
    """Draft every part; the line analyze prints."""
    site = Site(run, questions, notes)
    private, public = private_folder(run / 'design'), report / 'design'
    public.mkdir(parents=True, exist_ok=True)
    drafted: dict[str, object] = {}
    for name, title, part in PARTS:
        data = part.build(site, drafted) if part is product else part.build(site)
        drafted[name] = data
        (private / f'{name}.json').write_text(json.dumps({'run': notes['run'], name: data}, indent=1, ensure_ascii=False) + '\n')
        body = part.markdown(site, data)
        lines = [f"# {title}: {notes['host']}", '', *body[:2], *missing(site), *body[2:]]  # gaps follow the opening line
        (public / f'{name}.md').write_text('\n'.join(lines).rstrip('\n') + '\n')
    return f"design draft: {', '.join(f'{name}.md' for name, _, _ in PARTS)} in {public}"


def missing(site: Site) -> list[str]:
    gaps = [f"{page.id}: {', '.join(page.missing)}" for page in site.pages if page.missing]
    return [f"Not read, so rows may be missing: {'; '.join(gaps)}.", ''] if gaps else []
