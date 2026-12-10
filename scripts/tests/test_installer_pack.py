"""`npx ai-dotfiles pack` (#210): a bundle made from folder sources, unpacked elsewhere, installed with no network.

"No network" is held three ways while the bundle's install.sh runs: the kernel refuses it to the whole process tree
where the machine offers that (macOS sandbox-exec, Linux unshare); every Python process loads a sitecustomize that
fails and logs each connect, send and name lookup; and the commands that fetch are fakes on PATH that log their call.
The log must stay empty, and a control run shows the guard does log.

Run: python3 -m unittest discover -s scripts/tests -p 'test_installer_pack.py' -v
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

from support import ROOT
from test_installer_npx import NODE, VERSION
from test_installer_run import SKILL_A, SKILL_B, tree

TOP = f'ai-dotfiles-{VERSION}'
FETCHERS = ('curl', 'wget', 'git', 'ssh', 'npm', 'npx', 'node', 'pip3')
GUARD = '''import os, socket

def refuse(what):
    def refused(*args, **kwargs):
        with open(os.environ['NETWORK_LOG'], 'a') as log:
            log.write(what + '\\n')
        raise OSError('the test refuses the network: ' + what)
    return refused

for name in ('connect', 'connect_ex', 'sendto'):
    setattr(socket.socket, name, refuse(name))
for name in ('getaddrinfo', 'gethostbyname', 'create_connection'):
    setattr(socket, name, refuse(name))
'''


def without_network():
    """The prefix that makes the kernel refuse the network to a command and its children, or [] where this
    machine offers none (or this test already runs in a sandbox that cannot nest one)."""
    for prefix in (['sandbox-exec', '-p', '(version 1)(allow default)(deny network*)'], ['unshare', '-rn']):
        if shutil.which(prefix[0]) and subprocess.run([*prefix, 'true'], capture_output=True).returncode == 0:
            return prefix
    return []


@unittest.skipUnless(NODE, 'needs node and npm')
class Pack(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.person, self.home, self.tmp = (self.folder(name) for name in ('my-config', 'home', 'tmp'))
        self.kit = self.package('kit', '1.3.1', {'skills/alpha/SKILL.md': SKILL_A})
        self.tool = self.package('tool', '0.1.0', {'skills/beta/SKILL.md': SKILL_B})
        self.configure()
        self.write(self.person / 'rules.md', 'MY-OWN-RULES\n')
        self.write(self.person / 'home/.config/ghostty/config', 'MY-OWN-GHOSTTY\n')

    def folder(self, name):
        (self.root / name).mkdir()
        return self.root / name

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def package(self, name, version, files):
        folder = self.folder(f'{name}-src')
        self.write(folder / 'package.json', json.dumps({'name': name, 'version': version}))
        for relative, text in files.items():
            self.write(folder / relative, text)
        return folder

    def configure(self, installer=ROOT, tool_source=None):
        self.write(self.person / 'config.json', json.dumps({
            'installer': {'source': str(installer), 'version': VERSION}, 'apps': {'claude-code': {}},
            'features': ['small-commits'],
            'plugins': [{'name': 'kit', 'source': str(self.kit), 'version': '1.3.1'},
                        {'name': 'tool', 'source': str(tool_source or self.tool), 'version': '0.1.0'}]}))

    def npx(self, *argv, person=None, home=None):
        env = {**os.environ, 'HOME': str(home or self.home), 'TMPDIR': str(self.tmp), 'npm_config_offline': 'true'}
        result = subprocess.run(['node', str(ROOT / 'bin/ai-dotfiles.js'), *argv], cwd=person or self.person,
                                env=env, capture_output=True, text=True, timeout=300)
        self.assertEqual([], os.listdir(self.tmp), 'a temporary folder was left')
        return result

    def unpack(self, into='stick'):
        packed = self.npx('pack')
        self.assertEqual(0, packed.returncode, packed.stderr)
        self.assertIn(f'{TOP}/install.sh', packed.stdout)
        return self.extract(self.folder(into))

    def extract(self, folder):
        subprocess.run(['tar', '-xzf', str(self.person / 'bundle.tgz'), '-C', str(folder)], check=True)
        return folder / TOP

    def offline_env(self, home):
        guard = self.root / 'guard'
        self.write(guard / 'sitecustomize.py', GUARD)
        for name in FETCHERS:
            self.write(guard / 'bin' / name, f'#!/bin/sh\necho {name} >> "$NETWORK_LOG"\nexit 99\n')
            (guard / 'bin' / name).chmod(0o755)
        return {**os.environ, 'HOME': str(home), 'TMPDIR': str(self.tmp), 'PYTHONPATH': str(guard),
                'NETWORK_LOG': str(self.root / 'network.log'),
                'PATH': f'{guard / "bin"}{os.pathsep}{os.environ["PATH"]}'}

    def offline(self, bundle, *argv, person, home):
        """The bundle's install.sh, run from `person` with the network refused; nothing may have tried it."""
        result = subprocess.run([*without_network(), 'sh', str(bundle / 'install.sh'), *argv], cwd=person,
                                env=self.offline_env(home), capture_output=True, text=True, timeout=300)
        log = self.root / 'network.log'
        self.assertEqual('', log.read_text() if log.exists() else '', 'the run reached for the network')
        return result

    def other_machine(self, name):
        """A copy of the person's folder as it travels (no bundle.tgz), and a home holding a file of theirs."""
        person, home = self.root / f'{name}-config', self.folder(f'{name}-home')
        shutil.copytree(self.person, person, ignore=shutil.ignore_patterns('bundle.tgz'))
        self.write(home / '.claude/skills/alpha/SKILL.md', 'my own alpha\n')
        return person, home

    @staticmethod
    def timeless(text):
        return re.sub(r'\d{8}T\d{6}\.\d+Z', 'WHEN', text)

    def state(self, person, home):
        """Everything a run left: each file and link of the home folder, the lock and the receipt."""
        files = {self.timeless(path): data for path, data in tree(home, index=True).items()}
        links = {path.relative_to(home).as_posix(): os.readlink(path).replace(str(home), '~')
                 for path in home.rglob('*') if path.is_symlink()}
        return (files, links, (person / 'config.lock.json').read_text(),
                self.timeless((person / '.local/installed.json').read_text()))

    def test_the_guard_refuses_and_logs_a_connection(self):
        env = self.offline_env(self.home)
        result = subprocess.run([*without_network(), sys.executable, '-c',
                                 'import socket; socket.socket().connect(("127.0.0.1", 9))'],
                                env=env, capture_output=True, text=True)
        self.assertIn('the test refuses the network', result.stderr)
        self.assertEqual('connect\n', Path(env['NETWORK_LOG']).read_text())

    def test_the_bundle_gives_the_plan_and_the_files_a_run_with_a_network_gives(self):
        online, offline = self.other_machine('online'), self.other_machine('offline')
        bundle = self.unpack()
        for argv, status in ((('check',), 1), ((), 0), (('check',), 0)):
            with_network = self.npx(*argv, person=online[0], home=online[1])
            without = self.offline(bundle, *argv, person=offline[0], home=offline[1])
            self.assertEqual((status, status), (with_network.returncode, without.returncode),
                             with_network.stderr + without.stderr)
            self.assertEqual(self.timeless(with_network.stdout), self.timeless(without.stdout))
        self.assertEqual(self.state(*online), self.state(*offline))
        self.assertIn('.claude/skills/beta/SKILL.md', self.state(*offline)[0])
        shutil.rmtree(bundle)  # nothing on the machine points back into it
        self.assertTrue((offline[1] / '.local/bin/ai-dotfiles').resolve().is_file())

    def test_the_bundle_holds_each_item_with_its_checksum_and_nothing_of_the_folder(self):
        self.assertEqual(0, self.npx().returncode)  # so the folder has a lock and a receipt, and its plugins exist
        before = tree(self.person), tree(self.home, index=True)
        bundle = self.unpack()
        after = tree(self.person)
        self.assertIsNotNone(after.pop('bundle.tgz'))
        self.assertEqual(before, (after, tree(self.home, index=True)))
        self.assertEqual({'kit', 'tool'}, set(json.loads((bundle / 'plugins/checksums.json').read_text())))
        record = json.loads((bundle / 'plugins/bundle.json').read_text())
        self.assertEqual((VERSION, {'kit': '1.3.1', 'tool': '0.1.0'}),
                         (record['installer']['version'], record['plugins']))
        self.assertRegex(record['installer']['files']['install.sh'], r'^sha256:')
        self.assertTrue(os.access(bundle / 'install.sh', os.X_OK))
        with tarfile.open(self.person / 'bundle.tgz') as archive:
            members = [member for member in archive.getmembers() if member.isfile()]
            self.assertEqual({TOP}, {member.name.split('/')[0] for member in archive.getmembers()})
            names = [member.name.removeprefix(f'{TOP}/') for member in members]
            held = b''.join(archive.extractfile(member).read() for member in members)
        for member in members:
            self.assertEqual(('', ''), (member.uname, member.gname), member.name)
            self.assertEqual([], [key for key in member.pax_headers if 'xattr' in key], member.name)
        for name in names:
            self.assertNotIn(name, ('config.json', 'config.lock.json', 'rules.md', '.local/installed.json'))
            self.assertNotRegex(name, r'^(home|nodes|\.local)/|(^|/)\._')
        for mine in (b'MY-OWN-RULES', b'MY-OWN-GHOSTTY', str(self.person).encode()):
            self.assertNotIn(mine, held)

    def test_a_bundle_unpacked_among_other_files_runs(self):
        self.assertEqual(0, self.npx('pack').returncode)
        downloads = self.folder('downloads')
        self.write(downloads / 'photo.jpg', 'not part of the bundle')
        person, home = self.other_machine('offline')
        result = self.offline(self.extract(downloads), person=person, home=home)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((home / '.claude/skills/beta/SKILL.md').is_file())

    def test_unpacking_in_the_persons_folder_touches_nothing_of_theirs(self):
        self.write(self.person / 'README.md', 'my readme\n')
        self.assertEqual(0, self.npx('pack').returncode)
        before = tree(self.person)
        self.extract(self.person)
        after = {path: data for path, data in tree(self.person).items() if not path.startswith(f'{TOP}/')}
        self.assertEqual(before, after)

    def test_a_bundle_without_its_record_installs_nothing(self):
        bundle = self.unpack()
        (bundle / 'plugins/bundle.json').unlink()
        (bundle / 'plugins/checksums.json').unlink()
        (bundle / 'plugins/kit/skills/alpha/SKILL.md').write_text('altered\n')
        (bundle / 'lib/installer/added.py').write_text('x = 1\n')
        person, home = self.other_machine('offline')
        before = tree(home)
        result = self.offline(bundle, person=person, home=home)
        self.assertEqual(1, result.returncode, result.stdout)
        self.assertIn('bundle.json is missing', result.stderr)
        self.assertEqual(before, tree(home))

    def test_an_altered_item_is_blocked_by_install_sh(self):
        bundle = self.unpack()
        (bundle / 'plugins/kit/skills/alpha/SKILL.md').write_text('altered\n')
        person, home = self.other_machine('offline')
        result = self.offline(bundle, person=person, home=home)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertRegex(result.stdout, r'blocked +kit: its files are not the ones the fetch recorded')
        self.assertEqual(b'my own alpha\n', (home / '.claude/skills/alpha/SKILL.md').read_bytes())
        self.assertTrue((home / '.claude/skills/beta/SKILL.md').is_file())

    def test_a_pack_that_cannot_fetch_leaves_the_earlier_bundle(self):
        self.write(self.person / 'bundle.tgz', 'the earlier one')
        self.configure(tool_source=self.root / 'gone')
        result = self.npx('pack')
        self.assertEqual(1, result.returncode)
        self.assertIn('could not fetch', result.stderr)
        self.assertEqual(b'the earlier one', (self.person / 'bundle.tgz').read_bytes())
        self.assertEqual([], [name for name in os.listdir(self.person) if name.endswith('.partial')])

    def test_pack_refuses_npm_10_before_any_fetch(self):
        fake = self.root / 'old-npm'
        self.write(fake / 'npm', '#!/bin/sh\n[ "$1" = --version ] && echo 10.9.2 && exit 0\ntouch "$HOME/fetched"\n')
        (fake / 'npm').chmod(0o755)
        with mock.patch.dict(os.environ, {'PATH': f'{fake}{os.pathsep}{os.environ["PATH"]}'}):
            result = self.npx('pack')
        self.assertEqual((1, 1), (result.returncode, len(result.stderr.splitlines())), result.stderr)
        self.assertIn('needs npm 11 or newer (this is 10.9.2)', result.stderr)
        self.assertEqual(({}, False), (tree(self.home), (self.person / 'bundle.tgz').exists()))

    def test_a_folder_naming_no_plugin_packs_the_installer_alone(self):
        self.write(self.person / 'config.json', json.dumps(
            {'installer': {'source': str(ROOT), 'version': VERSION}, 'apps': {'claude-code': {}}}))
        bundle = self.unpack()
        self.assertEqual({}, json.loads((bundle / 'plugins/checksums.json').read_text()))


if __name__ == '__main__':
    unittest.main()
