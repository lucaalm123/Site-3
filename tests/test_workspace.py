import base64
import copy
import hashlib
import http.client
import io
import json
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import server
import workspace
import jurisprudence
import model


class QuietHandler(server.Handler):
    def log_message(self,*args):pass


class WorkspaceHTTPTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.patches=[patch.object(workspace,'DB',Path(self.directory.name)/'workspace.sqlite3'),patch.object(workspace,'STATE_DIR',Path(self.directory.name)),patch.object(jurisprudence,'_cache',{'status':'pending','last_attempt':None,'last_success':None,'next_check':None,'sources':[],'entries':[],'error':None})]
        for item in self.patches:item.start()
        self.http=ThreadingHTTPServer(('127.0.0.1',0),QuietHandler)
        self.thread=threading.Thread(target=self.http.serve_forever,daemon=True);self.thread.start()

    def tearDown(self):
        self.http.shutdown();self.http.server_close();self.thread.join()
        for item in reversed(self.patches):item.stop()
        self.directory.cleanup()

    def request(self,path,data=None,cookie=None,extra=None):
        connection=http.client.HTTPConnection('127.0.0.1',self.http.server_port,timeout=20)
        headers={'Content-Type':'application/json'}
        if cookie:headers['Cookie']=cookie
        headers.update(extra or {})
        connection.request('POST' if data is not None else 'GET','/api/workspace/'+path,None if data is None else json.dumps(data).encode(),headers)
        response=connection.getresponse();body=json.loads(response.read());status=response.status;result_headers=dict(response.getheaders());connection.close()
        return status,body,result_headers

    def create(self,company='Empresa fictícia'):
        status,body,headers=self.request('create',{'company':company})
        self.assertEqual(status,201)
        self.assertTrue(len(body['access_key'])==48)
        return headers['Set-Cookie'].split(';')[0],body['access_key']

    def document(self):
        return {'name':'minuta.txt','kind':'minuta','content_b64':base64.b64encode(b'Multa por atraso: 2%.').decode()}

    def test_private_state_requires_access(self):
        self.assertEqual(self.request('state')[0],401)

    def test_workspaces_are_isolated_and_login_recovers_only_the_key_owner(self):
        first,key=self.create('Empresa A')
        encoded=base64.b64encode(b'Multa por atraso de pagamento: 2%.').decode()
        status,body,_=self.request('upload',{'name':'minuta.txt','kind':'minuta','content_b64':encoded},first)
        self.assertEqual(status,200)
        identifier=body['documents'][0]['id']
        second,_=self.create('Empresa B')
        self.assertEqual(self.request('document?id='+identifier,cookie=second)[0],404)
        self.assertEqual(self.request('state',cookie=second)[1]['documents'],[])
        status,_,headers=self.request('login',{'access_key':key})
        self.assertEqual(status,200)
        restored=headers['Set-Cookie'].split(';')[0]
        self.assertEqual(self.request('state',cookie=restored)[1]['company'],'Empresa A')
        self.assertTrue('access_key' not in self.request('state',cookie=restored)[1])
        with workspace.connect() as db:
            row=db.execute('SELECT key_hash FROM workspaces WHERE key_hash=?',(hashlib.sha256(key.encode()).hexdigest(),)).fetchone()
        self.assertTrue(row is not None and row[0]!=key)

    def test_public_cookie_is_secure_host_only_and_http_only(self):
        status,_,headers=self.request('create',{'company':'Teste público'},extra={'Host':'vertice.example'})
        self.assertEqual(status,201)
        value=headers['Set-Cookie']
        self.assertTrue(value.startswith('__Host-vertice_workspace='))
        self.assertTrue(all(part in value for part in ('; Secure','; HttpOnly','; SameSite=Strict','; Path=/')))
        self.assertTrue('Domain=' not in value)

    def test_cross_site_and_form_posts_are_rejected(self):
        cookie,_=self.create()
        self.assertEqual(self.request('settings',{'monitor_enabled':False},cookie,{'Sec-Fetch-Site':'cross-site'})[0],403)
        self.assertEqual(self.request('settings',{'monitor_enabled':False},cookie,{'Content-Type':'text/plain'})[0],403)

    def test_invalid_document_is_a_controlled_error_and_not_stored(self):
        cookie,_=self.create()
        status,_,_=self.request('upload',{'name':'invalid.docx','kind':'base','content_b64':base64.b64encode(b'not a zip').decode()},cookie)
        self.assertEqual(status,400)
        self.assertEqual(self.request('state',cookie=cookie)[1]['documents'],[])

    def test_settings_types_and_duplicate_upload_are_validated(self):
        cookie,_=self.create()
        self.assertEqual(self.request('settings',{'monitor_enabled':'false'},cookie)[0],400)
        self.assertEqual(self.request('settings',{'watch_terms':['x']},cookie)[0],400)
        payload={'name':'base.txt','kind':'base','content_b64':base64.b64encode(b'Contexto empresarial ficticio.').decode()}
        self.assertEqual(self.request('upload',payload,cookie)[0],200)
        self.assertEqual(self.request('upload',payload,cookie)[0],400)
        self.assertEqual(len(self.request('state',cookie=cookie)[1]['documents']),1)

    def test_anonymous_signups_cannot_permanently_consume_global_slots(self):
        payload=json.dumps({'company':'Fixture','created_at':workspace.now(),'documents':[],'reviews':{},'settings':{'monitor_enabled':True,'ai_enabled':True,'watch_terms':[]}})
        with workspace.connect() as db:db.executemany('INSERT INTO workspaces VALUES (?,?,?)',[(str(i),'fixture-'+str(i),payload) for i in range(1000)])
        for _ in range(6):self.assertEqual(self.request('create',{'company':'Fictícia'})[0],201)
        self.assertEqual(self.request('create',{'company':'Excesso'})[0],429)

    def test_only_unused_empty_drafts_expire(self):
        state={'company':'Rascunho','created_at':'2000-01-01T00:00:00+00:00','documents':[],'reviews':{},'settings':{'monitor_enabled':True,'ai_enabled':True,'watch_terms':[]}}
        with workspace.connect() as db:
            db.execute('INSERT INTO workspaces VALUES (?,?,?)',('empty','empty',json.dumps(state)))
            with_file={**state,'documents':[{'id':'file'}]}
            db.execute('INSERT INTO workspaces VALUES (?,?,?)',('files','files',json.dumps(with_file)))
            with_settings={**state,'settings':{**state['settings'],'watch_terms':['locação']}}
            db.execute('INSERT INTO workspaces VALUES (?,?,?)',('settings','settings',json.dumps(with_settings)))
            workspace.prune_empty(db)
            self.assertEqual({r[0] for r in db.execute('SELECT id FROM workspaces')},{'files','settings'})

    def test_deleting_the_last_document_does_not_expire_a_used_workspace(self):
        cookie,_=self.create('Já utilizado')
        with workspace.connect() as db:
            row=db.execute('SELECT id,payload FROM workspaces').fetchone();state=json.loads(row[1])
            state['created_at']='2000-01-01T00:00:00+00:00'
            db.execute('UPDATE workspaces SET payload=? WHERE id=?',(json.dumps(state),row[0]))
        _,state,_=self.request('upload',self.document(),cookie)
        self.assertEqual(self.request('delete',{'id':state['documents'][0]['id']},cookie)[0],200)
        with workspace.connect() as db:workspace.prune_empty(db)
        self.assertEqual(self.request('state',cookie=cookie)[0],200)

    def test_storage_budget_also_covers_signups_but_never_blocks_cleanup(self):
        cookie,_=self.create('Orçamento')
        _,state,_=self.request('upload',self.document(),cookie)
        with patch.object(workspace,'MAX_STATE_BYTES',1):
            self.assertEqual(self.request('create',{'company':'Sem espaço'})[0],507)
            self.assertEqual(self.request('delete',{'id':state['documents'][0]['id']},cookie)[0],200)


