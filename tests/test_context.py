import copy
import tempfile
import unittest
import io
import threading
from pathlib import Path
from unittest.mock import patch
import context
import server
from model import prepare_model_context, validate_grounding, render_validated_facts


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

    def test_excluded_source_text_never_enters_model_input(self):
        snapshot = context.get_context()
        request = prepare_model_context(snapshot)
        self.assertEqual(request['sources'], snapshot['sources'])
        self.assertTrue(snapshot['excluded_evidence'][0]['text'])
        for source in request['excluded_evidence']:
            self.assertEqual(set(source), {'evidence_id','locator','reason'})

    def test_conflict_explanation_must_not_deny_recorded_approval(self):
        snapshot = context.get_context(scenario='conflict')
        with self.assertRaises(ValueError):
            validate_grounding('NIM-047 v3: SYS-047, EML-071 e EML-072. A v3 não foi aprovada.', snapshot)
        validate_grounding('NIM-047 v3: SYS-047 vigente; EML-071 aprova e EML-072 suspende. As duas decisões exigem revisão humana.', snapshot)

    def test_model_structured_facts_cannot_invert_source_versions(self):
        snapshot=context.get_context(scenario='B')
        facts=prepare_model_context(snapshot)['resolved_facts']
        value={'contract_id':'NIM-047','system_version':'v3','formal_decisions':facts['formal_decisions'],'reason_code':'version_mismatch'}
        text=render_validated_facts(value,snapshot)
        self.assertIn('SYS-047 indica v3; EML-071 aprova v2',text)
        with self.assertRaises(ValueError):render_validated_facts({**value,'system_version':'v2'},snapshot)
        with self.assertRaises(ValueError):render_validated_facts({**value,'reason_code':'same_version'},snapshot)

    def test_explanation_preserves_versions_and_does_not_invert_their_sources(self):
        with self.assertRaises(ValueError):
            validate_grounding('O contrato está vigente e foi aprovado.', context.get_context(scenario='B'))
        validate_grounding('NIM-047: SYS-047 indica v3, mas EML-071 aprova v2. Solicitar aprovação atual para revisão humana.', context.get_context(scenario='B'))
        with self.assertRaises(ValueError):
            validate_grounding('A v3 foi aprovada; o sistema aponta para a versão v2 como vigente.',context.get_context(scenario='B'))
        with self.assertRaises(ValueError):
            validate_grounding('Sistema v3, e-mail v2. Existem conflitos formais.',context.get_context(scenario='B'))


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
            repeated_a = server.execute(self.sid,'A')
            replay_a = server.execute(self.sid,'B',replay=True)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(len(duplicate['runs']), 2)
        self.assertTrue(duplicate['duplicate'])
        self.assertEqual(duplicate['events'][-1]['type'], 'duplicate_ignored')
        self.assertEqual(a['run']['context']['sources'][1]['version'], 'v3')
        self.assertEqual(b['run']['context']['sources'][1]['version'], 'v2')
        self.assertNotEqual(a['run']['run_id'], b['run']['run_id'])
        self.assertEqual(repeated_a['run']['run_id'], replay_a['run']['run_id'])
        self.assertEqual(replay_a['run']['scenario'], 'A')
        self.assertFalse(server.history('b'*32)['runs'])

    def test_ai_failure_labelled_fallback(self):
        result = server.execute(self.sid,'ai_failure')['run']
        self.assertEqual(result['execution_mode'],'deterministic_fallback')
        self.assertEqual(result['ai_state'],'IA indisponível')
        self.assertFalse(result['model_audit']['context_consumed'])
        self.assertEqual(result['recommendation'],'Pode seguir para conferência final')


class AdmissionTests(unittest.TestCase):
    def test_session_quota_cannot_exhaust_other_visitors(self):
        with patch.object(server, 'ACTION_TIMES', server.OrderedDict()):
            for _ in range(20):
                self.assertTrue(server.admit_action('a'*32))
            self.assertFalse(server.admit_action('a'*32))
            self.assertTrue(server.admit_action('b'*32))

    def handler(self, length):
        handler = object.__new__(server.Handler)
        handler.headers = {'Content-Length':length}
        handler.path = '/api/run'
        handler.rfile = io.BytesIO(b'{}')
        handler.send = unittest.mock.Mock()
        return handler

    def test_invalid_or_oversized_length_rejected_before_body_read(self):
        for length, status in [('-1',400),('abc',400),('4097',413)]:
            handler = self.handler(length)
            with patch.object(server,'admit_action',return_value=True):
                handler.do_POST()
            self.assertEqual(handler.send.call_args.args[0], status)
            self.assertEqual(handler.rfile.tell(), 0)

    def test_busy_model_does_not_queue_another_execution(self):
        import json
        handler = self.handler('0')
        body = json.dumps({'session_id':'a'*32}).encode()
        handler.headers['Content-Length'] = str(len(body))
        handler.rfile = io.BytesIO(body)
        with patch.object(server,'admit_action',return_value=True), patch.object(server,'EXECUTION_SLOTS',threading.BoundedSemaphore(0)), patch.object(server,'execute') as execute:
            handler.do_POST()
        self.assertEqual(handler.send.call_args.args[0],429)
        execute.assert_not_called()


if __name__ == '__main__':
    unittest.main()
