'use strict';
let index = Math.max(0, Math.min(3, Number(location.hash.replace('#','')) - 1 || 0));
const slides = [...document.querySelectorAll('.slide')];
function show(next) {
  index = Math.max(0, Math.min(3, next));
  slides.forEach((slide, i) => { slide.hidden = i !== index; });
  document.querySelectorAll('[data-slide]').forEach((button, i) => { button.setAttribute('aria-current', String(i === index)); });
  document.querySelector('#previous').disabled = index === 0;
  document.querySelector('#next').disabled = index === 3;
  history.replaceState(null,'',`#${index+1}`);
}
document.querySelector('#previous').addEventListener('click', () => show(index-1));
document.querySelector('#next').addEventListener('click', () => show(index+1));
document.querySelectorAll('[data-slide]').forEach((button) => button.addEventListener('click', () => show(Number(button.dataset.slide))));
document.addEventListener('keydown', (event) => { if(event.key==='ArrowRight') show(index+1); if(event.key==='ArrowLeft') show(index-1); });
document.querySelector('#print').addEventListener('click', () => window.print());
document.querySelector('.screenshot-frame img').addEventListener('error', (event) => { event.target.hidden = true; });
fetch('/proof.json').then((response) => { if(!response.ok) throw new Error('Pendente'); return response.json(); }).then((proof) => {
  const a = proof.runs.find((run)=>run.scenario==='A'), b=proof.runs.find((run)=>run.scenario==='B');
  for(const [id,run] of [['a',a],['b',b]]) {
    document.querySelector(`#proof-${id}`).textContent = `${run.run_id} · ${run.state}\n${run.execution_mode} · contexto consumido: ${run.model_audit.context_consumed ? 'sim' : 'não'}\nEsperado = observado: ${run.expected === run.observed ? 'sim' : 'NÃO'}`;
  }
  document.querySelector('#proof-status').textContent = proof.model_requirement_met ? 'OBSERVADO · IA real nas duas rodadas' : 'PENDÊNCIA · validar IA real nas duas rodadas';
}).catch(() => { document.querySelector('#proof-status').textContent='PENDENTE · executar scripts/prove.py'; });
show(index);
