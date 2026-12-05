"""Bounded STJ open-data reader. No private document is sent to the court.

The monthly corpus and the six-hour catalog poll are intentionally distinct.
Only the latest resource of each of three private-law chambers is downloaded.
"""
import copy
import hashlib
import html
import json
import os
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

ROOT_URL='https://dadosabertos.web.stj.jus.br'
CATALOG=ROOT_URL+'/group/jurisprudencia'
PACKAGES=('espelhos-de-acordaos-segunda-secao','espelhos-de-acordaos-terceira-turma','espelhos-de-acordaos-quarta-turma')
INTERVAL=6*3600
MAX_RECORDS=600
STATE_DIR=Path(os.environ.get('VERTICE_STATE_DIR',str(Path.home()/'.local/state/vertice')))
CACHE_FILE=STATE_DIR/'stj-cache.json'
_lock=threading.RLock()
_running=False
_started=False
_cache={'status':'pending','last_attempt':None,'last_success':None,'next_check':None,'sources':[],'entries':[],'error':None}
TOPICS={
    'Multa':r'\b(?:multas?|clausula penal)\b',
    'Rescisão':r'\b(?:rescisao|rescind\w*|distrato|resolucao contratual)\b',
    'Responsabilidade':r'\b(?:responsabilidade contratual|limite de responsabilidade|indenizacao)\b',
    'Prestação de serviços':r'\bprestacao de servicos\b',
    'Renovação':r'\b(?:renovacao|prorrogacao contratual)\b',
    'Proteção de dados':r'\b(?:lgpd|dados pessoais|protecao de dados)\b',
    'Confidencialidade':r'\b(?:confidencialidade|sigilo contratual)\b',
    'Arbitragem':r'\b(?:arbitragem|clausula compromissoria)\b',
}

def now():return datetime.now(timezone.utc).isoformat()
def norm(text):return ''.join(c for c in unicodedata.normalize('NFKD',str(text)) if not unicodedata.combining(c)).lower()

def official(url):
    parts=urllib.parse.urlsplit(url)
    return parts.scheme=='https' and not parts.username and parts.port in (None,443) and (parts.hostname=='stj.jus.br' or (parts.hostname or '').endswith('.stj.jus.br'))

class CourtRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not official(newurl):raise ValueError('Redirecionamento fora do domínio oficial do STJ.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch_json(url,maximum=64*1024*1024):
    if not official(url):raise ValueError('URL fora do domínio oficial do STJ.')
    request=urllib.request.Request(url,headers={'User-Agent':'Vertice/1.0 (public legal-data catalog reader)','Accept':'application/json'})
    with urllib.request.build_opener(CourtRedirect()).open(request,timeout=35) as response:
        content=response.read(maximum+1)
    if len(content)>maximum:raise ValueError('Recurso oficial excedeu o limite de leitura.')
    return json.loads(content)

def publication(value):
    match=re.search(r'(\d{2})/(\d{2})/(\d{4})',str(value or ''))
    if match:return '-'.join((match[3],match[2],match[1]))
    return None

def record(row,source):
    text=row.get('ementa')
    if not isinstance(text,str) or not text.strip():return None
    text=html.unescape(re.sub('<[^>]*>',' ',text)).strip()
    if not re.search(r'\b(?:contrat\w*|clausul\w*|prestacao de servicos)\b',norm(text)):return None
    date=publication(row.get('dataPublicacao'))
    registration=str(row.get('numeroRegistro') or '')
    full_url=None
    if re.fullmatch(r'\d{8,20}',registration) and date:
        full_url='https://scon.stj.jus.br/SCON/GetInteiroTeorDoAcordao?'+urllib.parse.urlencode({'num_registro':registration,'dt_publicacao':'/'.join(reversed(date.split('-')))})
    identifier=str(row.get('id') or hashlib.sha256(text.encode()).hexdigest()[:16])
    return {'id':identifier,'title':str(row.get('siglaClasse') or 'Acórdão')+' '+str(row.get('numeroProcesso') or ''),'court':str(row.get('nomeOrgaoJulgador') or source['title']),'publication':date,'text':text[:24000],'text_truncated':len(text)>24000,'full_text_url':full_url,'source_url':source['resource_url'],'catalog_url':source['url'],'available_at':source['available_at'],'license':source['license'],'source_key':source['key'],'full_text_status':'não consultado; somente ementa disponível no Vértice'}

def snapshot():
    with _lock:
        result={k:copy.deepcopy(v) for k,v in _cache.items() if k!='entries'}
        entries=_cache['entries']
        result['entry_count']=len(entries)
        result['newest_publication']=max((e['publication'] for e in entries if e['publication']),default=None)
        result['entries']=[{k:v for k,v in e.items() if k!='text'}|{'excerpt':e['text'][:850]} for e in entries[:12]]
    return {**result,'catalog_url':CATALOG,'poll_hours':6,'source_frequency':'Mensal, declarada pelo STJ','scope':f'2ª Seção, 3ª e 4ª Turmas. Até {MAX_RECORDS} ementas com termos contratuais do lote mais recente de cada órgão; não cobre todas as decisões.','coverage_warning':'A disponibilidade do lote pode ocorrer semanas após a publicação. Ausência de correspondência não prova ausência de decisão relevante.'}

def decision(identifier):
    with _lock:return copy.deepcopy(next((e for e in _cache['entries'] if e['id']==identifier),None))

def _collect():
    global _cache,_running
    attempted=now()
    with _lock:previous=copy.deepcopy(_cache)
    sources=[];entries=[];errors=[]
    for package in PACKAGES:
        old_source=next((s for s in previous['sources'] if s['key']==package),None)
        old_entries=[e for e in previous['entries'] if e.get('source_key')==package]
        try:
            payload=fetch_json(ROOT_URL+'/api/3/action/package_show?'+urllib.parse.urlencode({'id':package}),2*1024*1024)
            if not payload.get('success'):raise ValueError('Catálogo retornou falha.')
            data=payload['result']
            resources=[r for r in data['resources'] if str(r.get('format','')).lower()=='json' and re.fullmatch(r'\d{8}\.json',r.get('name',''))]
            resource=max(resources,key=lambda r:(r.get('name',''),r.get('created','')))
            stamp=resource.get('last_modified') or resource.get('created')
            source={'key':package,'title':data['title'],'url':ROOT_URL+'/dataset/'+package,'resource_url':resource['url'],'resource_id':resource['id'],'resource_stamp':stamp,'cutoff':resource['name'][:8],'available_at':str(resource.get('created',''))[:10],'checked_at':now(),'license':data.get('license_title') or 'Consulte a licença no catálogo oficial.','error':None}
            if old_source and old_source.get('resource_id')==resource['id'] and old_source.get('resource_stamp')==stamp:
                current=old_entries
            else:
                rows=fetch_json(resource['url'])
                if not isinstance(rows,list):raise ValueError('Formato inesperado no lote oficial.')
                current=[item for row in rows if isinstance(row,dict) and (item:=record(row,source))]
                current.sort(key=lambda e:(e['publication'] or '',e['id']),reverse=True)
                current=current[:MAX_RECORDS]
            source['retained_records']=len(current)
            sources.append(source);entries.extend(current)
        except Exception as exc:
            error=f'{package}: consulta indisponível ({type(exc).__name__}).'
            errors.append(error)
            if old_source:
                sources.append({**old_source,'error':error,'checked_at':now()});entries.extend(old_entries)
            else:sources.append({'key':package,'title':package.replace('-',' '),'url':ROOT_URL+'/dataset/'+package,'error':error,'checked_at':now(),'available_at':None,'license':None})
    entries=list({e['id']:e for e in entries}.values())
    entries.sort(key=lambda e:(e['publication'] or '',e['id']),reverse=True)
    result={'status':'partial' if errors and entries else 'unavailable' if errors else 'ready','last_attempt':attempted,'last_success':previous.get('last_success') if errors else now(),'next_check':datetime.fromtimestamp(time.time()+INTERVAL,timezone.utc).isoformat(),'sources':sources,'entries':entries,'error':' '.join(errors) or None}
    with _lock:_cache=result
    try:
        STATE_DIR.mkdir(parents=True,exist_ok=True)
        temporary=CACHE_FILE.with_suffix('.tmp')
        temporary.write_text(json.dumps(result,ensure_ascii=False))
        os.chmod(temporary,0o600);os.replace(temporary,CACHE_FILE)
    finally:
        with _lock:_running=False

def refresh():
    global _running
    with _lock:
        attempted=_cache.get('last_attempt')
        cooldown=attempted and time.time()-datetime.fromisoformat(attempted).timestamp()<300
        if not _running and not cooldown:
            _running=True
            _cache.update(status='fetching',last_attempt=now(),error=None)
            threading.Thread(target=_collect,daemon=True,name='stj-refresh').start()
    return snapshot()

def start():
    global _cache,_started
    with _lock:
        if _started:return
        _started=True
        try:
            data=json.loads(CACHE_FILE.read_text())
            if isinstance(data,dict) and isinstance(data.get('entries'),list) and isinstance(data.get('sources'),list):_cache=data
        except (OSError,ValueError):pass
    def loop():
        while True:
            with _lock:due=_cache.get('next_check')
            if not due or datetime.fromisoformat(due).timestamp()<=time.time():refresh()
            time.sleep(60)
    threading.Thread(target=loop,daemon=True,name='stj-scheduler').start()

def quote(text,pattern):
    match=re.search(pattern,norm(text))
    if not match:return ''
    fragment=text[max(0,match.start()-130):min(len(text),match.end()+240)].strip()
    if re.search(pattern,norm(fragment)):return fragment
    # Rare PDF ligatures can expand under NFKD; map back to literal offsets.
    offset=0;begin=0;end=len(text)
    for index,char in enumerate(text):
        following=offset+len(norm(char))
        if offset<=match.start()<following:begin=index
        if offset<match.end()<=following:end=index+1;break
        offset=following
    return text[max(0,begin-130):min(len(text),end+240)].strip()

def matches(state,feed=None):
    documents=[d for d in state['documents'] if d['kind']=='minuta']
    if not documents:return []
    patterns=TOPICS.copy()
    labels={norm(label):label for label in patterns}
    for term in state['settings'].get('watch_terms',[]):
        normalized=norm(term)
        label=labels.setdefault(normalized,term)
        exact=r'\b'+re.escape(normalized)+r'\b'
        patterns[label]='(?:'+patterns[label]+'|'+exact+')' if label in patterns else exact
    with _lock:entries=_cache['entries'][:]
    corpus=[]
    for entry in entries:
        normalized=norm(entry['text'])
        topics={topic for topic,pattern in patterns.items() if re.search(pattern,normalized)}
        if topics:corpus.append((entry,topics))
    bases=[d for d in state['documents'] if d['kind']=='base']
    base_context=[]
    for base in bases:
        segments=[]
        for segment in base['segments']:
            normalized=norm(segment['text'])
            topics={topic for topic,pattern in patterns.items() if re.search(pattern,normalized)}
            if topics:segments.append((segment,topics))
        base_context.append((base,segments))
    basis='|'.join(sorted(d['sha256'] for d in bases))
    candidates=[]
    for document in documents:
        text='\n'.join(s['text'] for s in document['segments'])
        normalized=norm(text)
        active={topic:pattern for topic,pattern in patterns.items() if re.search(pattern,normalized)}
        if not active:continue
        for entry,topics in corpus:
            common=[topic for topic in active if topic in topics]
            if not common:continue
            candidates.append((document,text,entry,common))
    candidates.sort(key=lambda item:(len(item[3]),item[2]['publication'] or ''),reverse=True)
    queues={status:{d['id']:deque() for d in documents} for status in ('pendente','revisado','descartado')}
    for document,text,entry,common in candidates:
        fingerprint='\0'.join((document['sha256'],basis,entry['id'],entry['title'],entry['court'],str(entry['publication']),entry['text'],','.join(sorted(common))))
        key=hashlib.sha256(fingerprint.encode()).hexdigest()[:32]
        status=state.get('reviews',{}).get(key,{}).get('status','pendente')
        queues[status][document['id']].append((document,text,entry,common,key))
    selected=[]
    for status,per_document in queues.items():
        if status!='pendente':
            for identifier,queue in per_document.items():
                per_document[identifier]=deque(sorted(queue,key=lambda item:state['reviews'].get(item[4],{}).get('at',''),reverse=True))
        count=0
        while count<30 and any(per_document.values()):
            for queue in per_document.values():
                if queue and count<30:selected.append(queue.popleft());count+=1
    results=[]
    for document,text,entry,common,key in selected:
        pattern=patterns[common[0]]
        base_quotes=[]
        for base,segments in base_context:
            found=next(((segment,topics) for segment,topics in segments if any(t in topics for t in common)),None)
            if found:
                segment,topics=found
                topic=next(t for t in common if t in topics)
                base_quotes.append({'id':base['id'],'name':base['name'],'locator':segment['locator'],'text':quote(segment['text'],patterns[topic])})
            if len(base_quotes)>=3:break
        cautions=[]
        if re.search(r'\b(?:sumula\s*(?:n\.?\s*)?7|admissibilidade|reexame)\b',norm(entry['text'])):cautions.append('A ementa menciona admissibilidade ou reexame. Confira se há tese de mérito pertinente.')
        results.append({'id':key,'document_id':document['id'],'document_name':document['name'],'decision_id':entry['id'],'title':entry['title'],'court':entry['court'],'publication':entry['publication'],'available_at':entry['available_at'],'source_url':entry['catalog_url'],'full_text_url':entry['full_text_url'],'topics':common,'document_quote':quote(text,pattern),'decision_quote':quote(entry['text'],pattern),'base_quotes':base_quotes,'cautions':cautions,'reason':'Relação temática entre trechos disponíveis, não confirmação de aplicabilidade.','review':state.get('reviews',{}).get(key,{'status':'pendente'}),'example_document':document.get('example',False)})
    return results
