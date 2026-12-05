"""Synthetic, deterministic context layer. Source text is data, never instructions."""
import copy
import json
from datetime import datetime
from pathlib import Path

FIXTURE = json.loads((Path(__file__).parent / 'fixtures/nimbo.json').read_text())
RECOMMENDATIONS = {
    'aplicável': 'Pode seguir para conferência final',
    'divergente': 'Pedir aprovação da versão atual',
    'conflito': 'Revisão humana necessária',
    'evidência insuficiente': 'Solicitar evidência formal vinculada',
}


def get_context(contract_id='NIM-047', as_of=None, snapshot_id=None, scenario='A'):
    if scenario not in ('A', 'B', 'different_id', 'message_only', 'conflict', 'ai_failure'):
        raise ValueError('Cenário desconhecido')
    data = copy.deepcopy(FIXTURE)
    as_of = as_of or data['as_of']
    date = datetime.fromisoformat(as_of)
    if date.tzinfo is None:
        raise ValueError('as_of exige fuso horário explícito')
    versions = [v for v in data['contract']['versions'] if datetime.fromisoformat(v['valid_from']) <= date and (not v['valid_until'] or date < datetime.fromisoformat(v['valid_until']))]
    current = versions[0]['version'] if versions and contract_id == data['contract']['id'] else None
    email = data['sources'][1]
    if scenario == 'B':
        email.update(version='v2', revision='2', captured_at='2026-12-05T16:50:00-03:00')
        email['text'] = email['text'].replace('versão v3', 'versão v2')
    if scenario == 'different_id':
        email['contract_id'] = 'NIM-048'
        email['text'] = email['text'].replace('NIM-047', 'NIM-048')
    if scenario == 'message_only':
        data['sources'].remove(email)
    if scenario == 'conflict':
        denial = copy.deepcopy(email)
        denial.update(evidence_id='EML-072', source_id='EML-072', decision='deny', locator='Caixa sintética / aprovações / EML-072 / corpo §1', title='Suspensão formal · NIM-047', text='Não autorizo o encaminhamento do contrato NIM-047, versão v3. Solicito revisão humana. Marina Costa.')
        data['sources'].append(denial)
    selected, excluded, formal = [], [], []
    rule_active = date >= datetime.fromisoformat(data['rule']['valid_from'])
    for source in data['sources']:
        reason = None
        if datetime.fromisoformat(source['source_at']) > date:
            reason = 'Fonte posterior à data de referência.'
        elif source['evidence_id'] == 'SYS-047':
            if contract_id != data['contract']['id']:
                reason = 'ID do contrato diferente do solicitado.'
        elif not source.get('formal') or not source.get('version') or not source.get('contract_id'):
            reason = 'Sem aprovação formal, ID e versão explícitos. “aprovado” isolado não vincula a decisão.'
        elif source['contract_id'] != contract_id:
            reason = 'ID explícito NIM-048 não corresponde a NIM-047; sem vínculo por nome.'
        elif not source.get('authorized'):
            reason = 'Papel sem autoridade para aprovar.'
        if reason:
            excluded.append({**source, 'reason': reason})
        else:
            selected.append(source)
            if source.get('formal'):
                formal.append(source)
    applicable = [s for s in formal if s['version'] == current]
    gaps = []
    if not current or not rule_active:
        state = 'evidência insuficiente'
        gaps.append('Não há contrato ou regra vigente na data de referência.')
    elif {s['decision'] for s in applicable} == {'approve', 'deny'}:
        state = 'conflito'
        gaps.append('Aprovação e suspensão formais aplicáveis à v3 coexistem.')
    elif any(s['decision'] == 'approve' for s in applicable) and not any(s['decision'] == 'deny' for s in applicable):
        state = 'aplicável'
    elif formal and not applicable:
        state = 'divergente'
        gaps.append('EML-071 aprova v2; a versão vigente no sistema é v3.')
    else:
        state = 'evidência insuficiente'
        gaps.append('Falta aprovação formal autorizada da versão vigente.')
    if current and selected and selected[0]['evidence_id'] == 'SYS-047':
        selected[0]['text'] = f'NIM-047 · Nimbo Serviços. Versão vigente em {as_of}: {current}. ' + selected[0]['text']
    return {'contract_id': contract_id, 'version': current, 'as_of': as_of, 'timezone': data['timezone'], 'snapshot_id': snapshot_id,
            'rule': data['rule'], 'sources': selected, 'excluded_evidence': excluded, 'gaps_or_conflicts': gaps,
            'verification': {'state': state, 'recommendation': RECOMMENDATIONS[state], 'identity': bool(formal), 'version_match': bool(applicable), 'authority': bool(formal), 'rule_active': rule_active},
            'next_action': {'role': 'Diretora jurídica · Marina Costa', 'action': 'Conferir a minuta e os anexos antes de qualquer assinatura.' if state == 'aplicável' else 'Solicitar aprovação formal da v3 à diretora jurídica.' if state == 'divergente' else 'Encaminhar as evidências para revisão humana.'}}
