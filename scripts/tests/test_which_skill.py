import re
import unittest

from support import ROOT, repo_skills

SKILLS = ROOT / 'skills'
ROUTER = SKILLS / 'which-skill'
NAME = re.compile(r'`([a-z][a-z0-9]*(?:-[a-z0-9]+)*)`')
USER_TYPED = re.compile(r'`([a-z][a-z0-9]*(?:-[a-z0-9]+)*)` \*\(you type\)\*')
# Bare names the look-alikes section may name although no repo skill has them: CLI built-ins.
LOOK_ALIKES = {'code-review', 'simplify', 'init', 'ship'}
# The skills the mattpocock-skills plugin ships, which which-skill routes by name, split by who starts
# them. The plugin list is a person's config.json, so nothing here pins it: read these again at a new release.
# agent-setup names them matt-…; an install without it, and a cloud session, keep the old names (`which-skill`
# says so in a line that names none).
PLUGIN_USER_ONLY = {f'matt-{name}' for name in (
    'ask-matt', 'grill-me', 'grill-with-docs', 'handoff', 'implement', 'implement-spec',
    'improve-codebase-architecture', 'retro', 'setup-agent-skills', 'teach', 'to-questionnaire', 'to-spec',
    'to-tickets', 'triage', 'wait-what', 'wayfinder')}
PLUGIN_SKILLS = PLUGIN_USER_ONLY | {f'matt-{name}' for name in (
    'codebase-design', 'diagnosing-bugs', 'domain-modeling', 'grilling', 'migrate-to-shoehorn', 'pr',
    'prototype', 'research', 'setup-pre-commit', 'spec-review', 'tdd', 'wizard', 'writing-for-agents')}
# The diagram plugins' skills (sieener/cathrynlavery-diagram-design, sieener/tt-a1i-archify), whose names agent-setup keeps.
PLUGIN_SKILLS |= {'diagram-design', 'archify', 'archify-pr'}
# agent-setup's name for this repo's onboard, which the router's note on agent-setup names.
PLUGIN_SKILLS |= {'affaan-m-onboard'}


def router_text(file):
    """A router file, the attribution line aside."""
    lines = (ROUTER / file).read_text().splitlines()
    return '\n'.join(line for line in lines if not line.startswith('Adapted from '))


def named(file):
    """Backticked skill-like names in a router file."""
    return set(NAME.findall(router_text(file)))


def claude_locked(folder):
    """True when SKILL.md's frontmatter keeps the model from loading the skill."""
    frontmatter = (folder / 'SKILL.md').read_text().split('---')[1]
    return re.search(r'^disable-model-invocation:\s*true\s*$', frontmatter, re.M) is not None


def codex_locked(folder):
    """True, False, or None when the skill has no agents/openai.yaml."""
    policy = folder / 'agents/openai.yaml'
    if not policy.is_file():
        return None
    return re.search(r'^\s*allow_implicit_invocation:\s*false\s*$', policy.read_text(), re.M) is not None


def user_only():
    """The repo skills only the person can start."""
    return {name for name, folder in repo_skills(ROOT).items() if claude_locked(folder)}


class WhichSkillTest(unittest.TestCase):
    """which-skill names every skill of the repo, and only those or the plugin's, and marks the ones only
    the person starts."""

    def test_routes_every_skill_and_names_no_other(self):
        skills = set(repo_skills(ROOT)) - {'which-skill'}  # bundles (features/git/) flattened
        found = named('SKILL.md')
        self.assertEqual(sorted(skills - found), [], 'skills which-skill does not route')
        self.assertEqual(sorted(found - skills - PLUGIN_SKILLS - LOOK_ALIKES), [],
                         'names in which-skill that are not skills')

    def test_phase_boundaries_names_only_skills(self):
        skills = set(repo_skills(ROOT)) | PLUGIN_SKILLS
        self.assertEqual(sorted(named('PHASE-BOUNDARIES.md') - skills), [])

    def test_marks_exactly_the_skills_only_the_person_starts(self):
        marked = set(USER_TYPED.findall(router_text('SKILL.md')))
        person_starts = user_only() | (PLUGIN_USER_ONLY & named('SKILL.md'))
        self.assertEqual(sorted(marked - person_starts), [], 'marked (you type) but an agent can load it')
        self.assertEqual(sorted(person_starts - marked), [], 'only the person starts it, never marked (you type)')

    def test_agents_can_load_which_skill(self):
        self.assertFalse(claude_locked(ROUTER))
        self.assertFalse(codex_locked(ROUTER))

    def test_claude_and_codex_locks_agree(self):
        for name, folder in repo_skills(ROOT).items():
            codex = codex_locked(folder)
            if codex is not None:
                self.assertEqual(claude_locked(folder), codex, f'{name}: SKILL.md and agents/openai.yaml disagree')


if __name__ == '__main__':
    unittest.main()
