"""web-teardown, depth one (#238): sign-in walls, card counts, image facts, inline code search and the
tests' own socket links. Through the command, like test_web_teardown.py, whose harness this shares.

Run: python3 -m unittest discover -s scripts/tests -p 'test_web_teardown_depth_one.py' -v
"""
import io
import os
from pathlib import Path
import tempfile
import unittest

from test_web_teardown import Teardown


def socket_links(under):
    """The socket links the command made that point into a folder."""
    found = []
    for base in {Path('/tmp'), Path(tempfile.gettempdir())}:
        for link in base.glob('wt-*'):
            try:
                if os.readlink(link).startswith(str(under)):
                    found.append(link)
            except OSError:
                continue
    return found


class SocketLinkTest(unittest.TestCase):
    """The harness deletes the socket links its runs made, as `end` and `wipe` do."""

    def test_a_run_left_in_progress_leaves_no_link(self):
        seen = {}

        class Unfinished(Teardown):
            def runTest(self):
                self.start()
                self.run_cmd('ab', 'open', 'https://example.com/')
                seen.update(root=self.root, made=len(socket_links(self.root)))

        result = unittest.TextTestRunner(stream=io.StringIO()).run(Unfinished())
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)
        self.assertEqual(seen['made'], 1, 'the run made its link')
        self.assertEqual(socket_links(seen['root']), [])


if __name__ == '__main__':
    unittest.main()
