const $=id=>document.getElementById(id);
const historyBox=$('history'), cart=$('cart'), tools=$('tools');
let session='', running=false, lastTool, toolCount=0, small=()=>innerWidth<=850;
function node(parent,tag,text='',cls=''){
 const el=document.createElement(tag);el.className=cls;el.textContent=text;parent.append(el);return el;
}
function action(parent,title,cmd,cls=''){
 const b=node(parent,'button',title,cls);b.type='button';b.dataset.send=cmd;b.disabled=running;return b;
}
function showCart(event){
 cart.replaceChildren();
 const c=event.cart, q=event.quote, item=c.items?.[0];
 const count=c.items?.reduce((total,line)=>total+line.quantity,0)||0;
 $('cartCount').textContent=String(count);
 $('basket').textContent='Cart '+count+' ↓';
 if(c.blocked){node(cart,'p',c.blocked,'warn');action(cart,'Clear','clear');return}
 if(item){
  node(cart,'p',item.name,'cart-name');const line=node(cart,'div','','row');
  action(line,'−',item.quantity>1?'quantity '+(item.quantity-1):'clear');
  node(line,'b',String(item.quantity));action(line,'+','quantity '+(item.quantity+1));
  action(line,'Remove','clear');
  const total=node(cart,'div','','row cart-total');node(total,'span','Total');node(total,'b','₹'+c.total_inr);
  if(q){
   const box=node(cart,'div','','review');
   node(box,'b','Review · '+q.eta_minutes+' min');node(box,'small','Restaurant '+q.restaurant_id);node(box,'p','Total ₹'+q.total_inr);
   node(box,'small','City center · '+q.delivery.lat+', '+q.delivery.lng);
   node(box,'p',event.second?'Above ₹2,000. Confirm once more.':'Review this simulated order.');
   action(box,event.second?'Confirm again':'Confirm ₹'+q.total_inr,event.second?'confirm again':'confirm','go');
   action(box,'Cancel','cancel');
  }else action(cart,'Review order','preview','go');
 }else {const empty=node(cart,'div','','empty-cart');node(empty,'b','Your cart is empty');node(empty,'small','Choose a meal to start an order.')}
 if(event.order){const receipt=node(cart,'div','','receipt');node(receipt,'b','Latest simulated order');node(receipt,'small',event.order);action(receipt,'Track order','status');}
}
function receive(e){
 if(e.tool){
  if(e.state==='running'){
   if(!lastTool)tools.replaceChildren();
   const row=node(tools,'div');node(row,'span',e.tool);lastTool=node(row,'span','Running','tool-state');$('toolCount').textContent=String(++toolCount);
   if(tools.children.length>7)tools.firstChild.remove();
   $('busy').textContent='Calling '+e.tool+'…';
  }else if(lastTool){lastTool.textContent=e.state==='done'?'Done ✓':'Failed';lastTool.className='tool-state '+(e.state==='done'?'done':'failed');}
 }
 if(e.problem)node(historyBox,'div',e.problem,'bot warn');
 if(e.answer){
  node(historyBox,'div',e.answer,'bot');
  if(e.choices.length){
   const f=e.filters, tags=node(historyBox,'div','','chips');
   const labels=[f.q,f.cuisine,f.restaurant_q, f.quantity>1&&('Qty '+f.quantity),f.diet!=='any'&&f.diet,f.max_total!=null&&'≤ ₹'+f.max_total,f.max_eta&&'≤ '+f.max_eta+' min',f.min_spice&&'Spice ≥ '+f.min_spice,...f.exclude.map(x=>'No '+x)];
   labels.filter(Boolean).forEach(s=>node(tags,'span',s));
   node(historyBox,'small',"Refine with ‘sirf dosa dikhao’, ‘no dairy’ or ‘under 350’. Use New search to reset.");
   const results=node(historyBox,'div','','results');
   e.choices.forEach((d,i)=>{
    const row=node(results,'div','','dish'), col=node(row,'div');
    node(col,'b',d.name);node(col,'small',d.restaurant_name+' · '+d.eta_minutes+' min');
    node(col,'small','Allergens: '+(d.allergens.join(', ')||'none listed'));
    const bottom=node(row,'div','','dish-bottom');node(bottom,'span','₹'+d.subtotal_inr,'price');action(bottom,'Add +','add '+(i+1));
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
 if(!r.ok){const body=await r.json().catch(()=>({}));throw Error(r.status===401?'Session expired or credentials invalid. Sign in again.':(typeof body.detail==='string'?body.detail:'Request failed'));}
 return r;
}
async function send(text){
 if(running||!session||!text.trim())return;
 running=true;
 lastTool=null;toolCount=0;$('toolCount').textContent='0';tools.textContent='Waiting for tool call…';
 document.querySelectorAll('.dish button').forEach(b=>b.remove());
 document.querySelectorAll('[data-send],form button').forEach(b=>b.disabled=true);
 $('intro')?.remove();$('text').value='';$('busy').textContent='Working…';
 node(historyBox,'div',text,'me');historyBox.scrollTop=historyBox.scrollHeight;
 try{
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
fetch('/mode').then(r=>{if(!r.ok)throw Error('Unavailable');return r.json()}).then(m=>{$('mode').textContent=m.llm?'External LLM':'Local rules'}).catch(()=>{$('mode').textContent='Mode unavailable'});

let accountBusy=false, registration=false, savedProfile=null;
const initialIntro=historyBox.innerHTML;
function profileData(){
 const budget=$('budget').value;
 return {city:$('city').value,diet:$('diet').value,budget:budget===''?null:Number(budget),
 allergens:Array.from(document.querySelectorAll('input[name=allergen]:checked'),el=>el.value)};
}
function fillProfile(p){
 savedProfile=p;
 $('city').value=p.city;$('diet').value=p.diet;$('budget').value=p.budget??'';
 document.querySelectorAll('input[name=allergen]').forEach(el=>el.checked=p.allergens.includes(el.value));
 $('profileLabel').textContent=p.city+' · '+p.diet;
 const summary=$('profileSummary');summary.replaceChildren();
 [p.city,p.diet,p.budget!=null?'Budget ≤ ₹'+p.budget:'No saved budget',...p.allergens.map(a=>'Exclude '+a.replace('_',' '))].forEach(x=>node(summary,'span',x));
}
async function accountCall(fn){
 if(accountBusy||running)return;
 accountBusy=true;
 $('accountError').textContent='';
 const buttons=Array.from(document.querySelectorAll('#accountPanel button,#logout,#profileToggle'));
 buttons.forEach(b=>b.disabled=true);
 try{await fn()}catch(err){$('accountError').textContent=String(err.message);if($('accountPanel').hidden)node(historyBox,'div',String(err.message),'bot warn')}
 finally{accountBusy=false;buttons.forEach(b=>b.disabled=false)}
}
$('register').onclick=()=>accountCall(async()=>{
 if(!registration){
  registration=true;$('profileFields').hidden=false;$('accountTitle').textContent='Create your account';
  $('register').textContent='Save new account';$('password').autocomplete='new-password';return;
 }
 const password=$('password').value;
 if(password.length<12)throw Error('Use at least 12 characters for the password.');
 await post('/account/register',{username:$('username').value,password,profile:profileData()});
 $('password').value='';registration=false;$('profileFields').hidden=true;
 $('accountTitle').textContent='Account created. Sign in';$('register').textContent='Create account';
 $('password').autocomplete='current-password';
});
$('signIn').onclick=()=>accountCall(async()=>{
 const password=$('password').value;$('password').value='';
 const data=await (await post('/account/login',{username:$('username').value,password})).json();
 session=data.session;fillProfile(data.user.profile);$('accountPanel').hidden=true;$('chatMain').hidden=false;
 $('profileToggle').hidden=false;$('logout').hidden=false;$('basket').hidden=false;
 historyBox.innerHTML=initialIntro;
 if(data.cart.blocked||data.cart.items?.length)node(historyBox,'div','Saved cart recovered. Clear it before a fresh search, then select again.','bot');
 showCart({cart:data.cart});
 if(data.cart.items?.length){cart.replaceChildren();node(cart,'p','Saved cart · ₹'+data.cart.total_inr);action(cart,'Clear saved cart','clear')}
});
$('profileToggle').onclick=()=>{
 if(accountBusy||running)return;
 if(savedProfile)fillProfile(savedProfile);
 $('accountPanel').hidden=false;$('chatMain').hidden=true;$('accountTitle').textContent='Saved preferences';
 for(const id of ['credentials','signIn','register'])$(id).hidden=true;
 for(const id of ['profileFields','saveProfile','closeProfile'])$(id).hidden=false;
};
$('closeProfile').onclick=()=>{$('accountPanel').hidden=true;$('chatMain').hidden=false};
$('saveProfile').onclick=()=>accountCall(async()=>{
 const p=await (await post('/account/profile',profileData())).json();fillProfile(p);
 historyBox.innerHTML=initialIntro;tools.textContent='Tool calls will appear here.';lastTool=null;toolCount=0;$('toolCount').textContent='0';showCart({cart:{items:[],total_inr:0}});
 $('accountPanel').hidden=true;$('chatMain').hidden=false;
});
$('logout').onclick=()=>accountCall(async()=>{await post('/account/logout',{});location.reload()});

for(const id of ['username','password'])$(id).addEventListener('keydown',event=>{
 if(event.key==='Enter'){event.preventDefault();$(registration?'register':'signIn').click()}
});
