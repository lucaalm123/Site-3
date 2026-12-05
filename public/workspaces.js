'use strict';
// One append-only record per capability: independent tabs never overwrite a list.
// Public aliases may be used in links; capabilities stay browser-local/headers.
const BatchSpaces=(()=>{
 const prefix='vertice-batch-space:',legacy='vertice-batch-spaces',valid=id=>/^[a-f0-9]{32}$/.test(id||'');
 const random=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
 const validSpace=s=>s&&valid(s.id)&&valid(s.alias)&&typeof s.label==='string';
 const read=key=>{try{return JSON.parse(localStorage.getItem(key));}catch{return null;}};
 const put=s=>{if(validSpace(s)&&!validSpace(read(prefix+s.alias)))localStorage.setItem(prefix+s.alias,JSON.stringify(s));};
 // Keep the legacy key: an already-open old tab may still append to it.
 const old=read(legacy);if(Array.isArray(old))old.forEach(put);
 const records=()=>{const spaces=[];for(let i=0;i<localStorage.length;i++){const key=localStorage.key(i);if(key?.startsWith(prefix)){const s=read(key);if(validSpace(s))spaces.push(s);}}return spaces;};
 const all=()=>[...new Map(records().map(s=>[s.id,s])).values()];
 let active=localStorage.getItem('vertice-batch-session');if(!valid(active))active=random();
 const saveActive=()=>localStorage.setItem('vertice-batch-session',active);
 const add=id=>{const alias=random(),s={id,alias,label:'Lote '+(all().length+1)+' · '+alias.slice(0,6)};put(s);return {...s};};
 if(!all().some(s=>s.id===active))add(active);saveActive();
 return {active:()=>active,all,current:()=>({...all().find(s=>s.id===active)}),
  resolve:alias=>alias?read(prefix+alias)?.id:active,
  select:id=>{if(!all().some(s=>s.id===id))throw Error('Lote não encontrado neste navegador');active=id;saveActive();return active;},
  create:()=>{const item=add(random());active=item.id;saveActive();return item;}};
})();
