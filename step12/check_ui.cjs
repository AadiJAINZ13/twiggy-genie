// Minimal DOM harness: checks bindings and rendering logic without a browser.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'index.html'),'utf8');
class Element {
 constructor(){this.children=[];this.dataset={};this.hidden=false;this.value='';this.disabled=false;this._text='';}
 append(e){this.children.push(e)}
 replaceChildren(){this.children=[];this._text=''}
 set textContent(v){this._text=String(v);this.children=[]}
 get firstChild(){return this.children[0]}
 get textContent(){return this._text+this.children.map(c=>c.textContent).join(' ')}
 remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this)}
 focus(){} scrollIntoView(){} addEventListener(){}
}
const elements=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],new Element()]));
elements.history.innerHTML='initial static intro';
const allergens=['egg','peanut','dairy','gluten','soy','tree_nut','shellfish'].map(value=>Object.assign(new Element(),{value,checked:false}));
const document={getElementById:id=>elements[id],createElement:()=>new Element(),addEventListener(){},
 querySelectorAll:q=>q.includes('name=allergen')?allergens.filter(e=>!q.includes(':checked')||e.checked):[]};
const profile={city:'Pune',diet:'veg',budget:299,allergens:['peanut']};
const calls=[];
const fetch=async (url,opts={})=>{
 calls.push({url,opts});
 if(url==='/mode')return new Response(JSON.stringify({llm:true}));
 if(url==='/account/login')return new Response(JSON.stringify({session:'session-test',user:{profile},cart:{items:[],total_inr:0}}));
 if(url==='/chat')return new Response([
 {tool:'search_dishes',state:'running'},{tool:'search_dishes',state:'done'},
 {answer:'Found 1',choices:[{name:'<script>Dish</script>',restaurant_name:'Test restaurant',eta_minutes:20,allergens:[],subtotal_inr:272}],filters:{diet:'veg',quantity:1,max_total:299,max_eta:30,min_spice:4,exclude:['peanut']}},
 {cart:{items:[],total_inr:0}}].map(x=>JSON.stringify(x)).join('\n')+'\n');
 throw Error('Unexpected '+url);
};
const context=vm.createContext({document,fetch,innerWidth:1200,TextDecoderStream,console,assert,calls,profile});
const source=fs.readFileSync(path.join(__dirname,'ui.js'),'utf8');
(async()=>{
 await vm.runInContext(source+`
(async()=>{
 $('username').value='test';$('password').value='example-test-only';
 await $('signIn').onclick();
 assert.equal(session,'session-test');
 assert.equal($('password').value,'');
 assert.equal($('chatMain').hidden,false);
 assert.match($('profileSummary').textContent,/Pune.*299.*peanut/);
 await send('spicy veg under 300');
 assert.equal($('toolCount').textContent,'1');
 assert.match(tools.textContent,/search_dishes.*Done/);
 assert.match(historyBox.textContent,/<script>Dish<\\/script>/);
 assert.equal(calls.find(x=>x.url==='/chat').opts.headers['X-Session'],'session-test');
 showCart({cart:{items:[{name:'Dosa',quantity:1}],total_inr:272},quote:{total_inr:272,eta_minutes:20,restaurant_id:'R001',delivery:{lat:18.52,lng:73.85}}});
 assert.match(cart.textContent,/Confirm ₹272/);
 assert.equal($('cartCount').textContent,'1');
 showCart({cart:{items:[],total_inr:0},order:'test-receipt'});
 assert.match(cart.textContent,/test-receipt.*Track order/);
 $('profileToggle').onclick();$('city').value='Delhi';$('closeProfile').onclick();$('profileToggle').onclick();
 assert.equal($('city').value,'Pune');
})()`,context);
 console.log('UI_RENDER_CHECK_OK');
})().catch(e=>{console.error(e);process.exitCode=1});
