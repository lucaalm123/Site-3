import base64
import copy
import io
import tempfile
import sqlite3
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from unittest.mock import Mock
from types import SimpleNamespace
import batch

FIXTURES=Path(__file__).resolve().parents[1]/'public/demo-files'


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.patcher=patch.object(batch,'DB',Path(self.temp.name)/'test.sqlite3');self.patcher.start()
        self.sid='a'*32
    def tearDown(self):
        self.patcher.stop();self.temp.cleanup()
    def upload(self,pattern='NIM*.pdf'):
        for path in FIXTURES.glob(pattern):batch.mutate(self.sid,'upload',{'name':path.name,'content_b64':base64.b64encode(path.read_bytes()).decode()})
        return batch.get_state(self.sid)
    def process(self):
        for d in batch.get_state(self.sid)['documents']:batch.mutate(self.sid,'process',{'document_id':d['id']})
        return batch.get_state(self.sid)
    def nimbo(self):
        self.upload();s=self.process();return s['documents'][0]
    def review(self,d,**kwargs):
        return batch.mutate(self.sid,'review',{'document_id':d['id'],'key':'retention','decision':'confirm','reviewer':'Ana / Jurídico','justification':'Conferi as cláusulas e a versão da política.',**kwargs})

    def test_real_pdf_docx_upload_partial_failure_and_five_outcomes(self):
        self.upload('*');s=self.process();docs={d['contract_id']:d for d in s['documents']}
        self.assertEqual(len(docs),5)
        for cid,status in [('NIM-047','Divergência'),('AUR-012','Conforme'),('SOL-031','Conforme · exceção'),('DEL-022','Fontes conflitantes')]:self.assertEqual(docs[cid]['cells']['retention']['analysis']['status'],status)
        self.assertEqual(docs['NIM-047']['cells']['retention']['analysis']['answer'],'60 dias')
        self.assertEqual(docs['NIM-047']['cells']['retention']['analysis']['expected'],'30 dias')
        self.assertEqual(len([d for d in docs.values() if d['error']]),1)
        self.assertNotIn('raw_b64',s['documents'][0])

    def test_oversized_docx_does_not_occupy_a_slot_before_split_uploads(self):
        def content(count):
            buffer=io.BytesIO()
            xml='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+('<w:p><w:r><w:t>Linha</w:t></w:r></w:p>'*count)+'</w:body></w:document>'
            with zipfile.ZipFile(buffer,'w') as archive:archive.writestr('word/document.xml',xml)
            return base64.b64encode(buffer.getvalue()).decode()
        with self.assertRaisesRegex(ValueError,'1000'):batch.mutate(self.sid,'upload',{'name':'extenso.docx','content_b64':content(1001)})
        self.assertEqual(batch.get_state(self.sid)['documents'],[])
        for count in (1000,1):batch.mutate(self.sid,'upload',{'name':f'parte-{count}.docx','content_b64':content(count)})
        docs=batch.get_state(self.sid)['documents']
        self.assertEqual(sum(len(doc['segments']) for doc in docs),1001)
        self.assertFalse(any(doc['error'] for doc in docs))
        self.assertEqual(batch.get_state('b'*32)['documents'],[])

    def test_literal_citation_rejects_missing_quote_in_pointed_version(self):
        d=self.nimbo();a=d['cells']['retention']['analysis']
        cited=batch.citation(self.sid,d['id'],'retention',d['id'],a['run_id'])
        self.assertIn('60 dias',cited['highlight'])
        with batch.transaction(self.sid) as s:
            next(x for x in s['documents'] if x['id']==d['id'])['segments']=[]
        with self.assertRaises(ValueError):batch.citation(self.sid,d['id'],'retention',d['id'],a['run_id'])

    def test_revoked_source_yields_empty_answer_and_precise_state(self):
        d=self.nimbo();batch.mutate(self.sid,'source',{'action':'revoke'});s=batch.mutate(self.sid,'process',{'document_id':d['id'],'key':'retention'})
        a=s['documents'][0]['cells']['retention']['analysis'];self.assertEqual(a['answer'],'');self.assertEqual(a['status'],'Sem padrão aplicável')

    def test_out_of_scope_or_expired_exception_never_applied(self):
        d=self.nimbo();s=batch.get_state(self.sid);ex=copy.deepcopy(s['exceptions'][0]);ex['value']=60
        self.assertFalse(batch.applicable_exception(ex,d,'retention',60))
        ex['scope']['contract_id']='NIM-047';self.assertTrue(batch.applicable_exception(ex,d,'retention',60))
        ex['scope']['unit']='financeiro';self.assertFalse(batch.applicable_exception(ex,d,'retention',60))
        ex['scope']['unit']='juridico';ex['valid_until']='2026-12-05';self.assertFalse(batch.applicable_exception(ex,d,'retention',60))

    def test_review_survives_reload_and_reanalysis_does_not_overwrite(self):
        d=self.nimbo();old=d['cells']['retention']['analysis'];self.review(d)
        before=batch.get_state(self.sid)['documents'][0]['cells']['amount']['analysis']
        batch.mutate(self.sid,'source',{'action':'update'})
        flagged=batch.get_state(self.sid)['documents'][0]['cells'];self.assertTrue(flagged['retention']['context_updated']);self.assertFalse(flagged['amount']['context_updated'])
        s=batch.mutate(self.sid,'process',{'document_id':d['id'],'key':'retention'});c=s['documents'][0]['cells']['retention']
        self.assertEqual(c['analysis'],old);self.assertEqual(c['review']['status'],'Confirmado');self.assertEqual(c['candidate']['expected'],'20 dias')
        self.assertEqual(s['documents'][0]['cells']['amount']['analysis'],before)
        with self.assertRaises(ValueError):self.review(d)
        s=self.review(d,accept_candidate=True);self.assertEqual(len(s['decisions']),2);self.assertIsNone(s['documents'][0]['cells']['retention']['candidate'])
        self.assertEqual(batch.get_state(self.sid)['decisions'][-1]['scope']['contract_id'],'NIM-047')

    def test_approved_exception_is_persisted_with_scope_evidence_and_validity(self):
        d=self.nimbo();quote=d['cells']['retention']['analysis']['minuta']['text']
        with self.assertRaises(ValueError):self.review(d,decision='exception',approved=False)
        s=self.review(d,decision='exception',approved=True,evidence=quote,valid_from='2026-12-05',valid_until='2027-01-01')
        self.assertEqual(s['exceptions'][-1]['scope']['contract_id'],'NIM-047')
        s=batch.mutate(self.sid,'process',{'document_id':d['id'],'key':'retention'})
        self.assertEqual(s['documents'][0]['cells']['retention']['candidate']['status'],'Conforme · exceção')
        self.assertEqual(batch.get_state(self.sid)['exceptions'][-1]['evidence'],quote)
        future={**d,'version':'v4'}
        self.assertEqual(batch.analyse_cell(s,future,batch.QUESTIONS[2])['status'],'Conforme · exceção')

    def test_templates_are_versioned_and_missing_citation_stays_blank(self):
        d=self.nimbo();s=batch.mutate(self.sid,'template',{'name':'Revisão institucional','question':'Prazo de pagamento','anchor':'Prazo de pagamento','type':'prazo','template_id':'BASE'})
        self.assertEqual([t['version'] for t in s['templates']],[1,2])
        s=batch.mutate(self.sid,'process',{'document_id':d['id']});q=batch.active_template(s)['questions'][-1];a=s['documents'][0]['cells'][q['key']]['analysis'];self.assertEqual(a['answer'],'');self.assertEqual(a['status'],'Não localizado na minuta')
        s=batch.mutate(self.sid,'select_template',{'template_id':'BASE','version':1});self.assertEqual(len(batch.active_template(s)['questions']),7)

    def test_repeated_reanalysis_keeps_every_candidate_and_old_decision(self):
        d=self.nimbo();self.review(d);s=batch.get_state(self.sid)
        seen=set()
        for _ in range(23):
            batch.process_document(s,d['id'],'retention')
            c=s['documents'][0]['cells']['retention'];seen.add(c['candidate']['run_id'])
        self.assertEqual(c['review']['status'],'Confirmado')
        self.assertEqual(len(c['history']),23)
        self.assertTrue(seen <= {h['run_id'] for h in c['history']}|{c['candidate']['run_id']})

    def test_reading_unknown_batches_does_not_persist_them(self):
        for i in range(5):batch.get_state(f'{i:032x}')
        with sqlite3.connect(batch.DB) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM batches').fetchone()[0],0)

    def test_contract_amount_is_not_collateral_amount(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        d['segments'].insert(0,{'text':'Cláusula 0 - Valor da garantia: R$ 1.000,00.','locator':'Página 1','page':1})
        next(x for x in d['segments'] if 'Valor:' in x['text'])['text']='Cláusula 2 - Valor: R$ 200.000,00.'
        a=batch.analyse_cell(s,d,batch.QUESTIONS[1])
        self.assertEqual(a['value'],200000);self.assertEqual(a['status'],'Divergência')

    def test_text_value_preserves_its_own_colons(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])['text']='Cláusula 7 - Aprovação exigida: Comitê regional: Diretoria jurídica.'
        a=batch.analyse_cell(s,d,batch.QUESTIONS[-1])
        self.assertEqual(a['value'],'Comitê regional: Diretoria jurídica');self.assertEqual(a['status'],'Divergência')

    def test_empty_nested_party_field_is_not_conforming(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Contraparte:' in x['text'])
        for placeholder in ['Razão social:','Razão social: ______','______','N/A','Denominação social: ______','Razão social: ____; CNPJ: ____','Razão social: A definir','Nome: Não identificada']:
            with self.subTest(placeholder=placeholder):
                segment['text']='Cláusula 1 - Contraparte: '+placeholder
                a=batch.analyse_cell(s,d,batch.QUESTIONS[0])
                self.assertEqual(a['status'],'Não localizado na minuta');self.assertIsNone(a['value']);self.assertEqual(a['answer'],'')

    def test_blank_party_identifier_does_not_erase_name(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Contraparte:' in x['text'])
        for suffix in ['; CNPJ:','; CNPJ: ______',' CNPJ:']:
            with self.subTest(suffix=suffix):
                segment['text']='Cláusula 1 - Contraparte: Razão social: Nimbo Serviços'+suffix
                a=batch.analyse_cell(s,d,batch.QUESTIONS[0])
                self.assertEqual(a['value'],'Nimbo Serviços');self.assertEqual(a['status'],'Conforme');self.assertEqual(a['minuta']['text'],segment['text'])

    def test_party_name_and_identifier_can_appear_in_either_order(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Contraparte:' in x['text'])
        for fields,expected in [('CNPJ: ____; Razão social: Nimbo Serviços','Nimbo Serviços'),('Razão social: ____; CNPJ: 12.345.678/0001-90','CNPJ: 12.345.678/0001-90')]:
            with self.subTest(fields=fields):
                segment['text']='Cláusula 1 - Contraparte: '+fields
                a=batch.analyse_cell(s,d,batch.QUESTIONS[0])
                self.assertEqual(a['value'],expected);self.assertEqual(a['status'],'Conforme');self.assertEqual(a['minuta']['text'],segment['text'])

    def test_approval_sublabel_is_not_an_answer(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        for fields,expected in [('Responsável: ______','Não localizado na minuta'),('Responsável: Diretoria jurídica','Conforme'),('Responsável: Comitê regional: Diretoria jurídica','Divergência')]:
            with self.subTest(fields=fields):
                segment['text']='Cláusula 7 - Aprovação exigida: '+fields
                a=batch.analyse_cell(s,d,batch.QUESTIONS[-1])
                self.assertEqual(a['status'],expected)

    def test_explicit_approver_is_not_replaced_by_responsible_person(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        cases=[('Responsável: Diretoria jurídica; Aprovador: Conselho de administração','Divergência'),('Aprovador: Diretoria jurídica; Responsável: Conselho de administração','Conforme'),('Responsável: Diretoria jurídica; Aprovador: ____','Não localizado na minuta'),('Aprovador: Diretoria jurídica; Aprovador: Conselho de administração','Divergência')]
        for fields,expected in cases:
            with self.subTest(fields=fields):
                segment['text']='Cláusula 7 - Aprovação exigida: '+fields
                a=batch.analyse_cell(s,d,batch.QUESTIONS[-1]);self.assertEqual(a['status'],expected)

    def test_empty_party_identifiers_are_not_names(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Contraparte:' in x['text'])
        for fields in ['CNPJ: A definir','CNPJ: 123','CPF: Não informado','Razão social: ____; CNPJ: A definir']:
            with self.subTest(fields=fields):
                segment['text']='Cláusula 1 - Contraparte: '+fields
                a=batch.analyse_cell(s,d,batch.QUESTIONS[0]);self.assertEqual(a['status'],'Não localizado na minuta');self.assertEqual(a['answer'],'')

    def test_complementary_role_does_not_replace_declared_approval(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        for fields in ['Diretoria jurídica; Cargo: Advogado','Responsável: Diretoria jurídica; Cargo: Advogado','Responsável: ____; Cargo: Diretoria jurídica']:
            with self.subTest(fields=fields):
                segment['text']='Cláusula 7 - Aprovação exigida: '+fields
                a=batch.analyse_cell(s,d,batch.QUESTIONS[-1]);self.assertEqual(a['status'],'Conforme')

    def test_additional_approval_is_never_silently_discarded(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        cases=['Conselho de administração; Aprovador: Diretoria jurídica','Aprovador: Diretoria jurídica; Segundo aprovador: Conselho de administração']
        for fields in cases:
            with self.subTest(fields=fields):
                segment['text']='Cláusula 7 - Aprovação exigida: '+fields
                a=batch.analyse_cell(s,d,batch.QUESTIONS[-1]);self.assertEqual(a['status'],'Divergência');self.assertIn('Conselho de administração',a['value'])

    def test_equivalent_authorities_are_not_contradictory(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        segment['text']='Cláusula 7 - Aprovação exigida: Aprovador: Diretoria jurídica; Autoridade: DIRETORIA JURIDICA'
        a=batch.analyse_cell(s,d,batch.QUESTIONS[-1]);self.assertEqual(a['status'],'Conforme');self.assertEqual(a['value'],'Diretoria jurídica')

    def test_party_identifier_is_bounded_before_other_metadata(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Contraparte:' in x['text'])
        segment['text']='Cláusula 1 - Contraparte: CNPJ: 12.345.678/0001-90; Endereço: Rua Exemplo, 10'
        a=batch.analyse_cell(s,d,batch.QUESTIONS[0]);self.assertEqual(a['status'],'Conforme');self.assertEqual(a['value'],'CNPJ: 12.345.678/0001-90');self.assertEqual(a['minuta']['text'],segment['text'])

    def test_representative_does_not_identify_unnamed_party(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Contraparte:' in x['text'])
        for fields in ['Razão social: ____; Representante legal: Ana Silva','Representante legal: Ana Silva; Razão social: ____','Representante legal: Ana Silva']:
            with self.subTest(fields=fields):
                segment['text']='Cláusula 1 - Contraparte: '+fields
                a=batch.analyse_cell(s,d,batch.QUESTIONS[0]);self.assertEqual(a['status'],'Não localizado na minuta');self.assertEqual(a['answer'],'')

    def test_name_after_identifier_does_not_require_semicolon(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Contraparte:' in x['text'])
        segment['text']='Cláusula 1 - Contraparte: CNPJ: ____ Razão social: Nimbo Serviços'
        a=batch.analyse_cell(s,d,batch.QUESTIONS[0]);self.assertEqual(a['status'],'Conforme');self.assertEqual(a['value'],'Nimbo Serviços')

    def test_qualified_metadata_does_not_supply_a_party_name(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Contraparte:' in x['text'])
        for label in ['Representante da Contratada','Representante em nome da Contratada','Nome do representante da Contratada','Responsáveis pela Contratada','Endereço da Contratada','Contato da Contratante','Signatários da Contraparte']:
            with self.subTest(label=label):
                segment['text']='Cláusula 1 - Contraparte: CNPJ: ____ '+label+': Ana Silva'
                a=batch.analyse_cell(s,d,batch.QUESTIONS[0]);self.assertEqual(a['status'],'Não localizado na minuta');self.assertEqual(a['answer'],'')
        self.assertEqual(batch.text_field_value('Razão social: Representante Comercial Ltda CNPJ: ____','counterparty'),'Representante Comercial Ltda')

    def test_personal_child_caption_is_not_a_new_party_field(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Contraparte:' in x['text'])
        for prefix in ['','CNPJ: ____ ','CNPJ: ____; ']:
            for separator in [' - ',' – ',' — ',': ',' / ']:
                with self.subTest(prefix=prefix,separator=separator):
                    segment['text']='Cláusula 1 - Contraparte: '+prefix+'Representante legal'+separator+'Nome: Ana Silva'
                    a=batch.analyse_cell(s,d,batch.QUESTIONS[0]);self.assertEqual(a['status'],'Não localizado na minuta');self.assertEqual(a['answer'],'')

    def test_explicit_party_owner_resets_personal_caption_scope(self):
        for owner in ['Nome da contraparte','Nome da empresa','Nome da parte','Contratada','Contratante','Contraparte']:
            for separator in [': ',' - ','; ']:
                with self.subTest(owner=owner,separator=separator):
                    self.assertEqual(batch.text_field_value('Representante legal'+separator+owner+': Nimbo Serviços','counterparty'),'Nimbo Serviços')

    def test_root_party_name_is_preserved_before_optional_metadata(self):
        for name in ['Nimbo Serviços Ltda','Contato Serviços Ltda','Representante Comercial Ltda','Responsável Serviços Ltda']:
            for tail in ['; CNPJ: ____','; Nome fantasia: Nimbo Digital','; CNPJ: ____; Nome fantasia: Nimbo Digital']:
                with self.subTest(name=name,tail=tail):
                    self.assertEqual(batch.text_field_value(name+tail,'counterparty'),name)

    def test_personal_header_with_delimiter_does_not_identify_missing_party(self):
        for delimiter in [' — ',' - ',' / ']:
            self.assertIsNone(batch.text_field_value('Representante da contratada'+delimiter+'Nome da empresa: ____','counterparty'))

    def test_missing_marker_does_not_override_filled_trade_name(self):
        for marker in ['N/D','n / d','N.D.','N-D','N/A']:
            self.assertEqual(batch.text_field_value(marker+'; Nome fantasia: Nimbo Digital','counterparty'),'Nimbo Digital')

    def test_qualified_identifier_is_not_a_party_name(self):
        for value in ['CNPJ: ____ CNPJ da Contratada: 123','CNPJ da Contratada: A definir','CNPJ da primeira Contratada: 123','CNPJ do representante da Contratada: 12.345.678/0001-90']:
            with self.subTest(value=value):self.assertIsNone(batch.text_field_value(value,'counterparty'))
        self.assertEqual(batch.text_field_value('CNPJ da Contratada: 12.345.678/0001-90','counterparty'),'CNPJ: 12.345.678/0001-90')

    def test_metadata_word_in_company_name_does_not_absorb_next_name_field(self):
        for company in ['Contato Serviços Ltda','Representante Comercial Ltda','Responsável Soluções Ltda']:
            with self.subTest(company=company):
                self.assertEqual(batch.text_field_value('Razão social: '+company+' Nome fantasia: Contato Digital','counterparty'),company)

    def test_establishment_annotation_does_not_erase_valid_identifier(self):
        for label in ['CNPJ da Contratada (matriz)','CNPJ da Contratada (filial)','CNPJ da Contratada [matriz]','CNPJ (matriz) da Contratada','CNPJ(matriz)']:
            with self.subTest(label=label):
                self.assertEqual(batch.text_field_value(label+': 12.345.678/0001-90','counterparty'),'CNPJ: 12.345.678/0001-90')
                self.assertIsNone(batch.text_field_value(label+': 123','counterparty'))
                self.assertIsNone(batch.text_field_value(label+': 12345678900','counterparty'))
        self.assertEqual(batch.text_field_value('CPF(matriz): 123.456.789-00','counterparty'),'CPF: 123.456.789-00')

    def test_approval_history_does_not_replace_current_requirement(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        segment['text']='Cláusula 7 - Aprovação exigida: Responsável: Conselho de administração; Histórico de aprovação: Diretoria jurídica'
        a=batch.analyse_cell(s,d,batch.QUESTIONS[-1]);self.assertEqual(a['status'],'Divergência');self.assertEqual(a['value'],'Conselho de administração')

    def test_named_contracting_party_after_empty_identifier(self):
        for label in ['Contratada','Contratante','Contraparte']:
            for separator in ['; ',' ']:
                with self.subTest(label=label,separator=separator):
                    self.assertEqual(batch.text_field_value('CNPJ: ____'+separator+label+': Nimbo Serviços','counterparty'),'Nimbo Serviços')

    def test_pre_signature_approval_is_a_current_requirement(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        segment['text']='Cláusula 7 - Aprovação exigida: Aprovador: Diretoria jurídica; Aprovação anterior à assinatura: Conselho de administração'
        a=batch.analyse_cell(s,d,batch.QUESTIONS[-1]);self.assertEqual(a['status'],'Divergência');self.assertIn('Conselho de administração',a['value'])
        self.assertEqual(batch.text_field_value('Aprovador anterior: Conselho; Aprovador: Diretoria jurídica','approval'),'Diretoria jurídica')

    def test_historical_approver_keeps_its_role_with_version_qualifier(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        for label in ['Aprovador anterior (versão v2)','Aprovador anterior [v2]','Aprovadores anteriores (v2)','Aprovadores antigos (v2)','Aprovador anterior (versão v2, pré-assinatura)','Aprovador anterior (v 2, pré-assinatura)','Aprovadora anterior (v2, pré-assinatura)']:
            with self.subTest(label=label):
                segment['text']='Cláusula 7 - Aprovação exigida: '+label+': Conselho; Aprovador: Diretoria jurídica'
                a=batch.analyse_cell(s,d,batch.QUESTIONS[-1]);self.assertEqual(a['status'],'Conforme');self.assertEqual(a['value'],'Diretoria jurídica')
        self.assertEqual(batch.text_field_value('Aprovação anterior (à assinatura): Conselho','approval'),'Conselho')
        self.assertEqual(batch.text_field_value('Aprovação anterior (versão v3, pré-assinatura): Conselho','approval'),'Conselho')

    def test_pre_signature_qualifier_does_not_mark_requirement_as_history(self):
        for phase in ['pré-assinatura','pré assinatura','pré-celebração','pré-formalização','pré‑assinatura','pré–assinatura','antes da assinatura','prévia à assinatura','anterior à contratação','pré-contratação','anterior à entrega']:
            with self.subTest(phase=phase):
                value=batch.text_field_value('Aprovador: Diretoria jurídica; Aprovação anterior ('+phase+'): Conselho','approval')
                self.assertIn('Conselho',value)

    def test_approval_caption_version_is_compared_to_document_version(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        for version,expected in [('v3','Divergência'),('v2','Conforme')]:
            with self.subTest(version=version):
                segment['text']='Cláusula 7 - Aprovação exigida: Aprovador: Diretoria jurídica; Aprovador anterior (versão '+version+', pré-assinatura): Conselho'
                a=batch.analyse_cell(s,d,batch.QUESTIONS[-1]);self.assertEqual(a['status'],expected)
        for current in ['v2','v3','v4']:
            text='Aprovador: Diretoria jurídica; Aprovador anterior (versão '+current+', pré-assinatura): Conselho'
            self.assertIn('Conselho',batch.text_field_value(text,'approval',current))

    def test_unknown_or_other_object_version_does_not_discard_requirement(self):
        for version in [None,'não identificada','', 'v3']:
            for caption in ['Aprovação do Anexo (v2)','Aprovador anterior do Anexo (v2, pré-assinatura)']:
                with self.subTest(version=version,caption=caption):
                    text='Aprovador: Diretoria jurídica; '+caption+': Conselho'
                    self.assertIn('Conselho',batch.text_field_value(text,'approval',version))
        for version in [None,'não identificada','']:
            text='Aprovador: Diretoria jurídica; Aprovação (v2): Conselho'
            self.assertIn('Conselho',batch.text_field_value(text,'approval',version))

    def test_explicit_minuta_version_does_not_need_a_history_marker(self):
        for caption in ['Aprovação da minuta (v2)','Aprovação anterior à assinatura da versão v2 da minuta','Aprovação do contrato de serviços (v2)']:
            text='Aprovador: Diretoria jurídica; '+caption+': Conselho'
            with self.subTest(caption=caption):
                self.assertEqual(batch.text_field_value(text,'approval','v3'),'Diretoria jurídica')
                self.assertIn('Conselho',batch.text_field_value(text,'approval','não identificada'))

    def test_nested_document_caption_keeps_independent_object_approval(self):
        for caption in ['Aprovação da minuta do aditivo (v2)','Aprovação do instrumento do anexo (v2)','Aprovação do documento da política (v2)']:
            with self.subTest(caption=caption):
                value=batch.text_field_value('Aprovador: Diretoria jurídica; '+caption+': Conselho','approval','v3')
                self.assertIn('Conselho',value)

    def test_approval_metadata_is_not_an_additional_approver(self):
        d=self.nimbo();s=batch.get_state(self.sid)
        segment=next(x for x in d['segments'] if 'Aprovacao exigida:' in x['text'])
        segment['text']='Cláusula 7 - Aprovação exigida: Aprovador: Diretoria jurídica; Prazo: 10 dias; Observação: ____'
        a=batch.analyse_cell(s,d,batch.QUESTIONS[-1]);self.assertEqual(a['status'],'Conforme');self.assertEqual(a['value'],'Diretoria jurídica')

    def test_cannot_accept_candidate_after_its_source_is_revoked(self):
        d=self.nimbo();self.review(d)
        batch.mutate(self.sid,'source',{'action':'update'});batch.mutate(self.sid,'process',{'document_id':d['id'],'key':'retention'})
        batch.mutate(self.sid,'source',{'action':'revoke'})
        with self.assertRaisesRegex(ValueError,'Reprocesse'):self.review(d,accept_candidate=True)
        s=batch.get_state(self.sid);self.assertEqual(len(s['decisions']),1)

    def test_general_retention_change_does_not_flag_excluded_delta(self):
        self.upload('DEL*.docx');self.process()
        s=batch.mutate(self.sid,'source',{'action':'update'})
        c=s['documents'][0]['cells']['retention']
        self.assertFalse(c['context_updated']);self.assertEqual(set(c['analysis']['dependencies']),{'ATOM-DEL-A','ATOM-DEL-B'})

    def test_batch_read_credential_is_header_only_and_http_log_redacts_queries(self):
        import server
        handler=SimpleNamespace(path='/api/batch/state?session_id=not-the-credential',headers={'X-Batch-Session':self.sid},send=Mock())
        with patch.object(batch,'get_state',return_value={}) as read:
            server.Handler.do_GET(handler);read.assert_called_once_with(self.sid)
        handler.command='GET';handler.log_message=Mock()
        server.Handler.log_request(handler,200)
        self.assertNotIn('not-the-credential',str(handler.log_message.call_args))

    def test_export_is_traceable_and_formula_safe(self):
        d=self.nimbo();s=batch.get_state(self.sid);s['documents'][0]['name']='=HYPERLINK("bad")'
        csv=batch.export_csv(s).decode();self.assertIn("'=HYPERLINK",csv);self.assertIn('ATOM-RETENTION v1',csv);self.assertIn('60 dias',csv);self.assertIn('Pendente',csv)

if __name__=='__main__':unittest.main()
