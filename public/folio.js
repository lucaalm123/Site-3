'use strict';
// Hinged nested strips form an original A4 sheet; no video or source artwork reused.
const chapter = document.querySelector('#folio-chapter');
const sheet = document.querySelector('#turning-leaf');
const control = document.querySelector('#folio-progress');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const strips = [];
let parent = sheet;
for (let i = 0; i < 12; i++) {
  const strip = document.createElement('div');
  strip.className = 'leaf-strip';
  strip.style.setProperty('--strip', i);
  const front = document.createElement('div'); front.className = 'leaf-front';
  const back = document.createElement('div'); back.className = 'leaf-back';
  strip.append(front, back); parent.append(strip); strips.push(strip); parent = strip;
}
function setProgress(raw) {
  const value = Math.min(1, Math.max(0, raw));
  const p = reduced.matches ? (value < .5 ? 0 : 1) : value;
  const bend = Math.sin(p * Math.PI) * 8;
  sheet.style.transform = `rotateY(${-p * 180 + bend * 2}deg)`;
  strips.forEach((strip, i) => { strip.style.transform = `rotateY(${-bend * Math.sin((i + 1) / 12 * Math.PI)}deg)`; });
  sheet.style.filter = `drop-shadow(${Math.sin(p * Math.PI) * 5}px 9px ${5 + Math.sin(p * Math.PI) * 10}px #3a29272b)`;
  document.querySelector('#folio-shadow').style.opacity = String(.05 + Math.sin(p * Math.PI) * .2);
  document.querySelector('#folio-state').textContent = p < .3 ? '01 / A aprovação encontra a minuta' : p < .75 ? '02 / Uma nova evidência vira a página' : '03 / A diferença pede uma nova orientação';
  control.value = Math.round(value * 100);
  control.setAttribute('aria-valuetext', `${Math.round(value * 100)}% da virada; ${p < .5 ? 'aprovação v3' : 'e-mail v2 versus sistema v3'}`);
}
let ticking = false;
function scrollUpdate() {
  if (ticking || chapter.hidden) return;
  ticking = true;
  requestAnimationFrame(() => {
    const top = chapter.getBoundingClientRect().top + scrollY;
    const distance = chapter.offsetHeight - document.querySelector('.folio-sticky').offsetHeight;
    const maxScroll = Math.max(0, document.documentElement.scrollHeight - innerHeight);
    const end = Math.min(top + distance, maxScroll);
    const start = Math.max(0, Math.min(top, end - distance));
    setProgress((scrollY - start) / Math.max(1, end - start));
    ticking = false;
  });
}
addEventListener('scroll', scrollUpdate, { passive: true });
addEventListener('resize', scrollUpdate);
reduced.addEventListener('change', () => setProgress(Number(control.value)/100));
control.addEventListener('input', () => setProgress(Number(control.value)/100));
document.querySelector('#folio-prev').addEventListener('click', () => setProgress(0));
document.querySelector('#folio-next').addEventListener('click', () => setProgress(1));
document.querySelector('#folio-open').addEventListener('click', () => document.querySelector('#open-case').click());
setProgress(0);
