const motionButton=document.querySelector('#motion');
const preference=matchMedia('(prefers-reduced-motion: reduce)');
const cats=[...document.querySelectorAll('vertice-gato')];
let paused=false;
const visible=new Set();
function syncMotion(){
  const off=paused||preference.matches;
  document.documentElement.classList.toggle('motion-off',off);
  motionButton.disabled=preference.matches;
  motionButton.setAttribute('aria-pressed',String(off));
  motionButton.textContent=preference.matches?'Movimento reduzido':paused?'Retomar animações':'Pausar animações';
  for(const cat of cats){if(off||!visible.has(cat))cat.pause();else cat.play();}
}
motionButton.addEventListener('click',()=>{paused=!paused;syncMotion();});
preference.addEventListener('change',syncMotion);
const observer=new IntersectionObserver(entries=>{
  for(const entry of entries){
    if(entry.isIntersecting)visible.add(entry.target);else visible.delete(entry.target);
  }
  syncMotion();
},{threshold:.2});
cats.forEach(cat=>observer.observe(cat));
syncMotion();
