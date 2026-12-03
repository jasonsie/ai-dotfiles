"""web-teardown: spec review round 1, through the command (harness in test_web_teardown.py)."""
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

    def test_refuses_commands_that_get_around_the_check_or_change_the_pinned_tool(self):
        self.start()
        for args in (('mcp',), ('chat', 'open my mail'), ('plugin', 'add', 'x'), ('install',), ('upgrade',)):
            self.refused(*args)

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
