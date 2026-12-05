/* Original articulated Lexi illustration. No external assets or animation runtime. */
let catSequence=0;
class LexiCat extends HTMLElement{
  connectedCallback(){
    if(this.childElementCount)return;
    const id='lexi-'+(++catSequence);
    this.setAttribute('aria-hidden','true');
    this.innerHTML=`<svg viewBox="0 0 480 500" fill="none" xmlns="http://www.w3.org/2000/svg" role="presentation">
      <defs>
        <linearGradient id="${id}-fur" x1="160" y1="90" x2="350" y2="410" gradientUnits="userSpaceOnUse"><stop stop-color="#E9B16D"/><stop offset=".6" stop-color="#CF8546"/><stop offset="1" stop-color="#A65D36"/></linearGradient>
        <linearGradient id="${id}-light" x1="200" y1="240" x2="280" y2="420" gradientUnits="userSpaceOnUse"><stop stop-color="#FFF1D7"/><stop offset="1" stop-color="#E6C69D"/></linearGradient>
        <linearGradient id="${id}-ear" x1="140" y1="70" x2="180" y2="160" gradientUnits="userSpaceOnUse"><stop stop-color="#D18C78"/><stop offset="1" stop-color="#ECC4A3"/></linearGradient>
        <filter id="${id}-shadow" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="10"/></filter>
      </defs>
      <ellipse cx="247" cy="461" rx="115" ry="16" fill="#0F190E" opacity=".15" filter="url(#${id}-shadow)"/>
      <g class="cat-tail"><path d="M310 379C431 424 427 282 375 282C339 282 352 322 371 314" stroke="#A76539" stroke-width="38" stroke-linecap="round"/><path d="M310 375C421 416 419 288 376 290" stroke="#D19455" stroke-width="16" stroke-linecap="round"/></g>
      <g class="cat-body"><path d="M177 272C157 309 154 365 162 401C170 435 307 441 322 401C336 363 315 305 298 274Z" fill="url(#${id}-fur)"/>
        <ellipse cx="239" cy="354" rx="58" ry="72" fill="url(#${id}-light)"/>
        <g class="cat-leg cat-leg-left"><path d="M185 387C165 397 159 431 164 448C170 464 212 464 222 450C231 438 215 400 205 390" fill="url(#${id}-fur)"/><path d="M170 444L170 451M184 445L184 454M198 445L198 454" stroke="#9C613F" stroke-width="3" stroke-linecap="round"/></g>
        <g class="cat-leg cat-leg-right"><path d="M274 388C254 401 253 435 263 449C272 463 312 463 321 449C330 433 307 400 297 389" fill="url(#${id}-fur)"/><path d="M282 445L282 454M296 446L296 455M310 444L310 452" stroke="#9C613F" stroke-width="3" stroke-linecap="round"/></g>
        <g class="cat-paw cat-paw-left"><path d="M180 287C140 288 128 343 150 366C162 380 187 370 190 355L206 307" fill="url(#${id}-fur)"/><path d="M145 353L156 360M152 343L164 351" stroke="#A36842" stroke-width="3" stroke-linecap="round"/></g>
        <g class="cat-paper"><rect x="194" y="306" width="108" height="122" rx="9" transform="rotate(9 194 306)" fill="#1A241E" opacity=".16"/><rect x="188" y="299" width="108" height="122" rx="9" transform="rotate(9 188 299)" fill="#F9F7E9"/><path d="M206 323L270 333M203 338L254 346M201 353L260 362" stroke="#ACB8A0" stroke-width="4" stroke-linecap="round"/><circle cx="221" cy="389" r="13" fill="#D4FB53"/><path d="M215 389L220 394L229 384" stroke="#39452D" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>
        <g class="cat-paw cat-paw-right"><path d="M301 285C333 279 349 320 331 340C320 352 292 344 288 331C281 312 282 293 301 285Z" fill="url(#${id}-fur)"/><path d="M316 326L327 330M317 316L331 319" stroke="#A36842" stroke-width="3" stroke-linecap="round"/></g>
        <path d="M194 279Q238 307 282 279L274 306Q239 326 202 306Z" fill="#526548"/><path d="M235 302L246 316L252 300" fill="#D4FB53"/>
      </g>
      <g class="cat-head"><g class="cat-head-bob">
        <path d="M141 166C117 126 123 56 141 58C167 59 198 99 204 119L287 121C303 100 335 65 351 72C367 80 363 145 343 177Z" fill="url(#${id}-fur)"/>
        <path d="M146 130L141 83Q170 95 181 129Z" fill="url(#${id}-ear)"/><path d="M313 132Q331 103 345 96L342 151Z" fill="url(#${id}-ear)"/>
        <path d="M137 156C156 112 211 106 248 114C297 109 348 139 355 185C367 248 316 288 248 293C176 298 116 259 124 205C125 183 131 169 137 156Z" fill="url(#${id}-fur)"/>
        <path d="M228 119L241 153L254 119M190 126L206 148M281 127L267 149" stroke="#AB683B" stroke-width="8" stroke-linecap="round"/>
        <path d="M138 230L162 234M136 213L157 221M327 227L350 222M326 210L350 202" stroke="#A9683B" stroke-width="7" stroke-linecap="round"/>
        <g class="cat-eyes"><ellipse cx="196" cy="199" rx="28" ry="31" fill="#FFF7DD"/><ellipse cx="286" cy="199" rx="28" ry="31" fill="#FFF7DD"/>
          <g class="cat-pupils"><ellipse cx="202" cy="201" rx="17" ry="23" fill="#849A52"/><ellipse cx="280" cy="201" rx="17" ry="23" fill="#849A52"/><ellipse cx="205" cy="202" rx="8" ry="20" fill="#263225"/><ellipse cx="277" cy="202" rx="8" ry="20" fill="#263225"/><circle cx="211" cy="191" r="5" fill="#FFF"/><circle cx="283" cy="191" r="5" fill="#FFF"/></g>
        </g>
        <path d="M167 166Q188 153 209 166M272 165Q293 152 309 168" stroke="#7F4C33" stroke-width="5" stroke-linecap="round"/>
        <ellipse cx="218" cy="250" rx="34" ry="25" fill="#F5E1BD"/><ellipse cx="267" cy="250" rx="34" ry="25" fill="#F5E1BD"/>
        <path d="M231 235Q242 228 253 235L244 245Q240 247 237 242Z" fill="#8D5B51"/><path d="M242 246L242 256M242 256Q233 266 223 258M242 256Q253 266 263 256" stroke="#81573E" stroke-width="3" stroke-linecap="round"/>
        <path d="M189 244L147 237M190 254L143 258M290 244L333 235M291 254L339 255" stroke="#754F35" stroke-width="2" stroke-linecap="round"/>
      </g></g>
    </svg>`;
  }
}
customElements.define('lexi-cat',LexiCat);
