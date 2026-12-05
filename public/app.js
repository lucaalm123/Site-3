'use strict';
const $ = (selector) => document.querySelector(selector);
let session = sessionStorage.getItem('vertice-session');
let data = { runs: [], events: [] };
let current = null;
let busy = false;
let lastSourceFocus = null;
const labels = { A: 'Rodada A', B: 'Rodada B', different_id: 'ID diferente', message_only: 'Sem versão', conflict: 'Conflito', ai_failure: 'Falha da IA' };
const modes = { real_model: 'IA local real · fatos validados', deterministic_fallback: 'IA indisponível · fallback determinístico' };
const escapeHTML = (value) => String(value ?? '').replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));
const time = (value) => new Date(value).toLocaleString('pt-BR', { timeZone: 'America/Sao_Paulo', hour12: false });
function status(message, error = false) { $('#status').textContent = message; $('#status').classList.toggle('error', error); }
async function api(path, body) {
  const response = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || 'Não foi possível consultar o servidor.');
  return value;
}
async function newSession() {
  data = await api('/api/reset', {});
  session = data.session_id;
  sessionStorage.setItem('vertice-session', session);
  current = null;
}
function setBusy(value) {
  busy = value;
  document.querySelectorAll('#open-case,#simulate,#run-scenario,#reset,#replay,#next-action-button,#lexi-source').forEach((el) => { el.disabled = value; });
  $('#recommendation').classList.toggle('busy', value);
  $('#case').setAttribute('aria-busy', String(value));
}
async function run(scenario = 'A', replay = false) {
  if (busy) return;
  setBusy(true);
  $('#opening').hidden = true;
  $('#folio-chapter').hidden = true;
  $('#case').hidden = false;
  $('#state-badge').textContent = 'Reavaliando contexto';
  $('#rec-title').textContent = 'A fonte mudou. Reavaliando o vínculo…';
  $('#rec-description').textContent = 'O motor confere a regra; a IA local lê apenas o contexto selecionado. Aguarde a execução real.';
  $('#recommendation').className = 'recommendation initial busy';
  $('#model-badge').textContent = 'Consultando IA local…';
  $('#lexi-message').textContent = 'Estou lendo a fonte novamente, sem mover os documentos. A versão do sistema continua v3.';
  status('Consultando fontes e executando o modelo local. A primeira leitura pode levar alguns segundos.');
  try {
    if (!session) await newSession();
    data = await api('/api/run', { session_id: session, scenario, replay });
    current = data.run;
    render();
    status(data.duplicate ? 'Evento idêntico já processado. Nenhuma rodada duplicada; a reentrega ficou na trilha.' : `Execução concluída · ${current.run_id} · ${modes[current.execution_mode]}`);
  } catch (error) {
    status(error.message, true);
    if (current) render();
    else { $('#rec-title').textContent = 'Não foi possível concluir a consulta'; $('#rec-description').textContent = 'As evidências ainda não foram verificadas. Tente abrir o caso novamente ou reinicie o cenário.'; $('#state-badge').textContent = 'Falha de conexão'; }
  } finally { setBusy(false); }
}
function sourceURL(id, snapshot = current?.run_id) {
  return `/api/source?${new URLSearchParams({ session_id: session, snapshot_id: snapshot, evidence_id: id })}`;
}
function render() {
  if (!current) return;
  const context = current.context;
  const divergent = current.state === 'divergente';
  const applicable = current.state === 'aplicável';
  const email = context.sources.find((source) => source.evidence_id === 'EML-071');
  const originalEmail = email || context.excluded_evidence.find((source) => source.evidence_id === 'EML-071');
  $('#opening').hidden = true;
  $('#folio-chapter').hidden = true;
  $('#case').hidden = false;
  $('#process-context').classList.add('done');
  $('#process-decide').classList.add('done');
  $('#recommendation').className = `recommendation ${applicable ? 'applicable' : divergent ? 'divergent' : 'conflict'}`;
  $('#state-badge').textContent = current.state;
  $('#round-label').textContent = labels[current.scenario].toUpperCase();
  $('#rec-title').textContent = current.recommendation;
  $('#rec-description').textContent = divergent ? 'A versão vigente é v3, mas a aprovação formal cita v2. A mensagem “aprovado”, sem versão, não resolve a divergência.' : applicable ? 'O sistema e a aprovação formal apontam para a v3 do NIM-047. O vínculo atende à regra; a conferência final continua humana.' : current.gaps_or_conflicts.join(' ');
  $('#version-comparison').innerHTML = `<span>Sistema <strong>v3</strong></span><span aria-hidden="true">${divergent ? '≠' : applicable ? '=' : '↔'}</span><span class="${divergent ? 'mismatch' : ''}">E-mail <strong>${escapeHTML(originalEmail?.version || 'sem versão')}</strong>${originalEmail?.contract_id !== 'NIM-047' && originalEmail ? ' · ID NIM-048' : ''}</span><span>POL-ASS-01 · v1</span>`;
  $('#next-action').textContent = context.next_action.action;
  $('#next-action-button').innerHTML = `${applicable ? 'Preparar conferência' : divergent ? 'Pedir aprovação da v3' : 'Preparar revisão humana'} <span>↗</span>`;
  $('#email-contract').textContent = originalEmail?.contract_id || 'Sem vínculo formal';
  $('#email-revision').textContent = `r${originalEmail?.revision || '—'}`;
  $('#email-excerpt-label').textContent = originalEmail ? 'VERSÃO APROVADA' : 'EVIDÊNCIA INSUFICIENTE';
  $('#email-excerpt').innerHTML = originalEmail ? `“Aprovo formalmente o contrato ${escapeHTML(originalEmail.contract_id)}, <mark>versão ${escapeHTML(originalEmail.version)}</mark>, para encaminhamento à conferência final.”` : '“<mark>aprovado</mark>” — sem ID, sem versão e sem aprovação formal.';
  $('#email-note').textContent = originalEmail ? `Papel aprovador autorizado · origem 16h32 · captura ${divergent ? '16h50' : '16h45'}.${divergent ? ' Apenas v3 → v2 foi alterado no conteúdo.' : current.scenario === 'conflict' ? ' Há uma suspensão formal aplicável (EML-072).' : ''}` : 'MSG-018 · mensagem genérica, excluída da verificação de aplicabilidade.';
  $('#email-locator').textContent = originalEmail ? 'EML-071 / corpo §1' : 'MSG-018 / corpo §1';
  $('#email-open').dataset.source = originalEmail ? 'EML-071' : 'MSG-018';
  $('#model-badge').textContent = modes[current.execution_mode];
  $('#lexi-step').textContent = divergent ? 'LEXI / 2. CONFIRA O QUE MUDOU' : applicable ? 'LEXI / 1. CONFIRA A APROVAÇÃO' : 'LEXI / REVISÃO HUMANA NECESSÁRIA';
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) $('.lexi-guide img').animate([{transform:'translateX(-16px)'},{transform:'translateX(0)'}],{duration:650,easing:'ease-out'});
  $('#lexi-source').dataset.source = current.scenario === 'conflict' ? 'EML-072' : originalEmail ? 'EML-071' : 'MSG-018';
  $('#lexi-source').textContent = divergent ? 'Ver v2 no e-mail ↗' : current.scenario === 'conflict' ? 'Conferir a suspensão ↗' : originalEmail ? 'Conferir o e-mail ↗' : 'Ver por que não basta ↗';
  $('#lexi-source').disabled = false;
  $('#lexi-message').textContent = divergent ? 'Olhe os destaques: v3 na minuta, v2 no e-mail. Precisamos da aprovação da versão atual — a mensagem genérica não basta.' : applicable ? 'Encontrei o vínculo: mesmo contrato, mesma versão, papel autorizado. Agora, a conferência final é com você.' : current.scenario === 'conflict' ? 'Duas fontes formais se contradizem. Não escolha a mais conveniente: leve ambas à revisão humana.' : 'Falta uma aprovação formal vinculada ao NIM-047 v3. Um nome parecido ou um “aprovado” não substitui essa evidência.';
  if (current.execution_mode !== 'real_model') $('#lexi-message').textContent += ' A IA está indisponível; este resultado veio do motor de regras.';
  $('#retrieved').innerHTML = context.sources.map((source) => `<li><button class="inline-source" data-source="${escapeHTML(source.evidence_id)}">${escapeHTML(source.evidence_id)}</button> · ${escapeHTML(source.locator)}</li>`).join('');
  $('#excluded').innerHTML = context.excluded_evidence.map((source) => `<div><button class="inline-source" data-source="${escapeHTML(source.evidence_id)}">${escapeHTML(source.evidence_id)}</button><p>${escapeHTML(source.reason)}</p></div>`).join('') || '<p>Nenhum item excluído.</p>';
  $('#gaps').textContent = context.gaps_or_conflicts.join(' ') || 'Nenhuma lacuna ou conflito detectado no recorte sintético.';
  $('#context-json').textContent = JSON.stringify({contexto_enviado:current.model_audit.request_context,saida_estruturada_do_modelo:current.model_audit.model_output||null,redacao:current.model_audit.explanation_rendering||'fallback'}, null, 2);
  $('#model-audit').textContent = `${modes[current.execution_mode]} · ${current.model_audit.model}\nContexto SHA-256: ${current.model_audit.context_sha256}\nConsumo confirmado: ${current.model_audit.context_consumed ? 'sim' : 'não'} · ${current.run_id}`;
  const existingExplanation = $('#ai-explanation');
  if (existingExplanation) existingExplanation.remove();
  const ai = document.createElement('div');
  ai.id = 'ai-explanation';
  ai.innerHTML = `<h3>${current.execution_mode === 'real_model' ? 'Fatos da IA · redação verificada' : 'Explicação do fallback determinístico'}</h3><p>${escapeHTML(current.explanation)}</p><p class="muted">${current.execution_mode==='real_model'?'A IA extrai os fatos; o texto é composto por template após conferência contra as fontes. ':''}Citações validadas: ${current.evidence_ids.map(escapeHTML).join(', ')}${current.ai_error ? ' · Motivo: ' + escapeHTML(current.ai_error) : ''}</p>`;
  $('#model-audit').before(ai);
  $('#timeline').innerHTML = data.events.map((event) => `<li><span class="mono">${escapeHTML(time(event.at))} · ${escapeHTML(event.run_id || event.event_id || '')}</span>${escapeHTML(event.label)}</li>`).join('');
  $('#run-count').textContent = `${data.runs.length} RODADA${data.runs.length === 1 ? '' : 'S'}`;
  $('#snapshot-list').innerHTML = data.runs.map((item) => `<article class="snapshot"><div><span class="snapshot-label">${escapeHTML(labels[item.scenario])}</span><div class="mono">${escapeHTML(item.run_id)}</div><small>${escapeHTML(time(item.executed_at))}</small></div><div><p><strong>Entrada:</strong> sistema v3 · e-mail ${escapeHTML(item.context.sources.find((source) => source.evidence_id === 'EML-071')?.version || 'sem aprovação vinculada')}</p><p><strong>Esperado:</strong> ${escapeHTML(item.expected)}</p><p><strong>Observado:</strong> ${escapeHTML(item.observed)}</p><p class="muted">${escapeHTML(modes[item.execution_mode])} · referência 05/12/2026 16h50</p></div><button class="text-button" data-snapshot="${escapeHTML(item.run_id)}">Rever rodada ↗</button></article>`).join('');
}
async function openSource(id, trigger) {
  if (!current) return;
  lastSourceFocus = trigger;
  try {
    const source = await api(sourceURL(id));
    $('#source-title').textContent = source.title;
    const terms = [['Evidência', source.evidence_id], ['Origem', source.origin], ['Localizador', source.locator], ['Revisão da fonte', source.revision], ['Horário de origem', source.source_at], ['Horário de captura', source.captured_at], ['Autoria / papel', source.role || source.author || 'Sistema sintético']];
    $('#source-content').innerHTML = `<dl>${terms.map(([term, value]) => `<dt>${escapeHTML(term)}</dt><dd>${escapeHTML(value)}</dd>`).join('')}</dl><blockquote>${escapeHTML(source.text)}</blockquote>${id === 'SYS-047' ? '<details><summary>Consultar versão anterior v2</summary><p>Registro histórico 2 · NIM-047 v2 · Nimbo Serviços. Vigente de 01/12/2026 09h00 até 05/12/2026 15h00; substituído pela v3. Não é a versão vigente na data de referência.</p></details>' : ''}${source.reason ? `<p class="notice">Exclusão: ${escapeHTML(source.reason)}</p>` : ''}`;
    $('#source-json').href = sourceURL(id);
    $('#source-dialog').showModal();
    $('#close-source').focus();
  } catch (error) { status(error.message, true); }
}
function closeSource() { $('#source-dialog').close(); lastSourceFocus?.focus(); }
document.addEventListener('click', (event) => {
  const source = event.target.closest('[data-source]');
  if (source) openSource(source.dataset.source, source);
  const snapshot = event.target.closest('[data-snapshot]');
  if (snapshot && !busy) { current = data.runs.find((item) => item.run_id === snapshot.dataset.snapshot); render(); $('#recommendation').scrollIntoView({ block: 'start' }); status(`Snapshot imutável ${current.run_id} restaurado para consulta. Nenhuma nova execução.`); }
});
$('#open-case').addEventListener('click', () => run());
$('#simulate').addEventListener('click', () => run('B'));
$('#replay').addEventListener('click', () => run(current?.scenario || 'A', true));
$('#run-scenario').addEventListener('click', () => run($('#scenario').value));
$('#difference').addEventListener('click', () => { $('#email-sheet').focus(); $('#email-sheet').scrollIntoView({ block: 'center' }); $('#email-sheet').classList.remove('pulse'); requestAnimationFrame(() => $('#email-sheet').classList.add('pulse')); });
$('#close-source').addEventListener('click', closeSource);
$('#source-dialog').addEventListener('cancel', () => { lastSourceFocus?.focus(); });
$('#source-dialog').addEventListener('click', (event) => { if (event.target === $('#source-dialog')) { const r = $('#source-dialog').getBoundingClientRect(); if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) closeSource(); } });
$('#next-action-button').addEventListener('click', () => { $('#action-description').textContent = current?.next_action.action || ''; $('#action-dialog').showModal(); $('#close-action').focus(); });
function closeAction() { $('#action-dialog').close(); $('#next-action-button').focus(); }
$('#close-action').addEventListener('click', closeAction);
$('#acknowledge').addEventListener('click', closeAction);
$('#reset').addEventListener('click', async () => { if (busy) return; await newSession(); $('#case').hidden = true; $('#opening').hidden = false; $('#folio-chapter').hidden = false; $('#open-case').focus(); $('#main').scrollIntoView({ block: 'start' }); });
$('#export').addEventListener('click', () => { const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })); const link = document.createElement('a'); link.href = url; link.download = 'vertice-evidencias.json'; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); });
(async () => { if (session) { try { data = await api(`/api/history?session_id=${encodeURIComponent(session)}`); current = data.runs.at(-1); if (current) render(); } catch { session = null; } } })();
