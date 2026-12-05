import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import context
import server


class ContextTests(unittest.TestCase):
    def test_a_b_only_email_version_and_capture_metadata_change(self):
        a, b = context.get_context(scenario='A'), context.get_context(scenario='B')
        self.assertEqual(a['version'], b['version'])
        self.assertEqual(a['version'], 'v3')
        self.assertEqual(a['verification']['state'], 'aplicável')
        self.assertEqual(b['verification']['state'], 'divergente')
        ea, eb = a['sources'][1], b['sources'][1]
        self.assertEqual(ea['source_at'], eb['source_at'])
        self.assertEqual(ea['text'].replace('v3','v2'), eb['text'])
        self.assertEqual(a['sources'][0], b['sources'][0])

    def test_generic_recent_message_is_never_formal_approval(self):
        c = context.get_context(scenario='message_only')
        self.assertEqual(c['verification']['state'], 'evidência insuficiente')
        self.assertNotIn('MSG-018', [s['evidence_id'] for s in c['sources']])
        self.assertIn('Sem aprovação formal', c['excluded_evidence'][0]['reason'])

    def test_wrong_id_does_not_match_by_name(self):
        c = context.get_context(scenario='different_id')
        self.assertEqual(c['verification']['state'], 'evidência insuficiente')
        self.assertTrue(any('ID explícito' in s['reason'] for s in c['excluded_evidence']))

    def test_conflict_cannot_proceed(self):
        c = context.get_context(scenario='conflict')
        self.assertEqual(c['verification']['state'], 'conflito')
        self.assertIn('EML-072', [s['evidence_id'] for s in c['sources']])

    def test_unauthorized_approver_is_excluded(self):
        fixture = copy.deepcopy(context.FIXTURE)
        fixture['sources'][1]['authorized'] = False
        with patch.object(context, 'FIXTURE', fixture):
            c = context.get_context()
        self.assertEqual(c['verification']['state'], 'evidência insuficiente')
        self.assertTrue(any('autoridade' in s['reason'] for s in c['excluded_evidence']))

    def test_freshness_uses_validity_not_most_recent_mail(self):
        c = context.get_context(as_of='2026-12-05T14:00:00-03:00')
        self.assertEqual(c['version'], 'v2')
        self.assertEqual(c['verification']['state'], 'evidência insuficiente')
        self.assertEqual(len(c['sources']), 0)

    def test_unknown_contract_and_pre_rule_date_are_not_eligible(self):
        for c in [context.get_context(contract_id='OTHER'), context.get_context(as_of='2025-12-05T14:00:00-03:00')]:
            self.assertEqual(c['verification']['state'], 'evidência insuficiente')

    def test_evidence_provenance(self):
        c = context.get_context()
        for source in c['sources'] + c['excluded_evidence']:
            for key in ('evidence_id','source_id','source_at','captured_at','revision','origin','locator'):
                self.assertTrue(source[key])


class EventTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.patch = patch.object(server,'DB',Path(self.temp.name)/'test.sqlite3')
        self.patch.start()
        self.sid = 'a'*32

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def test_replay_deduplicated_original_snapshot_preserved(self):
        def mock_explain(c, fail=False):
            return {'recommendation':c['verification']['recommendation'],'explanation':'Teste sem inferência','evidence_ids':['SYS-047'],'execution_mode':'test_stub','model_audit':{}}
        with patch.object(server,'explain',side_effect=mock_explain) as model:
            a = server.execute(self.sid,'A')
            b = server.execute(self.sid,'B')
            duplicate = server.execute(self.sid,'B',replay=True)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(len(duplicate['runs']), 2)
        self.assertTrue(duplicate['duplicate'])
        self.assertEqual(duplicate['events'][-1]['type'], 'duplicate_ignored')
        self.assertEqual(a['run']['context']['sources'][1]['version'], 'v3')
        self.assertEqual(b['run']['context']['sources'][1]['version'], 'v2')
        self.assertNotEqual(a['run']['run_id'], b['run']['run_id'])
        self.assertFalse(server.history('b'*32)['runs'])

    def test_ai_failure_labelled_fallback(self):
        result = server.execute(self.sid,'ai_failure')['run']
        self.assertEqual(result['execution_mode'],'deterministic_fallback')
        self.assertEqual(result['ai_state'],'IA indisponível')
        self.assertFalse(result['model_audit']['context_consumed'])
        self.assertEqual(result['recommendation'],'Pode seguir para conferência final')


if __name__ == '__main__':
    unittest.main()
