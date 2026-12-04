"""web-teardown: spec review round 1, through the command (harness in test_web_teardown.py)."""
import json
from pathlib import Path
import shutil

from test_web_teardown import Teardown


class AbStaysInTheRunTest(Teardown):
    """`ab` refuses what would leave the run's profile, browser or folder."""

    def refused(self, *args):
        self.log.write_text('')
        code, _, err = self.run_cmd('ab', *args)
        self.assertEqual(code, 2, f'{args} was not refused')
        self.assertEqual(self.calls('agent-browser'), [], f'{args} reached agent-browser')
        return err

    def allowed(self, *args):
        self.log.write_text('')
        code, out, err = self.run_cmd('ab', *args)
        self.assertEqual(code, 0, f'{args}: {out}{err}')
        self.assertEqual(self.calls('agent-browser')[-1][1], ['--content-boundaries', *args])

    def test_refuses_to_attach_to_another_browser_or_engine(self):
        self.start()
        for args in (('--auto-connect', 'open', 'https://example.com/'), ('open', '--cdp', '9222'),
                     ('--cdp=9222', 'snapshot'), ('--cdp-headers', '{}', 'snapshot'), ('--engine', 'firefox', 'open'),
                     ('-p', 'browserbase', 'open'), ('--provider', 'kernel', 'open'),
                     ('--executable-path', '/bin/chrome', 'open'), ('connect', '9222'),
                     ('--json', '--headed', 'false', 'connect', '9222')):
            self.assertIn('another browser', self.refused(*args))

    def test_refuses_another_profile_or_session(self):
        self.start()
        for args in (('--profile', 'Default', 'open'), ('--session', 'mine', 'open'), ('--session-name', 'mine', 'open'),
                     ('--namespace', 'mine', 'open'), ('--args', '--user-data-dir=/x', 'open'),
                     ('--config', 'mine.json', 'open'), ('profiles',)):
            self.assertIn('fresh profile', self.refused(*args))

    def test_refuses_to_save_or_load_state_outside_the_run(self):
        self.start()
        for args in (('state', 'save', 'state.json'), ('state', 'load', 'state.json'), ('--json', 'state', 'list'),
                     ('--state', 'state.json', 'open'), ('--restore', 'open'), ('--restore-save', 'always', 'close'),
                     ('auth', 'save', 'me'), ('cookies', 'set', '--curl', 'cookies.txt')):
            self.assertIn('outside the run', self.refused(*args))

    def test_refuses_to_move_the_runs_files(self):
        self.start()
        for args in (('--download-path', '/x', 'open'), ('--screenshot-dir', '/x', 'screenshot')):
            self.assertIn("run's folder", self.refused(*args))

    def test_refuses_what_would_hide_the_automation(self):
        self.start()
        for args in (('--user-agent', 'Mozilla/5.0', 'open'), ('open', '--user-agent=Mozilla/5.0'),
                     ('--init-script', 'hide.js', 'open'), ('--extension', '/x/stealth', 'open'),
                     ('batch', 'open --init-script hide.js')):
            self.assertIn('hides its automation', self.refused(*args))

    def test_refuses_a_user_agent_among_extra_headers(self):
        self.start()
        agent = '{"User-Agent": "Mozilla/5.0"}'
        for args in (('--headers', agent, 'open'), ('--headers={"user-agent": "x"}', 'open'),
                     ('open', 'https://example.com/', '--headers', '{"X-Key": "v", "USER-AGENT": "x"}'),
                     ('--headers', r'{"User\u002dAgent": "x"}', 'open'), ('--headers', 'User-Agent: x', 'open'),
                     ('set', 'headers', agent), ('set', '--json', 'headers', '--', agent),
                     ('batch', f"set headers '{agent}'"), ('batch', f"open --headers '{agent}'"),
                     ('--headers', '[["User-Agent", "x"]]', 'open'),
                     ('set', 'headers', '[{"name": "User-Agent", "value": "x"}]')):
            self.assertIn('hides its automation', self.refused(*args))

    def test_other_extra_headers_and_the_mobile_pass_are_allowed(self):
        self.start()
        self.allowed('--headers', '{"X-Key": "User-Agent"}', 'open', 'https://example.com/')
        self.allowed('set', 'headers', '{"Accept-Language": "de"}')
        self.allowed('batch', """set headers '{"X-Key": "v"}'""")
        self.allowed('set', 'device', 'iPhone 14')

    def test_refuses_commands_that_get_around_the_check_or_change_the_pinned_tool(self):
        self.start()
        for args in (('mcp',), ('chat', 'open my mail'), ('plugin', 'add', 'x'), ('install',), ('upgrade',)):
            self.refused(*args)

    def test_refuses_doctor_fix_which_reinstalls_the_browser(self):
        self.start()
        for args in (('doctor', '--fix'), ('doctor', '--offline', '--fix'), ('--json', 'doctor', '--fix=true'),
                     ('batch', 'doctor --fix')):
            self.assertIn('pinned tools', self.refused(*args))
        self.allowed('doctor', '--offline', '--quick')

    def test_batch_items_are_checked_like_commands(self):
        self.start()
        self.assertIn('outside the run', self.refused('batch', 'open', 'state save state.json'))
        self.assertIn('another browser', self.refused('batch', '--bail', 'open --cdp 9222'))
        self.assertIn('as arguments', self.refused('batch', '--bail'))
        self.allowed('batch', '--bail', 'open https://example.com/', 'snapshot -i')

    def test_ordinary_commands_pass_even_when_an_operand_is_a_refused_word(self):
        self.start()
        self.allowed('snapshot', '-i')
        self.allowed('--headed', 'false', 'fill', '@e1', 'state')
        self.allowed('find', 'text', 'connect', 'click')
        self.allowed('--max-output', '500', 'cookies', 'get')
        self.allowed('skills', 'get', 'core')

    def test_no_setting_of_the_owners_shell_or_config_reaches_a_run(self):
        run = self.start()
        self.env.update(AGENT_BROWSER_CDP='9222', AGENT_BROWSER_AUTO_CONNECT='1', AGENT_BROWSER_PROVIDER='kernel',
                        AGENT_BROWSER_STATE='state.json', AGENT_BROWSER_RESTORE='mine')
        self.allowed('snapshot')
        env = self.calls('agent-browser')[-1][2]
        for name in ('CDP', 'AUTO_CONNECT', 'PROVIDER', 'STATE', 'RESTORE'):
            self.assertNotIn(f'AGENT_BROWSER_{name}', env)
        config = Path(env['AGENT_BROWSER_CONFIG'])  # naming a file turns off ~/.agent-browser/config.json
        self.assertTrue(config.resolve().is_relative_to(run))
        self.assertEqual(json.loads(config.read_text()), {})


