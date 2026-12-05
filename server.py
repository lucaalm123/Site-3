"""Vértice demo server. No external writes, credentials, signature or notification APIs."""
import hashlib
import json
import mimetypes
import os
import sqlite3
import threading
import socket
import uuid
import time
from collections import deque, OrderedDict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from context import get_context
from model import explain
import batch
import workspace
import jurisprudence

ROOT = Path(__file__).parent
STATE_DIR = Path(os.environ.get('VERTICE_STATE_DIR', str(Path.home() / '.local/state/vertice')))
STATE_DIR.mkdir(parents=True, exist_ok=True)
DB = STATE_DIR / 'history.sqlite3'
LOCK = threading.RLock()
EXECUTION_SLOTS = threading.BoundedSemaphore(2)
BATCH_SLOTS = threading.BoundedSemaphore(2)
RATE_LOCK = threading.Lock()
ACTION_TIMES = OrderedDict()


def admit_action(session_id, limit=20):
    with RATE_LOCK:
        now = time.monotonic()
        times = ACTION_TIMES.setdefault(session_id, deque())
        ACTION_TIMES.move_to_end(session_id)
        while len(ACTION_TIMES) > 1000:
            ACTION_TIMES.popitem(last=False)
        while times and times[0] < now - 60:
            times.popleft()
        if len(times) >= limit:
            return False
        times.append(now)
        return True


def connection():
    db = sqlite3.connect(DB, timeout=60)
    db.row_factory = sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS runs (run_id TEXT PRIMARY KEY, session_id TEXT, event_key TEXT, payload TEXT, UNIQUE(session_id,event_key))')
    db.execute('CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, session_id TEXT, payload TEXT)')
    return db


def history(session_id):
    with connection() as db:
        runs = [json.loads(r['payload']) for r in db.execute('SELECT payload FROM runs WHERE session_id=? ORDER BY rowid', (session_id,))]
        events = [json.loads(r['payload']) for r in db.execute('SELECT payload FROM events WHERE session_id=? ORDER BY id', (session_id,))]
    return {'session_id':session_id, 'runs':runs, 'events':events}


def execute(session_id, scenario='A', replay=False):
    with LOCK:
        prior = history(session_id)
        if replay:
            if not prior['runs']:
                raise ValueError('Execute uma rodada antes de reenviar o evento')
            last_event = next((event for event in reversed(prior['events']) if event.get('scenario')), None)
            scenario = last_event['scenario'] if last_event else prior['runs'][-1]['scenario']
        # Stable event identity; same normalized revision cannot produce another run.
        event_key = hashlib.sha256(json.dumps({'contract_id':'NIM-047','scenario':scenario,'source_revision':'2' if scenario == 'B' else '1'},sort_keys=True).encode()).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        with connection() as db:
            existing = db.execute('SELECT payload FROM runs WHERE session_id=? AND event_key=?', (session_id,event_key)).fetchone()
            if existing:
                db.execute('INSERT INTO events(session_id,payload) VALUES (?,?)', (session_id,json.dumps({'at':now,'type':'duplicate_ignored','label':'Reentrega idêntica ignorada · nenhuma rodada duplicada','event_id':event_key[:12],'scenario':scenario})))
                db.commit()
                return {**history(session_id), 'duplicate':True, 'run':json.loads(existing['payload'])}
        run_id = 'RUN-' + uuid.uuid4().hex[:10].upper()
        context = get_context(snapshot_id=run_id, scenario=scenario)
        result = explain(context, fail=scenario == 'ai_failure')
        run = {'run_id':run_id, 'scenario':scenario, 'executed_at':now, 'contract_id':'NIM-047', 'version':context['version'], 'state':context['verification']['state'],
               'as_of':context['as_of'], 'expected':context['verification']['recommendation'], 'observed':result['recommendation'],
               'context':context, 'excluded_evidence':context['excluded_evidence'], 'gaps_or_conflicts':context['gaps_or_conflicts'], 'next_action':context['next_action'], **result}
        event_type = 'source_updated' if scenario == 'B' else 'scenario_executed'
        events = [
            {'at':now,'type':event_type,'label':'EML-071 revisado: v3 → v2. Contrato afetado NIM-047 reaberto.' if scenario == 'B' else 'Fontes sintéticas capturadas · identidade e origem preservadas','event_id':event_key[:12],'scenario':scenario},
            {'at':now,'type':'context_retrieved','label':'Contexto selecionado → POL-ASS-01 v1 → verificação por ID, versão e autoridade','run_id':run_id},
            {'at':now,'type':'recommendation','label':result['recommendation'] + (' · IA local validada' if result['execution_mode']=='real_model' else ' · fallback determinístico'), 'run_id':run_id}
        ]
        with connection() as db:
            db.execute('INSERT INTO runs VALUES (?,?,?,?)', (run_id,session_id,event_key,json.dumps(run,ensure_ascii=False)))
            db.executemany('INSERT INTO events(session_id,payload) VALUES (?,?)', [(session_id,json.dumps(e,ensure_ascii=False)) for e in events])
        return {**history(session_id), 'duplicate':False, 'run':run}


