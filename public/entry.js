const entryError=document.querySelector('#entry-error');
const allowedViews=new Set(['overview','bases','minutas','monitor','config']);
const requestedView=new URLSearchParams(location.search).get('next');
const destination='/app#'+(allowedViews.has(requestedView)?requestedView:'overview');
let createdKey='';
if(matchMedia('(prefers-reduced-motion: reduce)').matches)document.body.classList.add('motion-off');
async function entryRequest(path,data){
  const response=await fetch('/api/workspace/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  const result=await response.json();if(!response.ok)throw Error(result.error||'Não foi possível continuar.');return result;
}
async function submit(form,action){
  entryError.textContent='';const button=form.querySelector('button');button.disabled=true;
  try{await action();}catch(error){entryError.textContent=error.message;}finally{button.disabled=false;}
}
document.querySelector('#create-form').addEventListener('submit',event=>{event.preventDefault();submit(event.currentTarget,async()=>{
  const result=await entryRequest('create',{company:document.querySelector('#company').value.trim()});createdKey=result.access_key;
  document.querySelector('#create-section').hidden=true;document.querySelector('#key-section').hidden=false;document.querySelector('#continue-link').href=destination;
  document.querySelector('#copy-key').focus();
});});
document.querySelector('#login-form').addEventListener('submit',event=>{event.preventDefault();submit(event.currentTarget,async()=>{
  await entryRequest('login',{access_key:document.querySelector('#access-key').value.trim()});location.replace(destination);
});});
document.querySelector('#copy-key').addEventListener('click',async()=>{
  try{await navigator.clipboard.writeText(createdKey);document.querySelector('#copy-feedback').textContent='Chave copiada. Guarde-a em um lugar privado.';}catch{document.querySelector('#copy-feedback').textContent='A cópia foi bloqueada. Use a opção de cópia manual abaixo.';}
});
document.querySelector('#manual-key').addEventListener('toggle',event=>{document.querySelector('#key-output').textContent=event.currentTarget.open?createdKey:'';});
