"""Private capability workspaces. Public court queries never contain private data."""
import base64
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone, timedelta
from http.cookies import SimpleCookie, CookieError
from pathlib import Path
from documents import extract_document, MAX_FILE
import jurisprudence

STATE_DIR=Path(os.environ.get('VERTICE_STATE_DIR',str(Path.home()/'.local/state/vertice')))
DB=STATE_DIR/'workspaces.sqlite3'
LOCK=threading.RLock()
MAX_STATE_BYTES=200*1024*1024

def now():return datetime.now(timezone.utc).isoformat()

def connect():
    STATE_DIR.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(DB,timeout=30)
    db.execute('CREATE TABLE IF NOT EXISTS workspaces(id TEXT PRIMARY KEY,key_hash TEXT UNIQUE NOT NULL,payload TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS registrations(source TEXT NOT NULL,created REAL NOT NULL)')
    db.execute('CREATE INDEX IF NOT EXISTS registration_source ON registrations(source,created)')
    os.chmod(DB,0o600)
    return db

def cookie_name(handler):
    local=handler.client_address[0] in ('127.0.0.1','::1') and handler.headers.get('Host','').split(':')[0] in ('localhost','127.0.0.1')
    return 'vertice_workspace_dev' if local else '__Host-vertice_workspace'

def cookie(handler,token='',logout=False):
    name=cookie_name(handler)
    return {'Set-Cookie':f'{name}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={0 if logout else 604800}'+('' if name.endswith('_dev') else '; Secure')}

def auth(handler):
    try:
        cookies=SimpleCookie(handler.headers.get('Cookie',''))
        token=cookies[cookie_name(handler)].value
    except (KeyError,CookieError):raise PermissionError('Entre no seu workspace para continuar.')
    if not re.fullmatch('[a-f0-9]{48}',token):raise PermissionError('Chave de acesso inválida.')
    digest=hashlib.sha256(token.encode()).hexdigest()
    with connect() as db:row=db.execute('SELECT id,payload FROM workspaces WHERE key_hash=?',(digest,)).fetchone()
    if not row:raise PermissionError('Acesso expirado ou chave inválida. Entre novamente.')
    return row[0],json.loads(row[1])

def public(state):
    return {**state,'documents':[{k:v for k,v in d.items() if k!='content_b64'} for d in state['documents']]}

def state_response(state):
    feed=jurisprudence.snapshot()
    return {**public(state),'monitor':feed,'matches':jurisprudence.matches(state,feed) if state['settings']['monitor_enabled'] else []}

def prune_empty(db):
    # Only unused drafts expire. Uploaded files, reviews and custom settings stay.
    cutoff=(datetime.now(timezone.utc)-timedelta(hours=24)).isoformat()
    db.execute("DELETE FROM workspaces WHERE json_extract(payload,'$.created_at') < ? AND json_extract(payload,'$.activated_at') IS NULL AND json_array_length(payload,'$.documents')=0 AND json_extract(payload,'$.reviews')='{}' AND json_extract(payload,'$.settings.monitor_enabled')=1 AND json_extract(payload,'$.settings.ai_enabled')=1 AND json_array_length(payload,'$.settings.watch_terms')=0",(cutoff,))

def activate(state):
    if state['documents'] and not state.get('activated_at'):state['activated_at']=now()

def within_budget(db,payload,previous=None):
    size=len(payload.encode())
    old_size=len(previous.encode()) if previous else 0
    if previous is not None and size<=old_size:return True
    used=db.execute('SELECT COALESCE(SUM(LENGTH(CAST(payload AS BLOB))),0) FROM workspaces').fetchone()[0]
    return used+size-old_size<=MAX_STATE_BYTES

def extract(name,raw):
    if not 0<len(raw)<=MAX_FILE:raise ValueError('Arquivo vazio ou maior que 5 MB.')
    if Path(name).suffix.lower()=='.txt':
        text=raw.decode('utf-8-sig')
        if '\x00' in text or len(text)>100000:raise ValueError('Envie texto UTF-8 com até 100 mil caracteres.')
        segments=[{'text':line.strip(),'locator':f'Linha {i+1}'} for i,line in enumerate(text.splitlines()) if line.strip()]
        if len(segments)>1000:raise ValueError('TXT excede 1000 linhas com texto; divida o arquivo antes do envio.')
        return segments
    return extract_document(name,raw)

