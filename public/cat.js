(() => {
const assetRoot = new URL('../assets/gato/', document.currentScript.src);
const poses = {
  andar: { frames: ['andar-01','andar-02','andar-03','andar-02'], durations: [130,115,130,115] },
  dormir: { frames: ['dormir-01','dormir-02','dormir-03','dormir-02'], durations: [550,380,550,380] },
  ler: { frames: ['ler-01','ler-02','ler-03','ler-02'], durations: [750,190,400,190] }
};
const frameURL = name => new URL(name + '.png', assetRoot).href;
const preference = matchMedia('(prefers-reduced-motion: reduce)');

class VerticeGato extends HTMLElement {
  static observedAttributes = ['pose','data-loop','data-playing'];
  frames = new Map();
  revision = 0;
  connectedCallback() {
    if (!this.image) {
      this.image = document.createElement('img');
      this.image.alt = '';
      this.append(this.image);
    }
    preference.addEventListener('change',this.update);
    this.update();
  }
  disconnectedCallback() {
    preference.removeEventListener('change',this.update);
    clearTimeout(this.timer);
    this.revision++;
  }
  attributeChangedCallback() {
    if (this.isConnected && this.image) this.update();
  }
  play() { this.setAttribute('data-playing','on'); }
  pause() { this.setAttribute('data-playing','off'); }
  loadFrame(name) {
    if (!this.frames.has(name)) {
      const image = new Image();
      image.alt = '';
      image.decoding = 'async';
      image.src = frameURL(name);
      const ready = image.decode().then(() => image);
      ready.catch(() => this.frames.delete(name));
      this.frames.set(name,{image,ready});
    }
    return this.frames.get(name);
  }
  showFrame(image) {
    if (this.image === image) return;
    this.image.replaceWith(image);
    this.image = image;
  }
  update = () => {
    clearTimeout(this.timer);
    const revision = ++this.revision;
    const pose = poses[this.getAttribute('pose')] || poses.andar;
    this.showFrame(this.loadFrame(pose.frames[0]).image);
    if (preference.matches || this.dataset.playing === 'off') return;
    // Decode before timing; reuse the actual Image nodes even with no-store.
    const loaded = [...new Set(pose.frames)].map(name => this.loadFrame(name).ready);
    Promise.all(loaded).then(() => {
      if (revision !== this.revision || !this.isConnected) return;
      let frameIndex = 0;
      const advance = () => {
        this.showFrame(this.frames.get(pose.frames[frameIndex]).image);
        const delay = pose.durations[frameIndex];
        frameIndex++;
        if (frameIndex === pose.frames.length) {
          if (!this.hasAttribute('data-loop')) {
            this.timer = setTimeout(() => {
              this.showFrame(this.frames.get(pose.frames[0]).image);
            },delay);
            return;
          }
          frameIndex = 0;
        }
        this.timer = setTimeout(advance,delay);
      };
      advance();
    }).catch(() => {
      // Keep the first frame static if a decorative animation cannot load.
    });
  };
}
if (!customElements.get('vertice-gato')) customElements.define('vertice-gato',VerticeGato);

window.VerticeMascote = { poses, frameURL };
})();

/* Compatibility adapter: official poses, reduced motion and the existing guide API. */
class LexiCat extends HTMLElement {
  static observedAttributes=['data-pose'];
  connectedCallback(){
    this.setAttribute('role','img');this.setAttribute('aria-label','Lexi, mascote oficial do Vértice');
    if(!this.cat){this.cat=document.createElement('vertice-gato');this.cat.setAttribute('aria-hidden','true');this.cat.setAttribute('data-loop','');this.append(this.cat);}
    this.observer=new MutationObserver(()=>this.sync());this.observer.observe(document.body,{attributes:true,attributeFilter:['class']});this.sync();
  }
  disconnectedCallback(){this.observer?.disconnect();}
  attributeChangedCallback(){if(this.cat)this.sync();}
  sync(){
    const pose=({walk:'andar',point:'ler',wave:'dormir'})[this.dataset.pose]||'ler';
    if(this.cat.getAttribute('pose')!==pose)this.cat.setAttribute('pose',pose);
    const playing=document.body.classList.contains('motion-off')?'off':'on';
    if(this.cat.dataset.playing!==playing)this.cat.setAttribute('data-playing',playing);
  }
}
if(!customElements.get('lexi-cat'))customElements.define('lexi-cat',LexiCat);
