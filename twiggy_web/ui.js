const $=id=>document.getElementById(id);
const historyBox=$('history'), cart=$('cart'), tools=$('tools');
let session='', running=false, lastTool, small=()=>innerWidth<=800;
function node(parent,tag,text='',cls=''){
 const el=document.createElement(tag);el.className=cls;el.textContent=text;parent.append(el);return el;
}
function action(parent,title,cmd,cls=''){
 const b=node(parent,'button',title,cls);b.dataset.send=cmd;b.disabled=running;return b;
}
function showCart(event){
 cart.replaceChildren();
 const c=event.cart, q=event.quote, item=c.items?.[0];
 $('basket').textContent='Cart '+(item?.quantity||0)+' ↓';
 if(c.blocked){node(cart,'p',c.blocked,'warn');action(cart,'Clear','clear');return}
 if(item){
  node(cart,'p',item.name);const line=node(cart,'div','','row');
  action(line,'−',item.quantity>1?'quantity '+(item.quantity-1):'clear');
  node(line,'b',String(item.quantity));action(line,'+','quantity '+(item.quantity+1));
  action(line,'Remove','clear');
  const total=node(cart,'div','','row');node(total,'span','Total');node(total,'b','₹'+c.total_inr);
  if(q){
   const box=node(cart,'div','','review');
   node(box,'b',q.restaurant_id+' · '+q.eta_minutes+' min');
   node(box,'small','Demo location · '+q.delivery.lat+', '+q.delivery.lng);
   node(box,'p',event.second?'Above ₹2,000. Confirm once more.':'Review this simulated order.');
   action(box,event.second?'Confirm again':'Confirm ₹'+q.total_inr,event.second?'confirm again':'confirm','go');
   action(box,'Cancel','cancel');
  }else action(cart,'Review order','preview','go');
 }else node(cart,'p','Your cart is empty.','muted');
 if(event.order)action(cart,'Track latest order','status');
}
function receive(e){
 if(e.tool){
  if(e.state==='running'){
   if(!lastTool)tools.replaceChildren();
   const row=node(tools,'div');node(row,'span',e.tool);lastTool=node(row,'span','…');
   if(tools.children.length>7)tools.firstChild.remove();
   $('busy').textContent='Calling '+e.tool+'…';
  }else if(lastTool)lastTool.textContent=e.state==='done'?'✓':'failed';
 }
 if(e.problem)node(historyBox,'div',e.problem,'bot warn');
 if(e.answer){
  node(historyBox,'div',e.answer,'bot');
  if(e.choices.length){
   const f=e.filters, tags=node(historyBox,'div','','chips');
   const labels=[f.q, f.quantity>1&&('Qty '+f.quantity),f.diet!=='any'&&f.diet,f.max_total!=null&&'≤ ₹'+f.max_total,f.max_eta&&'≤ '+f.max_eta+' min',f.min_spice&&'Spice ≥ '+f.min_spice,...f.exclude.map(x=>'No '+x)];
   labels.filter(Boolean).forEach(s=>node(tags,'span',s));
   node(historyBox,'small',"Refine with ‘sirf dosa dikhao’, ‘no dairy’ or ‘under 350’. Use New search to reset.");
   e.choices.forEach((d,i)=>{
    const row=node(historyBox,'div','','dish'), col=node(row,'div');
    node(col,'b',d.name);node(col,'small',d.restaurant_name+' · '+d.eta_minutes+' min');
    node(col,'small','Allergens: '+(d.allergens.join(', ')||'none listed'));
    node(row,'span','₹'+d.subtotal_inr,'price');action(row,'Add +','add '+(i+1));
   });
  }
 }
 if(e.cart){
  showCart(e);
  if(!e.cart.blocked && !e.cart.items?.length)action(cart,'New search','new search');
 }
 historyBox.scrollTop=historyBox.scrollHeight;
}
async function post(path,body){
 const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Genie':'1','X-Session':session},body:JSON.stringify(body)});
 if(!r.ok)throw Error((await r.json()).detail||'Request failed');
 return r;
}
async function send(text){
 if(running||!text.trim())return;
 running=true;
 document.querySelectorAll('.dish button').forEach(b=>b.remove());
 document.querySelectorAll('[data-send],form button').forEach(b=>b.disabled=true);
 $('intro')?.remove();$('text').value='';$('busy').textContent='Working…';
 node(historyBox,'div',text,'me');historyBox.scrollTop=historyBox.scrollHeight;
 try{
  if(!session)session=(await (await post('/start',{})).json()).session;
  const r=await post('/chat',{text}), reader=r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer='';
  while(true){
   const {done,value}=await reader.read();if(done)break;
   buffer+=value;const lines=buffer.split('\n');buffer=lines.pop();
   lines.filter(Boolean).forEach(l=>receive(JSON.parse(l)));
  }
  if(small()&&/^(add |preview|confirm|quantity |checkout)/i.test(text))cart.scrollIntoView({behavior:'smooth'});
 }catch(err){node(historyBox,'div',String(err.message),'bot warn');historyBox.scrollTop=historyBox.scrollHeight}
 finally{
  running=false;$('busy').textContent='';
  document.querySelectorAll('[data-send],form button').forEach(b=>b.disabled=false);
  if(!small())$('text').focus();
 }
}
$('form').onsubmit=e=>{e.preventDefault();send($('text').value)};
document.addEventListener('click',e=>{if(e.target.dataset.send)send(e.target.dataset.send)});
$('basket').onclick=()=>cart.scrollIntoView({behavior:'smooth'});
fetch('/mode').then(r=>r.json()).then(m=>{$('mode').textContent=m.llm?'External LLM':'Local rules'});
