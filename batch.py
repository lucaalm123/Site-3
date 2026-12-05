"""Synthetic, session-isolated Contract Studio / Context Engine / Decision Memory MVP.

Batch extraction is deterministic and labelled as such, not presented as an LLM.
Every answer must be supported by a literal segment of an immutable document.
"""
import base64
import copy
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import unicodedata
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from documents import extract_document, MAX_FILE, DocumentLimitError

STATE_DIR = Path(os.environ.get('VERTICE_STATE_DIR',str(Path.home()/'.local/state/vertice')))
STATE_DIR.mkdir(parents=True,exist_ok=True)
DB = STATE_DIR/'batch.sqlite3'
AS_OF = '2026-12-05'
QUESTIONS = [
    {'key':'counterparty','label':'Contraparte','type':'texto','anchor':'Contraparte','version':1},
    {'key':'amount','label':'Valor','type':'valor monetário','anchor':'Valor','version':1},
    {'key':'retention','label':'Retenção de dados','type':'prazo','anchor':'Retencao de dados','version':1},
    {'key':'renewal','label':'Renovação automática','type':'sim/não','anchor':'Renovacao automatica','version':1},
    {'key':'termination','label':'Multa rescisória','type':'valor monetário','anchor':'Multa rescisoria','version':1},
    {'key':'liability','label':'Limite de responsabilidade','type':'valor monetário','anchor':'Limite de responsabilidade','version':1},
    {'key':'approval','label':'Aprovação exigida','type':'texto','anchor':'Aprovacao exigida','version':1},
]
TYPES = ('texto','valor monetário','prazo','data','sim/não')
EXPECTED = {'counterparty':'Identificada','amount':100000,'retention':30,'renewal':False,'termination':10000,'liability':100000,'approval':'Diretoria juridica'}
COMPARATORS = {'counterparty':'present','amount':'<=','retention':'<=','renewal':'=','termination':'<=','liability':'>=','approval':'='}


def uid(prefix):
    return prefix+'-'+uuid.uuid4().hex[:12]


def now():
    return datetime.now(timezone.utc).isoformat()


def norm(value):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(value)) if not unicodedata.combining(c)).lower().strip()


def fresh():
    return {'synthetic':True,'execution_mode':'deterministic_extraction','as_of':AS_OF,'source_revision':1,'source_revoked':False,'documents':[],
            'templates':[{'id':'BASE','name':'Revisão institucional','version':1,'questions':copy.deepcopy(QUESTIONS)}],
            'active_template':'BASE','active_template_version':1,'decisions':[],'events':[], 'exceptions':[
                {'id':'EXC-SOL-031','scope':{'contract_id':'SOL-031','question_key':'retention','unit':'juridico','jurisdiction':'BR','contract_type':'servicos'},
                 'value':90,'valid_from':'2026-01-01','valid_until':'2027-01-01','approved':True,'reviewer':'Marina Costa · fixture',
                 'justification':'Exceção fictícia para obrigação de migração do SOL-031.','evidence':'Retenção de 90 dias aprovada apenas para SOL-031.','fixture':True} ]}


