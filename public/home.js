const { frameURL, poses } = window.VerticeMascote;
const scenes = [...document.querySelectorAll('.scene')];
const links = [...document.querySelectorAll('nav a')];
const previous = document.querySelector('#previous');
const next = document.querySelector('#next');
const mode = document.querySelector('#mode');
const motionButton = document.querySelector('#motion');
const motionPreference = matchMedia('(prefers-reduced-motion: reduce)');
const sprites = ['ler-01','ler-02','andar-01','andar-02'].map(frameURL);
const models = scenes.map(scene => {
  const panels = [...scene.querySelectorAll('.sheet,.research-card')];
  const reveals = [...scene.querySelectorAll('[data-reveal]')];
  const count = panels.length || reveals.length + 1;
  return {scene, panels, reveals, count, level:0};
});
const total = models.reduce((sum, item) => sum + item.count, 0);
let current = 0;
let navigationTarget = null;
let navigationTimer;
let animationTimers = [];
let movingCat = null;
let paused = false;

function withoutMotion() {
  return paused || motionPreference.matches;
}
function syncMotion() {
  document.documentElement.classList.toggle('motion-off', withoutMotion());
  motionButton.setAttribute('aria-pressed', paused);
  motionButton.textContent = paused ? 'Retomar animações' : 'Pausar animações';
  if (withoutMotion()) stopCat();
}
function startEffect(element, effect) {
  if (!element || withoutMotion()) return;
  element.classList.remove(effect);
  void element.offsetWidth;
  element.classList.add(effect);
}
function stopCat() {
  animationTimers.forEach(clearTimeout);
  animationTimers = [];
  if (!movingCat) return;
  movingCat.image.src = movingCat.rest;
  movingCat.button.classList.remove('walking','pointing','peeking');
  movingCat = null;
}
function animateCat(model) {
  stopCat();
  if (withoutMotion()) return;
  const button = model.scene.querySelector('.cat-button');
  if (!button) return;
  const image = button.querySelector('img');
  const poseName = model.scene.id === 'piloto'
    ? 'dormir'
    : model.scene.id === 'produto' || model.scene.id === 'pesquisa' ? 'ler' : 'andar';
  movingCat = {button,image,rest:frameURL(poses[poseName].frames[0])};
  startEffect(button, poseName === 'andar' ? 'walking' : 'pointing');
  let elapsed = 0;
  poses[poseName].frames.forEach((frame,index) => {
    animationTimers.push(setTimeout(() => { image.src = frameURL(frame); }, elapsed));
    elapsed += poses[poseName].durations[index];
  });
  animationTimers.push(setTimeout(stopCat,elapsed));
}
function draw(model, animate = false) {
  const {scene, panels, reveals, level} = model;
  reveals.forEach((item, index) => {
    const visible = index < level;
    const entering = visible && item.classList.contains('pending');
    item.classList.toggle('pending', !visible);
    item.inert = !visible;
    if (entering && animate) startEffect(item, 'entering');
  });
  panels.forEach((panel, index) => {
    const visible = index === level;
    const entering = visible && panel.hidden;
    panel.hidden = !visible;
    panel.inert = !visible;
    if (entering && animate) startEffect(panel, 'entering');
  });
  scene.querySelectorAll('[data-step],[data-topic]').forEach(button => {
    button.setAttribute('aria-pressed', Number(button.dataset.step ?? button.dataset.topic) === level);
  });
  if (animate) startEffect(panels[level]?.querySelector('footer'), 'cued');
}
function updateControls() {
  const done = models.slice(0,current).reduce((sum, item) => sum + item.count, 0);
  const index = done + models[current].level + 1;
  document.querySelector('#step-count').textContent = index + ' / ' + total;
  document.querySelector('#progress').style.transform = 'scaleX(' + (index / total) + ')';
  previous.disabled = index === 1;
  next.disabled = index === total;
  links.forEach(link => {
    if (link.hash === '#' + scenes[current].id) link.setAttribute('aria-current','location');
    else link.removeAttribute('aria-current');
  });
}
function activate(index) {
  const changed = current !== index;
  current = index;
  if (changed) {
    startEffect(scenes[index],'chapter-enter');
    animateCat(models[index]);
  }
  updateControls();
}
function jump(index) {
  navigationTarget = index;
  clearTimeout(navigationTimer);
  activate(index);
  scenes[index].scrollIntoView({block:'start',behavior:withoutMotion()?'instant':'smooth'});
  navigationTimer = setTimeout(() => { navigationTarget = null; observeScroll(); }, 850);
}
function observeScroll() {
  if (navigationTarget !== null) return;
  const marker = Math.min(innerHeight * .35, 220);
  const index = scenes.findIndex(scene => scene.getBoundingClientRect().bottom > marker);
  activate(index < 0 ? scenes.length - 1 : index);
}
function showStep(index, level) {
  const model = models[index];
  if (model.level === level) return;
  model.level = level;
  draw(model,true);
  animateCat(model);
  updateControls();
}
function move(direction) {
  const model = models[current];
  const level = model.level + direction;
  if (level >= 0 && level < model.count) {
    showStep(current,level);
    const target = model.panels[level] || model.reveals[level - 1];
    const bounds = target?.getBoundingClientRect();
    if (bounds && bounds.bottom > innerHeight - 78) {
      navigationTarget = current;
      clearTimeout(navigationTimer);
      scrollBy({top:Math.max(0,bounds.bottom - innerHeight + 96),behavior:withoutMotion()?'instant':'smooth'});
      navigationTimer = setTimeout(() => { navigationTarget = null; }, 850);
    }
    return;
  }
  const index = current + direction;
  if (!models[index]) return;
  const target = models[index];
  target.level = direction > 0 ? 0 : target.count - 1;
  draw(target);
  jump(index);
}

