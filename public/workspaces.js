'use strict';
// Browser-local directory: aliases are safe in URLs, access capabilities are not.
const BatchSpaces=(()=>{
 const key='vertice-batch-spaces',valid=id=>/^[a-f0-9]{32}$/.test(id||'');
 const random=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
 let spaces=[];try{const value=JSON.parse(localStorage.getItem(key)||'[]');if(Array.isArray(value))spaces=value.filter(s=>valid(s.id)&&valid(s.alias)&&typeof s.label==='string');}catch{}
 let active=localStorage.getItem('vertice-batch-session');if(!valid(active))active=random();
 const save=()=>{localStorage.setItem(key,JSON.stringify(spaces));localStorage.setItem('vertice-batch-session',active);};
 if(!spaces.some(s=>s.id===active))spaces.push({id:active,alias:random(),label:'Lote '+(spaces.length+1)});save();
 return {active:()=>active,all:()=>spaces.map(s=>({...s})),current:()=>({...spaces.find(s=>s.id===active)}),
  resolve:alias=>alias?spaces.find(s=>s.alias===alias)?.id:active,
  select:id=>{if(!spaces.some(s=>s.id===id))throw Error('Lote não encontrado neste navegador');active=id;save();return active;},
  create:()=>{const item={id:random(),alias:random(),label:'Lote '+(spaces.length+1)};spaces.push(item);active=item.id;save();return {...item};}};
})();