@contextmanager
def transaction(session_id, write=True):
    if not re.fullmatch(r'[a-f0-9]{32}',session_id or ''):
        raise ValueError('Sessão do lote inválida')
    with sqlite3.connect(DB,timeout=30) as db:
        db.execute('CREATE TABLE IF NOT EXISTS batches (session_id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        row = db.execute('SELECT payload FROM batches WHERE session_id=?',(session_id,)).fetchone()
        state = json.loads(row[0]) if row else fresh()
        yield state
        if write:
            db.execute('INSERT OR REPLACE INTO batches VALUES (?,?)',(session_id,json.dumps(state,ensure_ascii=False)))


def public_state(state):
    result = copy.deepcopy(state)
    for document in result['documents']:
        document.pop('raw_b64',None)
    result['atoms'] = atoms(state)
    return result


def get_state(session_id):
    with transaction(session_id,write=False) as state:
        return public_state(state)


def metadata(segments, name):
    text = '\n'.join(s['text'] for s in segments)
    def field(label, default=''):
        match = re.search(r'(?:^|\n)'+label+r'\s*:\s*([^\n]+)',norm(text),re.I)
        return match.group(1).strip() if match else default
    return {'contract_id':field('contrato', 'sem-id-'+hashlib.sha256(name.encode()).hexdigest()[:6]).upper(),
            'version':field('versao','não identificada'), 'unit':field('unidade'), 'jurisdiction':field('jurisdicao').upper(), 'contract_type':field('tipo')}


def upload(state, data):
    name = Path(str(data.get('name',''))).name[:180]
    encoded = data.get('content_b64','')
    if not isinstance(encoded,str) or len(encoded)>MAX_FILE*4//3+8:
        raise ValueError('Arquivo maior que 5 MB')
    raw = base64.b64decode(encoded,validate=True)
    digest = hashlib.sha256(raw).hexdigest()
    if any(d['sha256']==digest for d in state['documents']):
        return
    if len(state['documents'])>=10:
        raise ValueError('Até dez documentos por lote de demonstração')
    if Path(name).suffix.lower() not in ('.pdf','.docx'):
        raise ValueError('Formato não suportado')
    error = None
    try:
        segments = extract_document(name,raw)
    except DocumentLimitError:
        raise
    except Exception:
        segments,error = [],'Documento ilegível'
    if not segments:
        error = 'Documento ilegível'
    document = {'id':uid('DOC'),'name':name,'sha256':digest,'segments':segments,'raw_b64':encoded,'uploaded_at':now(),
                'status':'Documento ilegível' if error else 'Pronto para revisão','error':error,'cells':{},**metadata(segments,name)}
    state['documents'].append(document)
    state['events'].append({'at':now(),'label':name+' · '+document['status']})


def display(value, kind):
    if value is None:
        return ''
    if kind=='valor monetário':
        return 'R$ '+f'{value:,.2f}'.replace(',','_').replace('.',',').replace('_','.')
    if kind=='prazo':
        return f'{value} dias'
    if kind=='sim/não':
        return 'Sim' if value else 'Não'
    return str(value)


def substantive_text(value):
    value=value.strip(' \t\r\n;,.-')
    empty={'n/a','a preencher','a definir','a ser definido','a ser definida','preencher','inserir','pendente','nao informado','nao informada','nao preenchido','nao preenchida','nao identificado','nao identificada','nao especificado','nao especificada','sem informacao','sem identificacao'}
    if not re.search(r'[^\W_]',value) or norm(value) in empty or re.fullmatch(r'n\s*[/\.\-]\s*[ad]',norm(value)):
        return None
    # An otherwise unknown sublabel with no content is still not an answer.
    if re.fullmatch(r'[^:;]+:\s*[\W_]*',value):
        return None
    return value


def text_field_value(text,field_key,document_version=None):
    if field_key not in {'counterparty','approval'}:return substantive_text(text)
    # Parse subfields before interpreting their role; do not discard an unknown
    # requirement just because a recognized approver also appears in the clause.
    name_labels=r'raz[aã]o\s+social|denomina[cç][aã]o\s+social|contraparte|contratante|contratada|nome(?:\s+(?:empresarial|comercial|fantasia|da\s+(?:contraparte|empresa|parte)))?'
    metadata_labels=r'representantes?|signat[aá]rios?|testemunhas?|respons[aá]ve(?:l|is)|cargos?|endere[cç]os?|telefones?|e-?mails?|contatos?|ceps?'
    # Match a qualified metadata caption before any name alias inside it.
    # Do not consume a following CNPJ/CPF caption as part of a company name.
    metadata_owner=rf'\s+(?:(?:(?![-–—/]\s*(?:{name_labels})\s*:)[^:;]){{1,60}}\s+)?(?:d[ao]s?|pel[ao]s?)\s+(?:{name_labels})'
    metadata_tail=rf'(?:(?!\b(?:{name_labels}|CNPJ|CPF)\s*:)[^:;]){{0,80}}'
    personal_labels=r'representantes?|signat[aá]rios?|testemunhas?|respons[aá]ve(?:l|is)'
    # An explicit party owner resets scope; generic personal attributes do not.
    owned_name_labels=r'raz[aã]o\s+social|denomina[cç][aã]o\s+social|nome(?:\s+(?:empresarial|comercial|fantasia))?'
    metadata_child=rf'(?:{personal_labels})(?:\s+legal)?\s*[-–—:/]\s*(?:{owned_name_labels}|CNPJ|CPF)'
    metadata_inline=rf'(?:(?:nome|CNPJ|CPF)\s+(?:\w+\s+){{1,4}})?(?:{metadata_child}|(?:{metadata_labels})\b(?:{metadata_owner}|{metadata_tail}))'
    identifier_labels=r'(?:CNPJ|CPF)(?:\s+d[ao]s?\s+(?:contratada|contratante|contraparte|empresa|parte))?'
    identifier_inline=r'(?:CNPJ|CPF)\b(?:(?!\b(?:CNPJ|CPF)\b)[^:;]){0,80}'
    inline=metadata_inline+'|'+identifier_inline+'|'+name_labels if field_key=='counterparty' else 'CNPJ|CPF'
    # Prefer a complete known caption, including owned child fields, before
    # falling back to a generic caption at the start or after a semicolon.
    generic_caption=rf'(?:(?!\b(?:{name_labels}|CNPJ|CPF)\s*:)[^:;]){{1,80}}' if field_key=='counterparty' else r'[^:;]{1,80}'
    pattern=rf'(?:^|;)\s*(?P<explicit>{inline}|{generic_caption})\s*:|(?<!\w)(?P<inline>{inline})\s*:'
    fields=list(re.finditer(pattern,text,re.I))
    if not fields:return substantive_text(text)
    prefix=text[:fields[0].start()]
    known_version=re.fullmatch(r'v?\s*(\d+(?:\.\d+)*)',norm(str(document_version)))
    current_version=known_version.group(1) if known_version else None
    names=[];trade_names=[];identifiers=[];approvals=[];named_party=False;unstructured_party=None
    if substantive_text(prefix) is not None:approvals.append((0,prefix))
    for i,field in enumerate(fields):
        label=next(v for v in field.groups() if v is not None).strip()
        content=text[field.end():fields[i+1].start() if i+1<len(fields) else len(text)]
        key=norm(label)
        key_words=re.sub(r'[^\w\s]',' ',key)
        tagged_versions=re.findall(r'\b(?:versao\s+v?\s*|v\s*)(\d+(?:\.\d+)*)\b',key)
        # Only compare historical captions scoped to this document. A version
        # on another owned object, or an unknown document version, is no proof
        # that an approval requirement is obsolete.
        phase_pattern=r'\b(?:pre\s+|(?:anterior(?:mente)?|previamente|previa)\s+a(?:o|s|os)?\s+|antes\s+(?:d[ao]s?|de)\s+)(?!versao\b|v\s*\d)[a-z]\w*'
        scope_key=re.sub(phase_pattern,'',key_words)
        owners=[word for word in re.findall(r'\b(?:d[ao]s?|de)\s+([a-z]+)',scope_key) if word!='versao']
        main_objects={'contrato','minuta','documento','instrumento'}
        independent_objects={'aditivo','anexo','pedido','proposta','politica','parecer','ata','procuracao'}
        # Generic document nouns can wrap a different versioned object:
        # "minuta do aditivo v2" is not evidence that contract v3 is obsolete.
        document_scope=not owners or (owners[0] in main_objects and not any(owner in independent_objects for owner in owners))
        explicit_document=bool(document_scope and re.search(r'\b(?:contrato|minuta|documento|instrumento)\b',scope_key))
        version_outside=bool(document_scope and current_version and tagged_versions and current_version not in tagged_versions)
        phase_required=re.search(phase_pattern,key_words)
        identifier_label=re.sub(r'\(\s*(?:matriz|filial)\s*\)|\[\s*(?:matriz|filial)\s*\]','',label,flags=re.I).strip()
        if re.fullmatch(identifier_labels,identifier_label,re.I):identifiers.append((identifier_label.split()[0].upper(),content))
        elif re.match(r'^(?:cnpj|cpf)\b',key):continue
        elif re.match(r'^(?:enderecos?|telefones?|e-?mails?|contatos?|ceps?)\b',key):continue
        elif field_key=='counterparty':
            if re.fullmatch(name_labels,label,re.I):
                named_party=True
                (trade_names if re.fullmatch(r'nome\s+(?:fantasia|comercial)',key) else names).append(content)
            elif i==0 and not re.search(r'\b(?:representantes?|signatarios?|testemunhas?|responsave(?:l|is)|cargos?)\b',key):
                unstructured_party=label+': '+content.strip()
        elif version_outside and explicit_document:continue
        elif re.match(r'^(?:prazo|observacao|nota|data|vigencia|referencia|codigo)\b',key):continue
        elif re.search(r'\b(?:historic[oa]s?|antig[oa]s?|revogad[oa]s?|substituid[oa]s?)\b',key):continue
        elif re.search(r'\banterior(?:es|mente)?\b',key_words) and (version_outside or not phase_required):continue
        elif re.match(r'^cargo\b',key):approvals.append((3,content))
        elif re.match(r'^responsave(?:l|is)\b',key):approvals.append((2,content))
        elif re.search(r'\b(?:aprovador(?:es)?|autoridade(?:s)?|aprovac(?:ao|oes))\b',key):approvals.append((0,content))
        else:approvals.append((0,label+': '+content.strip()))
    if field_key=='approval':
        if not approvals:return None
        # Empty fallback metadata may not hide a filled role. An explicitly
        # missing required approver, unlike a responsible person, remains a gap.
        if not any(p==0 for p,_ in approvals):approvals=[(p,v) for p,v in approvals if substantive_text(v) is not None]
        if not approvals:return None
        rank=min(p for p,_ in approvals);values={}
        for priority,content in approvals:
            if priority!=rank:continue
            value=substantive_text(content)
            if value is None:return None
            values.setdefault(norm(value),value)
        return '; '.join(values.values())
    header=rf'(?:{metadata_labels})(?:{metadata_owner}|(?:\s+(?:legal|comercial|principal|autorizad[oa]|t[eé]cnic[oa]))?\s*[-–—/]?)'
    if not re.fullmatch(header,prefix.strip(' ;:-–—/\t\r\n'),re.I):names.append(prefix)
    if not named_party and unstructured_party is not None:names.append(unstructured_party)
    names.extend(trade_names)
    for name in names:
        value=substantive_text(name)
        if value is not None:return value
    for label,identifier in identifiers:
        value=substantive_text(identifier)
        if value is not None:
            compact=re.sub(r'[\s./-]','',value).upper()
            # Recognize the literal shape, not cadastral existence/check digits.
            shape=r'[A-Z0-9]{12}\d{2}' if label=='CNPJ' else r'\d{11}'
            if re.fullmatch(shape,compact):return label+': '+value
    return None


def parse_value(text, kind, field_key=None, document_version=None):
    if kind=='valor monetário':
        found = re.search(r'R\$\s*([\d.]+(?:,\d{2})?)',text,re.I)
        return float(found.group(1).replace('.','').replace(',','.')) if found else None
    if kind=='prazo':
        found = re.search(r'\b(\d+)\s*dias\b',norm(text))
        return int(found.group(1)) if found else None
    if kind=='data':
        found = re.search(r'\b(\d{2}/\d{2}/\d{4})\b',text)
        if found:
            try: return datetime.strptime(found.group(1),'%d/%m/%Y').date().isoformat()
            except ValueError: return None
        return None
    if kind=='sim/não':
        found = re.search(r'\b(sim|nao)\b',norm(text))
        return found.group(1)=='sim' if found else None
    return text_field_value(text,field_key,document_version)


def atoms(state):
    result=[]
    for question in QUESTIONS:
        key = question['key']
        revision = state['source_revision'] if key=='retention' else 1
        value = 20 if key=='retention' and revision>1 else EXPECTED[key]
        label = display(value,question['type'])
        if key=='counterparty': label='A contraparte deve estar identificada.'
        text = f"{question['label']}: {COMPARATORS[key]} {label}. Aplicável a serviços, unidade jurídico, jurisdição BR."
        result.append({'id':'ATOM-'+key.upper(),'document_id':'POL-REV-'+key.upper(),'version':f'v{revision}','question_key':key,'value':value,
                       'text':text,'locator':'Cláusula '+str(QUESTIONS.index(question)+1),'valid_from':'2026-01-01',
                       'valid_until':'2026-12-04' if key=='retention' and state['source_revoked'] else None,
                       'authority':'Diretoria jurídica · padrão fictício','authorized':True,'permitted':True,
                       'contract_type':'servicos','unit':'juridico','jurisdiction':'BR','exclude_ids':['DEL-022'] if key=='retention' else []})
    for suffix,value in [('A',30),('B',60)]:
        result.append({'id':'ATOM-DEL-'+suffix,'document_id':'POL-DEL-'+suffix,'version':'v1','question_key':'retention','value':value,
                       'text':f'Retenção de dados: {value} dias para DEL-022. Padrão institucional fictício.', 'locator':'Cláusula 3',
                       'valid_from':'2026-01-01','valid_until':None,'authority':'Diretoria jurídica · padrão fictício','authorized':True,'permitted':True,
                       'contract_id':'DEL-022','contract_type':'servicos','unit':'juridico','jurisdiction':'BR','exclude_ids':[]})
    return result


def in_scope(atom, document, key):
    return (atom['question_key']==key and document['contract_id'] not in atom.get('exclude_ids',[])
            and all(atom.get(k,document[k])==document[k] for k in ('contract_id','contract_type','unit','jurisdiction')))


def applicable(atom, document, key):
    return (in_scope(atom,document,key) and atom['permitted'] and atom['authorized'] and atom['valid_from']<=AS_OF
            and (not atom['valid_until'] or AS_OF<atom['valid_until']))


def applicable_exception(exception,document,key,value):
    return (exception.get('approved') is True and exception['valid_from']<=AS_OF<exception['valid_until'] and exception['value']==value
            and exception['scope'].get('question_key')==key and all(exception['scope'].get(k)==document[k] for k in ('contract_id','unit','jurisdiction','contract_type')))


def analyse_cell(state,document,question):
    key=question['key']
    analysis={'run_id':uid('BATCH'),'at':now(),'document_version':document['version'],'document_sha256':document['sha256'],
              'question':copy.deepcopy(question),'answer':'','value':None,'status':'Não localizado na minuta','minuta':None,'standards':[],
              'dependencies':[],'rule':'Autoridade + permissão de demo + vigência + tipo + unidade + jurisdição + exceção exata aprovada',
              'applicability_reason':'Nenhum trecho literal encontrado; nenhuma resposta inferida.','mode':'deterministic_extraction'}
    if not document['segments']:
        analysis['status']='Documento ilegível'
        return analysis
    anchor=norm(question.get('anchor',question['label']))
    matches=[]
    for segment in document['segments']:
        for colon in re.finditer(':',segment['text']):
            if re.search(r'(?<!\w)'+re.escape(anchor)+r'$',norm(segment['text'][:colon.start()])):
                matches.append((segment,segment['text'][colon.end():]));break
    # Unrestricted semantic extraction is intentionally not claimed by this MVP.
    if not matches:
        return analysis
    segment,field_value=matches[0]
    value=parse_value(field_value,question['type'],key,document['version'])
    if value is None:
        return analysis
    analysis['minuta']={**segment,'value':value,'normalized':display(value,question['type']),'source_id':document['id'],'version':document['version'],'sha256':document['sha256']}
    if segment['text'] not in '\n'.join(s['text'] for s in document['segments']):
        return analysis
    consulted=[a for a in atoms(state) if a['question_key']==key]
    selected=[a for a in consulted if applicable(a,document,key)]
    analysis['dependencies']=[a['id'] for a in consulted if in_scope(a,document,key)]
    analysis['consulted_sources']=[{'id':a['id'],'version':a['version'],'used':a in selected,'reason':'Escopo, autoridade e vigência compatíveis.' if a in selected else 'Fora da permissão, vigência ou escopo do contrato.'} for a in consulted]
    analysis['standards']=copy.deepcopy(selected)
    if not selected:
        analysis.update(status='Sem padrão aplicável',applicability_reason='Sem fonte autorizada, vigente e no mesmo escopo. A resposta fica vazia.')
        return analysis
    if len({str(a['value']) for a in selected})>1:
        analysis.update(status='Fontes conflitantes',applicability_reason='Duas fontes autorizadas e vigentes no mesmo escopo discordam; revisão humana necessária.')
        return analysis
    exception=next((e for e in reversed(state['exceptions']) if applicable_exception(e,document,key,value)),None)
    expected=exception['value'] if exception else selected[0]['value']
    analysis['expected']=display(expected,question['type'])
    analysis['applicability_reason']=f"Fonte {selected[0]['document_id']} {selected[0]['version']} autorizada, vigente em {AS_OF}, para {document['contract_type']} / {document['unit']} / {document['jurisdiction']}."
    if exception:
        analysis['exception']=copy.deepcopy(exception)
        analysis['applicability_reason']+=' Exceção '+exception['id']+' aprovada e restrita ao ID, pergunta, unidade, jurisdição, tipo, valor e vigência indicados.'
    compare=COMPARATORS.get(key,'=')
    conform = bool(value) if compare=='present' else value<=expected if compare=='<=' else value>=expected if compare=='>=' else norm(value)==norm(expected)
    if exception: conform=True
    analysis.update(answer=display(value,question['type']),value=value,status='Conforme · exceção' if exception else 'Conforme' if conform else 'Divergência')
    return analysis


def find_document(state,document_id):
    document=next((d for d in state['documents'] if d['id']==document_id),None)
    if not document: raise ValueError('Documento não encontrado nesta sessão')
    return document


def active_template(state):
    return next(t for t in reversed(state['templates']) if t['id']==state['active_template'] and t['version']==state.get('active_template_version',1))


def process_document(state,document_id,only_key=None):
    document=find_document(state,document_id)
    if document['error']:
        try:
            document['segments']=extract_document(document['name'],base64.b64decode(document['raw_b64']))
        except Exception: pass
        document['error']=None if document['segments'] else 'Documento ilegível'
    for question in active_template(state)['questions']:
        if only_key and only_key!=question['key']: continue
        new=analyse_cell(state,document,question)
        new['template']={k:active_template(state)[k] for k in ('id','name','version')}
        old=document['cells'].get(question['key'])
        if old:
            old['history'].append(copy.deepcopy(old.get('candidate') or old['analysis']))
            if old['review']['status']!='Pendente':
                old['candidate']=new
            else:
                old['analysis']=new
            old['context_updated']=False
        else:
            document['cells'][question['key']]={'id':document['id']+':'+question['key'],'analysis':new,'candidate':None,'review':{'status':'Pendente'},'history':[],'context_updated':False}
    document['status']='Documento ilegível' if document['error'] else 'Revisão concluída'
    state['events'].append({'at':now(),'label':document['name']+' · '+document['status']})


def update_source(state, action='update'):
    if action not in ('update','revoke'): raise ValueError('Ação de fonte inválida')
    state['source_revision']+=1
    state['source_revoked']=action=='revoke'
    for document in state['documents']:
        for cell in document['cells'].values():
            if 'ATOM-RETENTION' in cell['analysis']['dependencies']:
                cell['context_updated']=True
    state['events'].append({'at':now(),'label':'ATOM-RETENTION '+('revogada' if action=='revoke' else 'atualizada: 30 → 20 dias')+' · células dependentes sinalizadas, sem sobrescrita'})


def review_cell(state,data):
    document=find_document(state,data.get('document_id'))
    cell=document['cells'].get(data.get('key'))
    if not cell: raise ValueError('Célula não encontrada')
    if cell['context_updated']:
        raise ValueError('A fonte mudou após esta análise. Reprocesse a célula antes de registrar uma decisão.')
    action=data.get('decision')
    if action not in ('confirm','correct','exception'): raise ValueError('Decisão inválida')
    reviewer=str(data.get('reviewer','')).strip()[:100]
    justification=str(data.get('justification','')).strip()[:1200]
    if len(reviewer)<3 or len(justification)<10: raise ValueError('Informe responsável e justificativa com pelo menos dez caracteres')
    if cell['candidate'] and data.get('accept_candidate') is not True:
        raise ValueError('Confira e aceite explicitamente a nova conclusão antes de substituir a análise protegida')
    chosen=cell['candidate'] or cell['analysis']
    decision={'id':uid('DEC'),'at':now(),'document_id':document['id'],'contract_id':document['contract_id'],'document_version':document['version'],
              'question_key':data['key'],'analysis_run_id':chosen['run_id'],'decision':action,'reviewer':reviewer,'justification':justification,
              'scope':{k:document[k] for k in ('contract_id','unit','jurisdiction','contract_type')},'source_ids':[s['id'] for s in chosen['standards']]}
    if action=='correct':
        correction=str(data.get('corrected_value','')).strip()[:300]
        if not correction: raise ValueError('Informe a correção humana')
        decision['corrected_value']=correction
    if action=='exception':
        if data.get('approved') is not True: raise ValueError('A exceção exige aprovação humana explícita')
        start,end=str(data.get('valid_from','')),str(data.get('valid_until',''))
        datetime.fromisoformat(start);datetime.fromisoformat(end)
        if not start<end: raise ValueError('Vigência inválida')
        evidence=str(data.get('evidence','')).strip()
        if not evidence or not any(evidence in s['text'] for s in document['segments']): raise ValueError('A evidência deve ser trecho literal desta minuta')
        if chosen['value'] is None: raise ValueError('Sem valor sustentado para registrar exceção')
        exception={'id':uid('EXC'),'scope':{**decision['scope'],'question_key':data['key']},'value':chosen['value'],
                   'approved':True,'reviewer':reviewer,'justification':justification,'evidence':evidence,'valid_from':start,'valid_until':end,'decision_id':decision['id'],'fixture':False}
        state['exceptions'].append(exception)
        decision['exception']=copy.deepcopy(exception)
    if cell['candidate']:
        cell['analysis']=cell['candidate'];cell['candidate']=None
    cell['review']={'status':{'confirm':'Confirmado','correct':'Corrigido','exception':'Exceção registrada'}[action],**decision}
    state['decisions'].append(decision)


def save_template(state,data):
    name=str(data.get('name','')).strip()[:80]
    label=str(data.get('question','')).strip()[:180]
    anchor=str(data.get('anchor','')).strip()[:100]
    kind=data.get('type')
    if not name or not label or not anchor or kind not in TYPES: raise ValueError('Informe nome, pergunta, termo literal e tipo da coluna')
    current=active_template(state)
    template_id=data.get('template_id') or uid('TPL')
    previous=[t['version'] for t in state['templates'] if t['id']==template_id]
    version=max(previous,default=0)+1
    question={'key':uid('custom'),'label':label,'anchor':anchor,'type':kind,'version':1}
    template={'id':template_id,'name':name,'version':version,'questions':copy.deepcopy(current['questions'])+[question]}
    state['templates'].append(template);state['active_template']=template_id;state['active_template_version']=version


def mutate(session_id,action,data):
    with transaction(session_id) as state:
        if action=='upload': upload(state,data)
        elif action=='process': process_document(state,data.get('document_id'),data.get('key'))
        elif action=='source': update_source(state,data.get('action','update'))
        elif action=='review': review_cell(state,data)
        elif action=='template': save_template(state,data)
        elif action=='select_template':
            version=data.get('version',1)
            if not any(t['id']==data.get('template_id') and t['version']==version for t in state['templates']): raise ValueError('Modelo desconhecido')
            state['active_template']=data['template_id'];state['active_template_version']=version
        elif action=='reset':
            # Reset forks in the browser; this endpoint never destroys prior audit state.
            raise ValueError('Abra um novo lote para preservar a auditoria')
        else: raise ValueError('Ação desconhecida')
        return public_state(state)


def citation(session_id,document_id,key,source_id,run_id):
    state=get_state(session_id);document=find_document(state,document_id)
    cell=document['cells'].get(key)
    if not cell: raise ValueError('Citação sem célula')
    analyses=[cell['analysis'],cell.get('candidate'),*cell['history']]
    analysis=next((a for a in analyses if a and a['run_id']==run_id),None)
    if not analysis: raise ValueError('Execução da citação não encontrada')
    if source_id==document['id']:
        segment=analysis['minuta']
        if not segment or not any(segment['text']==s['text'] for s in document['segments']) or analysis['document_sha256']!=document['sha256']:
            raise ValueError('Trecho ausente na versão apontada')
        return {'title':document['name'],'version':document['version'],'segments':document['segments'],'highlight':segment['text'],'locator':segment['locator'],'sha256':document['sha256']}
    source=next((s for s in analysis['standards'] if s['id']==source_id),None)
    if not source: raise ValueError('Fonte não consultada nesta execução')
    return {'title':source['document_id'],'version':source['version'],'segments':[{'text':source['text'],'locator':source['locator']}],
            'highlight':source['text'],'locator':source['locator'],'valid_from':source['valid_from'],'valid_until':source['valid_until']}


def export_csv(state):
    output=io.StringIO();writer=csv.writer(output,delimiter=';')
    writer.writerow(['documento','contrato','versão','pergunta','resultado da análise','situação da análise','estado da revisão','fontes','run_id','correção humana','justificativa','decisão_id'])
    def safe(value):
        value=str(value)
        return "'"+value if value.lstrip().startswith(('=','+','-','@')) else value
    for document in state['documents']:
        for cell in document['cells'].values():
            a=cell['analysis']
            writer.writerow([safe(v) for v in [document['name'],document['contract_id'],document['version'],a['question']['label'],a['answer'],a['status'],cell['review']['status'],','.join([document['id']]+[s['id']+' '+s['version'] for s in a['standards']]),a['run_id'],cell['review'].get('corrected_value',''),cell['review'].get('justification',''),cell['review'].get('id','')]])
    return ('\ufeff'+output.getvalue()).encode()