def add_document(state,name,kind,raw,example=False):
    if kind not in ('base','minuta'):raise ValueError('Tipo de documento inválido.')
    if len(state['documents'])>=20:raise ValueError('Limite de 20 arquivos por workspace.')
    digest=hashlib.sha256(raw).hexdigest()
    if any(d['sha256']==digest and d['kind']==kind for d in state['documents']):raise ValueError('Este arquivo já está neste workspace.')
    try:segments=extract(name,raw)
    except ValueError:raise
    except Exception as exc:raise ValueError('Não foi possível extrair este arquivo. Use PDF, DOCX ou TXT válidos, com texto selecionável e até 5 MB.') from exc
    if not segments:raise ValueError('Nenhum texto encontrado. PDFs digitalizados precisam de OCR antes do upload.')
    state['documents'].append({'id':uuid.uuid4().hex,'name':name,'kind':kind,'uploaded_at':now(),'size':len(raw),'sha256':digest,'example':example,'segments':segments,'content_b64':base64.b64encode(raw).decode()})

def get(handler,path,query):
    _,state=auth(handler)
    if path=='/api/workspace/state':return handler.send(200,state_response(state))
    if path=='/api/workspace/document':
        document=next((d for d in state['documents'] if d['id']==query.get('id')),None)
        if not document:return handler.send(404,{'error':'Arquivo não encontrado neste workspace.'})
        return handler.send(200,{k:v for k,v in document.items() if k!='content_b64'})
    if path=='/api/workspace/decision':
        item=jurisprudence.decision(query.get('id'))
        return handler.send(200,item) if item else handler.send(404,{'error':'Ementa indisponível no recorte atual. Consulte a fonte oficial.'})
    return handler.send(404,{'error':'Rota não encontrada.'})

