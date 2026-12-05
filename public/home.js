const motionQuery=matchMedia('(prefers-reduced-motion: reduce)');
const panels=[...document.querySelectorAll('.journey-panel')];
const dots=[...document.querySelectorAll('.journey-progress i')];
const journey=document.querySelector('.journey');
const actor=document.querySelector('#journey-cat');
const heroCat=document.querySelector('#hero-cat');
const motionButton=document.querySelector('#motion-toggle');
let preference='on';try{preference=localStorage.getItem('vertice.motion')||'on';}catch{}
let moving=false,scheduled=false,lastStep=-1;
const labels=['01 / A BASE É SUA.','02 / A MINUTA TEM HISTÓRIA.','03 / O CONTEXTO CONTINUA.'];
const chips=['Política + contrato + contexto','Uma minuta. Suas evidências.','Fonte oficial. Revisão humana.'];
const poses=['walk','point','wave'];
function render(){
  scheduled=false;
  if(!moving)return;
  const rect=journey.getBoundingClientRect();
  const range=Math.max(1,rect.height-innerHeight);
  const progress=Math.max(0,Math.min(1,-rect.top/range));
  const step=Math.min(2,Math.floor(progress*3));
  if(step!==lastStep){
    panels.forEach((panel,i)=>panel.hidden=i!==step);
    dots.forEach((dot,i)=>dot.classList.toggle('active',i===step));
    document.querySelector('#scene-label').textContent=labels[step];
    document.querySelector('#scene-chip').textContent=chips[step];
    actor.dataset.pose=poses[step];lastStep=step;
  }
  actor.style.setProperty('--gait',Math.sin(scrollY/34)*15+'deg');
  actor.style.setProperty('--turn',Math.sin(progress*Math.PI*3)*8+'deg');
  actor.style.translate=Math.sin(progress*Math.PI*2)*18+'px 0';
  heroCat.style.setProperty('--turn',Math.max(-5,Math.min(8,scrollY/80))+'deg');
}
function schedule(){if(!scheduled&&moving){scheduled=true;requestAnimationFrame(render);}}
function configure(){
  moving=!motionQuery.matches&&preference!=='off';
  document.body.classList.toggle('motion-ready',moving);
  document.body.classList.toggle('motion-off',!moving);
  motionButton.textContent=moving?'Pausar animação':'Ativar animação';
  motionButton.setAttribute('aria-pressed',String(!moving));
  motionButton.disabled=motionQuery.matches;
  motionButton.title=motionQuery.matches?'Movimento reduzido está ativo no seu sistema.':'Controlar a animação da Lexi';
  lastStep=-1;
  if(!moving){panels.forEach(panel=>panel.hidden=false);actor.style.translate='none';}
  schedule();
}
motionButton.addEventListener('click',()=>{preference=moving?'off':'on';try{localStorage.setItem('vertice.motion',preference);}catch{}configure();});
motionQuery.addEventListener('change',configure);
addEventListener('scroll',schedule,{passive:true});addEventListener('resize',schedule);
document.querySelector('.hero-art').addEventListener('pointermove',event=>{
  if(!moving)return;
  const r=event.currentTarget.getBoundingClientRect();
  heroCat.style.setProperty('--look-x',((event.clientX-r.left)/r.width-.5)*7+'px');
  heroCat.style.setProperty('--look-y',((event.clientY-r.top)/r.height-.5)*5+'px');
});
configure();