class Handler(BaseHTTPRequestHandler):
    def log_request(self, code='-', size='-'):
        # Legacy case URLs may have query parameters; never record them.
        self.log_message('"%s %s" %s %s',self.command,urlparse(self.path).path,str(code),str(size))

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send(self, status, body, kind='application/json; charset=utf-8', headers=None):
        content = json.dumps(body,ensure_ascii=False).encode() if isinstance(body,(dict,list)) else body
        self.send_response(status)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(content)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','same-origin')
        for key,value in (headers or {}).items():self.send_header(key,value)
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; font-src 'self'; frame-ancestors 'self' https://*.devin.ai https://*.devinapps.com")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        url = urlparse(self.path)
        query = {k:v[0] for k,v in parse_qs(url.query).items()}
        try:
            if url.path.startswith('/api/workspace/'):
                return workspace.get(self,url.path,query)
            if url.path == '/api/health':
                feed=jurisprudence.snapshot()
                return self.send(200,{'ok':True,'synthetic_demo':True,'court_monitor':{key:feed[key] for key in ('status','last_attempt','last_success','entry_count','newest_publication')}})
            if url.path == '/api/batch/state':
                return self.send(200,batch.get_state(self.headers.get('X-Batch-Session','')))
            if url.path == '/api/batch/citation':
                return self.send(200,batch.citation(self.headers.get('X-Batch-Session',''),query.get('document_id'),query.get('key'),query.get('source_id'),query.get('run_id')))
            if url.path == '/api/batch/export':
                return self.send(200,batch.export_csv(batch.get_state(self.headers.get('X-Batch-Session',''))),'text/csv; charset=utf-8')
            if url.path == '/api/history':
                return self.send(200,history(query.get('session_id','')))
            if url.path in ('/api/context','/api/source'):
                h = history(query.get('session_id',''))
                run = next((r for r in h['runs'] if r['run_id']==query.get('snapshot_id')), None)
                if not run:
                    return self.send(404,{'error':'Snapshot introuvável'})
                context = run['context']
                if query.get('contract_id',context['contract_id']) != context['contract_id'] or query.get('as_of',context['as_of']) != context['as_of']:
                    return self.send(400,{'error':'ID ou data não correspondem ao snapshot imutável'})
                if url.path == '/api/source':
                    sources = context['sources'] + context['excluded_evidence']
                    source = next((s for s in sources if s['evidence_id']==query.get('evidence_id')), None)
                    return self.send(200,source) if source else self.send(404,{'error':'Fonte introuvável'})
                return self.send(200,context)
            name = {'/':'home.html','/entrar':'entry.html','/app':'workspace.html','/demo':'index.html','/pitch':'pitch.html','/batch':'batch.html','/studio':'studio.html'}.get(url.path,url.path.lstrip('/'))
            file = (ROOT/'public'/name).resolve()
            if not file.is_relative_to((ROOT/'public').resolve()) or not file.is_file():
                return self.send(404,{'error':'Página não encontrada'})
            return self.send(200,file.read_bytes(),mimetypes.guess_type(str(file))[0] or 'application/octet-stream')
        except PermissionError as exc:
            self.send(401,{'error':str(exc)})
        except (ValueError,KeyError) as exc:
            self.send(400,{'error':str(exc)})

    def do_POST(self):
        try:
            raw_length = self.headers.get('Content-Length','0')
            if not raw_length.isdecimal() or self.headers.get('Transfer-Encoding'):
                return self.send(400,{'error':'Comprimento de corpo inválido'})
            length = int(raw_length)
            if length > (7*1024*1024 if self.path in ('/api/batch/upload','/api/workspace/upload') else 16384 if self.path.startswith(('/api/batch/','/api/workspace/')) else 4096):
                return self.send(413,{'error':'Pedido muito grande'})
            if self.path.startswith('/api/workspace/'):
                if self.headers.get('Content-Type','').split(';')[0].strip().lower()!='application/json' or self.headers.get('Sec-Fetch-Site')=='cross-site':
                    return self.send(403,{'error':'Envie o pedido pela interface do Vértice.'})
            data = json.loads(self.rfile.read(length) or '{}')
            if not isinstance(data,dict):
                raise ValueError('O corpo deve ser um objeto JSON')
            if self.path.startswith('/api/workspace/'):
                peer=(self.headers.get('X-Forwarded-For','').split(',')[-1].strip() or self.client_address[0])[:100]
                if not admit_action(peer+':workspace',60):return self.send(429,{'error':'Limite temporário. Aguarde um minuto.'})
                slot=BATCH_SLOTS if self.path.endswith('/upload') else EXECUTION_SLOTS if self.path.endswith('/ai') else None
                if slot and not slot.acquire(blocking=False):return self.send(429,{'error':'Processamento ocupado. Tente em instantes.'})
                try:return workspace.post(self,self.path,data)
                finally:
                    if slot:slot.release()
            if self.path.startswith('/api/batch/'):
                sid=data.get('session_id','')
                if not isinstance(sid,str) or not re_session(sid):
                    raise ValueError('Sessão do lote inválida')
                if not admit_action(sid+':batch',120):
                    return self.send(429,{'error':'Limite temporário desta sessão de lote'})
                if not BATCH_SLOTS.acquire(blocking=False):
                    return self.send(429,{'error':'Extração ocupada. Tente novamente em instantes.'})
                try:
                    return self.send(200,batch.mutate(sid,self.path.rsplit('/',1)[1],data))
                finally:
                    BATCH_SLOTS.release()
            if self.path == '/api/reset':
                # A reset forks a new demonstration, preserving the previous audit.
                return self.send(200,{'session_id':uuid.uuid4().hex,'runs':[],'events':[]})
            if self.path == '/api/run':
                sid = data.get('session_id','')
                if not isinstance(sid,str) or not re_session(sid):
                    raise ValueError('Sessão inválida; reinicie a demo')
                if data.get('scenario','A') not in ('A','B','different_id','message_only','conflict','ai_failure'):
                    raise ValueError('Cenário desconhecido')
                if not admit_action(sid):
                    return self.send(429,{'error':'Limite temporário desta sessão. Aguarde um minuto.'})
                if not EXECUTION_SLOTS.acquire(blocking=False):
                    return self.send(429,{'error':'Modelo ocupado. Tente novamente após a rodada atual.'})
                try:
                    return self.send(200,execute(sid,data.get('scenario','A'),bool(data.get('replay',False))))
                finally:
                    EXECUTION_SLOTS.release()
            self.send(404,{'error':'Rota não encontrada'})
        except PermissionError as exc:
            self.send(401,{'error':str(exc)})
        except (ValueError,KeyError,TypeError) as exc:
            self.send(400,{'error':str(exc)})
        except (socket.timeout, TimeoutError):
            self.send(408,{'error':'Tempo de leitura esgotado'})


def re_session(value):
    return len(value)==32 and all(c in '0123456789abcdef' for c in value)


if __name__ == '__main__':
    port = int(os.environ.get('PORT','8000'))
    if os.environ.get('VERTICE_PRELOAD_MODEL') == '1':
        # Load weights and validate a synthetic context before accepting HTTP.
        # This is not a user run and must not create an audit snapshot.
        warmup = explain(get_context(snapshot_id='WARMUP',scenario='A'))
        print('Model warmup: '+warmup['execution_mode'],flush=True)
    print(f'Vértice listening on 0.0.0.0:{port}',flush=True)
    jurisprudence.start()
    ThreadingHTTPServer(('0.0.0.0',port),Handler).serve_forever()
