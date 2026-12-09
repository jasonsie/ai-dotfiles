"""Calls a journey step made: shapes and product markers, through `web-teardown analyze`."""
import json
import unittest

from web_teardown_run import SITE, Run, document, entry, script

SECRET = 'Fixture-Value-9x7'


class StepCalls(unittest.TestCase):
    def setUp(self):
        self.teardown = Run(self)
        self.teardown.page('/', [document(f'{SITE}/', '<html><body>Shop</body></html>'),
                                 script(f'{SITE}/main.js', 'boot()')])
        socket = f'wss://shop.invalid/live?token={SECRET}'
        self.step = self.teardown.step('save the draft', [
            entry(f'{SITE}/api/drafts/41', method='PUT', sent=json.dumps({'title': SECRET}),
                  text=json.dumps({'revision': 3})),
            entry(f'{SITE}/api/profile', method='PATCH', sent=json.dumps({'nickname': SECRET}), text='{"ok": true}')],
            sends=[{'url': socket, 'data': json.dumps({'op': 'insert', 'revision': 4, 'text': SECRET})},
                   {'url': socket, 'data': json.dumps({'op': 'delete', 'revision': 5})}])

    def test_writes_and_socket_sends_get_shapes(self):
        api = {item['name']: item for item in self.teardown.analyze()['api']}
        put = api['PUT /api/drafts/{id}']
        self.assertIn('title', put['flags']['request'])
        self.assertIn('revision', put['value'])
        self.assertEqual(put['flags']['in-steps'], 1)
        self.assertEqual(put['source']['load'], f'journey step {self.step}')
        self.assertIn('nickname', api['PATCH /api/profile']['flags']['request'])
        socket = next(item for item in api.values() if item['kind'] == 'websocket')
        self.assertEqual(socket['flags']['sent in steps'], 2)
        self.assertIn('op', ' '.join(socket['flags']['step shapes']))

    def test_a_preflight_in_the_steps_recording_is_observed(self):
        address = 'https://api.invalid/api/notes/7'
        asked = entry(address, 'Preflight', method='OPTIONS', status=204)
        asked['request']['headers'] = [{'name': 'access-control-request-method', 'value': 'PUT'}]
        self.teardown.step('rename it', [asked, entry(address, method='PUT', sent='{"title": "x"}', text='{}', at=1)])
        put = next(i for i in self.teardown.analyze()['api'] if i['name'] == 'PUT api.invalid/api/notes/{id}')
        self.assertEqual(put['flags']['preflight'], 'yes, recorded')

    def test_operations_and_procedures_count_step_calls(self):
        mutation = json.dumps({'operationName': 'Rename', 'query': 'mutation Rename { rename { id } }'})
        self.teardown.step('rename it', [
            entry(f'{SITE}/graphql', method='POST', sent=mutation, text='{"data": {"rename": {"id": 1}}}'),
            entry(f'{SITE}/api/trpc/draft.rename', method='POST', sent='{}', text='{"result": {"data": {}}}')])
        api = {item['name']: item for item in self.teardown.analyze()['api']}
        self.assertEqual(api['Rename']['flags']['in-steps'], 1)
        self.assertEqual(api['draft.rename']['flags']['in-steps'], 1)

    def test_sends_a_full_log_turned_away_are_said(self):
        step = self.teardown.step('type on', [])
        record = self.teardown.folder / f'capture/journeys/{step}/step.json'
        record.write_text(json.dumps({**json.loads(record.read_text()),
                                      'sends_missed': {f'wss://shop.invalid/live?token={SECRET}': 9}}))
        socket = next(i for i in self.teardown.analyze()['api'] if i['kind'] == 'websocket')
        self.assertEqual(socket['flags']['sent in steps'], 2)
        self.assertEqual(socket['flags']['step sends not logged'], "9 (the recorder's log was full)")
        self.assertNotIn(SECRET, self.teardown.written())

    def test_step_calls_score_the_product_markers(self):
        self.teardown.analyze()
        editor = next(row for row in self.teardown.product()['product']['ranking'] if row['type'] == 'editor')
        seen = {marker['marker'] for marker in editor['markers']}
        self.assertLessEqual({'autosave', 'operations-socket'}, seen)

    def test_no_value_a_step_sent_reaches_the_output(self):
        self.teardown.analyze()
        self.assertNotIn(SECRET, self.teardown.written())


if __name__ == '__main__':
    unittest.main()