class CourtEvidenceTests(unittest.TestCase):
    def source(self):return {'key':'test','title':'Terceira Turma','resource_url':'https://dadosabertos.web.stj.jus.br/example.json','url':'https://dadosabertos.web.stj.jus.br/group/jurisprudencia','available_at':'2026-11-13','license':'Fixture de teste'}

    def entry(self):return jurisprudence.record({'id':'TEST-1','numeroRegistro':'202301066699','numeroProcesso':'0001','siglaClasse':'REsp','dataPublicacao':'DJEN DATA:01/10/2026','ementa':'Contrato de serviços. Multa por atraso e cláusula penal. A incidência da Súmula 7 depende do reexame do caso.'},self.source())

    def state(self):
        return {'settings':{'watch_terms':[]},'reviews':{},'documents':[{'id':'D1','name':'minuta-ficticia.txt','kind':'minuta','sha256':'hash-minuta','segments':[{'text':'Contrato de serviços. Multa por atraso de 2%.','locator':'Linha 1'}]}]}

    def test_result_field_is_never_treated_as_available_decision_text(self):
        self.assertIsNone(jurisprudence.record({'teor':'Negando'},self.source()))
        item=self.entry()
        self.assertEqual(item['publication'],'2026-10-01')
        self.assertEqual(item['available_at'],'2026-11-13')
        self.assertIn('não consultado',item['full_text_status'])

    def test_matching_is_local_quotes_are_literal_and_context_changes_reopen_review(self):
        entry=self.entry();state=self.state()
        with patch.object(jurisprudence,'_cache',{'entries':[entry]}),patch.object(jurisprudence,'fetch_json') as network:
            first=jurisprudence.matches(state)[0]
            state['reviews'][first['id']]={'status':'revisado'}
            self.assertEqual(jurisprudence.matches(state)[0]['review']['status'],'revisado')
            state['documents'].append({'id':'B1','name':'politica.txt','kind':'base','sha256':'new-base','segments':[{'text':'Multa exige análise da empresa.','locator':'Linha 1'}]})
            second=jurisprudence.matches(state)[0]
            self.assertNotEqual(first['id'],second['id'])
            self.assertEqual(second['review']['status'],'pendente')
            self.assertTrue(second['document_quote'] in state['documents'][0]['segments'][0]['text'])
            self.assertTrue(second['decision_quote'] in entry['text'])
            self.assertEqual(second['base_quotes'][0]['locator'],'Linha 1')
            self.assertTrue(bool(second['cautions']))
            network.assert_not_called()

    def test_official_fetch_rejects_non_court_and_insecure_urls(self):
        for url in ['http://dadosabertos.web.stj.jus.br/x','https://stj.jus.br.evil.example/x','https://127.0.0.1/','https://stj.jus.br@evil.example/']:
            self.assertFalse(jurisprudence.official(url))
            with self.assertRaises(ValueError):jurisprudence.fetch_json(url)

    def test_quote_offsets_stay_literal_with_expanding_pdf_ligatures(self):
        text='ﬁ'*400+' Multa contratual de 2% por atraso.'
        quote=jurisprudence.quote(text,r'\bmulta\b')
        self.assertTrue(quote in text and 'Multa' in quote)

    def test_extra_topic_never_narrows_an_existing_legal_topic(self):
        state=self.state();state['documents'][0]['segments'][0]['text']='A cláusula penal compensatória exige revisão.'
        with patch.object(jurisprudence,'_cache',{'entries':[self.entry()]}):
            expected=jurisprudence.matches(state)[0]['id']
            for term in ['Multa','MULTA','multa']:
                state['settings']['watch_terms']=[term]
                self.assertEqual(jurisprudence.matches(state)[0]['id'],expected)

    def test_review_queue_shares_slots_and_advances_without_losing_review(self):
        state=self.state()
        state['documents'].append({**copy.deepcopy(state['documents'][0]),'id':'D2','name':'outra-minuta.txt','sha256':'other-hash'})
        entries=[{**self.entry(),'id':str(i),'title':'REsp '+str(i)} for i in range(45)]
        with patch.object(jurisprudence,'_cache',{'entries':entries}):
            first=jurisprudence.matches(state)
            self.assertEqual({m['document_id'] for m in first},{'D1','D2'})
            self.assertEqual(len(first),30)
            old={m['id'] for m in first}
            state['reviews'][first[0]['id']]={'status':'descartado','at':'2026-12-05T19:00:00+00:00'}
            refreshed=jurisprudence.matches(state)
            self.assertTrue(any(m['id'] not in old and m['review']['status']=='pendente' for m in refreshed))
            self.assertTrue(any(m['id']==first[0]['id'] and m['review']['status']=='descartado' for m in refreshed))

    def test_local_ai_rejects_nonliteral_or_extra_claims(self):
        original='Multa por atraso deve ser analisada no contexto contratual.'
        fake=SimpleNamespace(create_chat_completion=lambda **kwargs:{'choices':[{'message':{'content':json.dumps({'document_quote':original,'decision_quote':'Conclusão inventada não presente na fonte.'})}}]})
        with patch.object(model,'_model',fake),patch.object(model,'MODEL_PATH',SimpleNamespace(name='fixture.gguf',is_file=lambda:True)),patch.dict('sys.modules',{'llama_cpp':SimpleNamespace(Llama=lambda **kwargs:fake)}):
            result=model.select_legal_quotes(original,original)
        self.assertEqual(result['execution_mode'],'deterministic_selection')
        self.assertFalse(result['audit']['validated'])

    def test_local_ai_can_only_return_validated_literal_pairs(self):
        original='Multa por atraso deve ser analisada no contexto contratual.'
        fake=SimpleNamespace(create_chat_completion=lambda **kwargs:{'choices':[{'message':{'content':json.dumps({'document_quote':original,'decision_quote':original})}}]})
        with patch.object(model,'_model',fake),patch.object(model,'MODEL_PATH',SimpleNamespace(name='fixture.gguf',is_file=lambda:True)),patch.dict('sys.modules',{'llama_cpp':SimpleNamespace(Llama=lambda **kwargs:fake)}):
            result=model.select_legal_quotes(original,original)
        self.assertEqual(result['execution_mode'],'real_model')
        self.assertTrue(result['audit']['validated'])

    def test_fallback_distinguishes_missing_model_from_nonliteral_quotes(self):
        document='Multa por atraso de pagamento: 2%.';decision='Multa compensatória por inadimplemento total.'
        with patch.object(model,'MODEL_PATH',SimpleNamespace(name='ausente.gguf',is_file=lambda:False)):
            result=model.select_legal_quotes(document,decision)
        self.assertEqual(result['fallback_reason'],'model_missing')
        self.assertIn('não está disponível',result['notice'])
        value={'document_quote':'Citação inventada sem fonte.','decision_quote':decision}
        fake=SimpleNamespace(create_chat_completion=lambda **kwargs:{'choices':[{'message':{'content':json.dumps(value)}}]})
        with patch.object(model,'MODEL_PATH',SimpleNamespace(name='fake.gguf',is_file=lambda:True)),patch.object(model,'_model',fake),patch.dict('sys.modules',{'llama_cpp':SimpleNamespace(Llama=object)}):
            result=model.select_legal_quotes(document,decision)
        self.assertEqual(result['fallback_reason'],'nonliteral_quotes')
        self.assertIn('não foram confirmadas literalmente',result['notice'])


class CompleteDocumentTests(unittest.TestCase):
    def test_txt_never_silently_loses_trailing_lines(self):
        with self.assertRaisesRegex(ValueError,'1000'):
            workspace.extract('extenso.txt',('\n'.join(['Linha']*1001)).encode())
        segments=workspace.extract('completo.txt',('\n'.join(['Linha']*999+['TERMO FINAL'])).encode())
        self.assertEqual(segments[-1]['text'],'TERMO FINAL')

    def test_docx_with_excess_paragraphs_is_rejected_not_truncated(self):
        buffer=io.BytesIO()
        xml='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+('<w:p><w:r><w:t>Linha</w:t></w:r></w:p>'*1001)+'</w:body></w:document>'
        with zipfile.ZipFile(buffer,'w') as archive:archive.writestr('word/document.xml',xml)
        with self.assertRaisesRegex(ValueError,'1000'):workspace.extract('extenso.docx',buffer.getvalue())


if __name__=='__main__':unittest.main()