def post(handler,path,data):
    if path=='/api/workspace/create':
        company=data.get('company','')
        if not isinstance(company,str) or not 2<=len(company.strip())<=120:raise ValueError('Informe o nome da empresa (2 a 120 caracteres).')
        token=secrets.token_hex(24)
        state={'company':company.strip(),'created_at':now(),'documents':[],'settings':{'monitor_enabled':True,'ai_enabled':True,'watch_terms':[]},'reviews':{}}
        with LOCK,connect() as db:
            # CloudFront appends the actual viewer IP; the origin accepts only
            # CloudFront traffic. Store its digest, not the raw address.
            peer=(handler.headers.get('X-Forwarded-For','').split(',')[-1].strip() or handler.client_address[0])[:100]
            source=hashlib.sha256(peer.encode()).hexdigest()
            timestamp=time.time()
            db.execute('DELETE FROM registrations WHERE created<?',(timestamp-3600,))
            if db.execute('SELECT COUNT(*) FROM registrations WHERE source=?',(source,)).fetchone()[0]>=6:return handler.send(429,{'error':'Limite de seis criações por hora nesta origem. Aguarde antes de criar outro workspace.'})
            prune_empty(db)
            payload=json.dumps(state,ensure_ascii=False)
            if not within_budget(db,payload):return handler.send(507,{'error':'Armazenamento desta versão atingido. Tente novamente após a liberação de espaço.'})
            db.execute('INSERT INTO registrations VALUES (?,?)',(source,timestamp))
            db.execute('INSERT INTO workspaces VALUES (?,?,?)',(uuid.uuid4().hex,hashlib.sha256(token.encode()).hexdigest(),payload))
        return handler.send(201,{'company':state['company'],'access_key':token},headers=cookie(handler,token))
    if path=='/api/workspace/login':
        token=data.get('access_key','')
        if not isinstance(token,str) or not re.fullmatch('[a-f0-9]{48}',token):raise PermissionError('Chave de acesso inválida.')
        with connect() as db:row=db.execute('SELECT payload FROM workspaces WHERE key_hash=?',(hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
        if not row:raise PermissionError('Chave não encontrada. Verifique e tente novamente.')
        return handler.send(200,{'company':json.loads(row[0])['company']},headers=cookie(handler,token))
    if path=='/api/workspace/logout':return handler.send(200,{'ok':True},headers=cookie(handler,logout=True))
    identity,_=auth(handler)
    if path=='/api/workspace/refresh':
        return handler.send(200,jurisprudence.refresh())
    if path=='/api/workspace/ai':
        _,state=auth(handler)
        if not state['settings']['ai_enabled']:raise ValueError('Ative a seleção de trechos com IA nas configurações.')
        item=next((m for m in jurisprudence.matches(state,jurisprudence.snapshot()) if m['id']==data.get('match_id')),None)
        if not item:raise ValueError('Correspondência não encontrada no contexto atual.')
        from model import select_legal_quotes
        return handler.send(200,select_legal_quotes(item['document_quote'],item['decision_quote']))
    if path not in ('/api/workspace/upload','/api/workspace/delete','/api/workspace/settings','/api/workspace/seed','/api/workspace/review'):return handler.send(404,{'error':'Rota não encontrada.'})
    # Extract outside the storage lock; actual writes re-read the latest state.
    prepared=None
    if path.endswith('/upload'):
        name=data.get('name','')
        if not isinstance(name,str) or not name or len(name)>180:raise ValueError('Nome de arquivo inválido.')
        name=Path(name.replace('\\','/')).name
        encoded=data.get('content_b64','')
        if not isinstance(encoded,str) or len(encoded)>MAX_FILE*4//3+8:raise ValueError('Arquivo maior que 5 MB.')
        raw=base64.b64decode(encoded,validate=True)
        prepared={'documents':[]}
        add_document(prepared,name,data.get('kind'),raw)
    with LOCK,connect() as db:
        # Also require the capability still to be valid at commit time.
        current_id,_=auth(handler)
        if current_id!=identity:raise PermissionError('Entre novamente.')
        previous=db.execute('SELECT payload FROM workspaces WHERE id=?',(identity,)).fetchone()[0]
        state=json.loads(previous)
        activate(state)  # Preserve legacy workspaces before their last file is removed.
        if path.endswith('/upload'):
            if len(state['documents'])>=20:raise ValueError('Limite de 20 arquivos por workspace.')
            doc=prepared['documents'][0]
            if any(d['sha256']==doc['sha256'] and d['kind']==doc['kind'] for d in state['documents']):raise ValueError('Este arquivo já está neste workspace.')
            state['documents'].append(doc)
        elif path.endswith('/delete'):
            state['documents']=[d for d in state['documents'] if d['id']!=data.get('id')]
        elif path.endswith('/settings'):
            for key in ('monitor_enabled','ai_enabled'):
                if key in data:
                    if type(data[key]) is not bool:raise ValueError('Configuração inválida.')
                    state['settings'][key]=data[key]
            terms=data.get('watch_terms',state['settings']['watch_terms'])
            if not isinstance(terms,list) or len(terms)>12 or any(not isinstance(t,str) or not 2<=len(t.strip())<=40 for t in terms):raise ValueError('Use até 12 temas com 2 a 40 caracteres.')
            state['settings']['watch_terms']=list(dict.fromkeys(t.strip() for t in terms))
        elif path.endswith('/review'):
            if data.get('status') not in ('pendente','revisado','descartado') or not isinstance(data.get('match_id'),str) or len(data['match_id'])>100:raise ValueError('Revisão inválida.')
            valid={m['id'] for m in jurisprudence.matches(state,jurisprudence.snapshot())}
            if data['match_id'] not in valid:raise ValueError('Correspondência não encontrada no contexto atual.')
            state['reviews'][data['match_id']]={'status':data['status'],'at':now()}
        elif path.endswith('/seed'):
            if any(d.get('example') for d in state['documents']):raise ValueError('O exemplo fictício já está carregado.')
            for name,kind,text in [
                ('politica-ficticia.txt','base','POLÍTICA FICTÍCIA — NIMBO\nContratos de prestação de serviços devem distinguir multa por atraso de multa por inadimplemento total.\nRescisão, limite de responsabilidade e confidencialidade exigem revisão jurídica.'),
                ('minuta-ficticia-nimbo.txt','minuta','MINUTA FICTÍCIA — NIMBO / v3\nContrato de prestação de serviços entre a empresa fictícia Nimbo e sua contraparte fictícia.\nCláusula 8: multa por atraso no pagamento de 2%.\nCláusula 9: rescisão por inadimplemento total com multa compensatória de 10%.\nCláusula 10: responsabilidade contratual limitada ao valor do contrato.\nEste material é exclusivamente demonstrativo.')]:add_document(state,name,kind,text.encode(),example=True)
        activate(state)
        payload=json.dumps(state,ensure_ascii=False)
        if not within_budget(db,payload,previous):return handler.send(507,{'error':'Armazenamento desta versão atingido. Exclua arquivos antes de adicionar novos dados.'})
        db.execute('UPDATE workspaces SET payload=? WHERE id=?',(payload,identity))
    return handler.send(200,state_response(state))