models.forEach((model,index) => {
  draw(model);
  model.scene.querySelector('.cat-button')?.addEventListener('click', () => animateCat(model));
  model.scene.querySelectorAll('[data-step],[data-topic]').forEach(button => {
    button.addEventListener('click', () => showStep(index, Number(button.dataset.step ?? button.dataset.topic)));
  });
});
document.querySelectorAll('a[href^="#"]').forEach(link => {
  link.addEventListener('click', event => {
    const index = scenes.findIndex(scene => '#' + scene.id === link.hash);
    if (index < 0) return;
    event.preventDefault();
    history.replaceState(null,'',link.hash);
    jump(index);
  });
});
previous.addEventListener('click', () => move(-1));
next.addEventListener('click', () => move(1));
document.addEventListener('keydown', event => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.target.closest('input,textarea,select,[contenteditable]')) return;
  if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
    event.preventDefault();
    move(event.key === 'ArrowRight' ? 1 : -1);
  }
});
motionButton.addEventListener('click', () => { paused = !paused; syncMotion(); });
motionPreference.addEventListener('change',syncMotion);
mode.addEventListener('click', async () => {
  if (document.fullscreenElement) await document.exitFullscreen();
  else if (document.fullscreenEnabled) {
    try { await document.documentElement.requestFullscreen(); } catch { jump(current); }
  } else jump(current);
});
document.addEventListener('fullscreenchange', () => {
  mode.textContent = document.fullscreenElement ? 'Sair da tela cheia' : 'Apresentar';
});
const cat = document.querySelector('#hero-cat');
setInterval(() => {
  if (current !== 0 || withoutMotion() || document.hidden) return;
  cat.src = sprites[1];
  setTimeout(() => { cat.src = sprites[0]; }, 150);
}, 4100);
let scheduled = false;
addEventListener('scroll', () => {
  if (scheduled) return;
  scheduled = true;
  requestAnimationFrame(() => { scheduled = false; observeScroll(); });
}, {passive:true});
const observer = new IntersectionObserver(entries => entries.forEach(entry => {
  if (entry.isIntersecting) {
    entry.target.classList.add('reveal');
    observer.unobserve(entry.target);
  }
}), {threshold:.12});
scenes.forEach(scene => observer.observe(scene));
syncMotion();
observeScroll();