class AbWritesOnlyIntoTheRunTest(Teardown):
    """A file `ab` writes is named by an absolute path inside the run's folder."""
    refused = AbStaysInTheRunTest.refused
    allowed = AbStaysInTheRunTest.allowed
    COMMANDS = (('screenshot', '{}'), ('screenshot', '#main', '{}'), ('screenshot', '--full', '{}'),
                ('screenshot', 'body', '--', '{}'), ('screenshot', '--threshold', '0.1', '{}'), ('pdf', '{}'),
                ('pdf', '--json', 'true', '{}'), ('download', '@e1', '{}'), ('record', 'start', '{}'),
                ('record', 'restart', '--fps', '10', '{}', 'https://example.com/'), ('trace', 'stop', '{}'),
                ('profiler', 'stop', '{}'), ('network', 'har', 'stop', '{}'),
                ('network', '--max-output', '5', 'har', '--json', 'stop', '{}'), ('wait', '--download', '{}'),
                ('wait', '--download={}'), ('wait', '--download', '--json', '{}'),
                ('wait', '--download', '--timeout', '5', '--max-output', '9', '{}'),
                ('diff', 'screenshot', '-o', '--json', 'true', '{}', '--baseline', 'a.png'),
                ('diff', 'screenshot', '--baseline', 'a.png', '-o', '{}'),
                ('diff', 'screenshot', '--output={}', '--baseline', 'a.png'))

    def at(self, command, path):
        return [word.replace('{}', str(path)) for word in command]

    def test_refuses_an_output_path_outside_the_run(self):
        run = self.start()
        (run / 'away').symlink_to(self.root)
        for path in (self.root / 'x.png', f'{run}/../x.png', run / 'away/x.png', './x.png', 'x.png', '~/x.png'):
            for command in self.COMMANDS:
                self.assertIn("run's folder", self.refused(*self.at(command, path)))

    def test_allows_an_output_path_inside_the_run(self):
        run = self.start()
        (self.root / 'empty.har').write_text('{}')
        self.env['STUB_HAR'] = str(self.root / 'empty.har')  # the stub copies it on `network har stop`
        for command in self.COMMANDS:
            self.allowed(*self.at(command, run / 'browser/screenshots/x.png'))

    def test_batch_items_name_paths_inside_the_run_too(self):
        run = self.start()
        self.assertIn("run's folder", self.refused('batch', 'snapshot', f'network har stop {self.root}/x.har'))
        self.assertIn("run's folder", self.refused('batch', 'screenshot body -- --draft.png'))
        self.allowed('batch', f"pdf '{run}/x.pdf'")

    def test_refuses_a_stop_or_a_save_with_no_path_which_would_write_outside_the_run(self):
        run = self.start()
        for command in (('trace', 'stop'), ('profiler', 'stop'), ('network', 'har', 'stop'), ('pdf',),
                        ('download', '@e1')):
            self.assertIn(str(run), self.refused(*command))

    def test_selectors_and_commands_that_write_nothing_need_no_path(self):
        self.start()
        for command in (('screenshot',), ('screenshot', '--full'), ('screenshot', '@e1'), ('screenshot', '#main'),
                        ('screenshot', '.card'), ('screenshot', 'body'), ('trace', 'start'), ('record', 'stop'),
                        ('network', 'har', 'start'), ('wait', '--download'), ('wait', '--download', '--timeout', '5'),
                        ('diff', 'screenshot', '--baseline', 'a.png'), ('upload', '@e1', 'cv.pdf')):
            self.allowed(*command)


