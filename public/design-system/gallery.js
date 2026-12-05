addEventListener("DOMContentLoaded", () => {
document.querySelectorAll('.kit-card').forEach(card => {
  const cat = card.querySelector('vertice-gato');
  if (!cat) return;
  card.querySelector('[data-play]').addEventListener('click',()=>cat.play());
  card.querySelector('[data-pause]').addEventListener('click',()=>cat.pause());
});
});