class CrawlBudgetTest(Teardown):
    """A crawl budget is a number of pages, at least one."""

    def test_start_refuses_a_budget_below_one(self):
        self.install_tools()
        for budget in ('0', '-3'):
            code, _, err = self.run_cmd('start', 'https://example.com/', '--extra-checks', '--crawl-budget', budget)
            self.assertEqual(code, 2, budget)
            self.assertIn('at least 1', err)
            self.assertFalse((self.state / 'current').exists())

    def test_crawl_refuses_a_budget_below_one_before_it_opens_a_page(self):
        self.start('--extra-checks')
        for budget in ('0', '-3'):
            self.log.write_text('')
            code, _, err = self.run_cmd('crawl', '--budget', budget)
            self.assertEqual(code, 2, budget)
            self.assertIn('at least 1', err)
            self.assertEqual(self.calls('agent-browser'), [])


class WipeOneSiteTest(Teardown):
    """`wipe <host>` takes every run of that site: with or without www, on any port."""

    def ran(self, url):
        run = self.start(url=url)
        self.assertEqual(self.run_cmd('end')[0], 0)
        return run

    def test_a_bare_host_takes_its_www_and_port_runs(self):
        mine = [self.ran(url) for url in ('https://a.example/', 'https://www.a.example/', 'http://A.example:8443/')]
        theirs = [self.ran(url) for url in ('https://shop.a.example/', 'https://wwwa.example/', 'https://b.example/')]
        code, out, _ = self.run_cmd('wipe', 'a.example')
        self.assertEqual(code, 2)
        for run in mine:
            self.assertIn(f'- {run.name} (', out)
        for run in theirs:
            self.assertNotIn(f'- {run.name} (', out)
        self.assertEqual(self.run_cmd('wipe', 'a.example', '--yes')[0], 0)
        self.assertEqual([run.exists() for run in mine + theirs], [False] * 3 + [True] * 3)
        index = json.loads((self.state / 'index.json').read_text())
        self.assertEqual(sorted(index), sorted(run.name for run in theirs))

    def test_a_www_address_takes_the_bare_host_too(self):
        bare = self.ran('https://a.example/')
        self.assertEqual(self.run_cmd('wipe', 'https://www.a.example/cart', '--yes')[0], 0)
        self.assertFalse(bare.exists())

    def test_a_schemes_default_port_takes_the_runs_that_wrote_none(self):
        secure, written = self.ran('https://a.example/'), self.ran('https://www.a.example:443/')
        plain, other = self.ran('http://a.example/'), self.ran('https://a.example:8443/')
        self.assertEqual(self.run_cmd('wipe', 'a.example:443', '--yes')[0], 0)
        self.assertEqual([run.exists() for run in (secure, written, plain, other)], [False, False, True, True])
        self.assertEqual(self.run_cmd('wipe', 'http://a.example:80/', '--yes')[0], 0)
        self.assertEqual([plain.exists(), other.exists()], [False, True])

    def test_a_default_port_finds_the_report_of_a_run_already_swept(self):
        run = self.ran('https://a.example/')
        shutil.rmtree(run)
        code, out, err = self.run_cmd('wipe', 'a.example:443', '--yes')
        self.assertEqual(code, 0, out + err)
        self.assertEqual(json.loads((self.state / 'index.json').read_text()), {})

    def test_a_named_port_takes_only_that_ports_runs(self):
        dev = self.ran('http://www.a.example:8443/')
        other = self.ran('https://a.example/')
        self.assertEqual(self.run_cmd('wipe', 'a.example:8443', '--yes')[0], 0)
        self.assertFalse(dev.exists())
        self.assertTrue(other.exists())
