/* FIX28Q: approved user-first navigation + local keşif draft workflow.
   All navigation reuses original .nav-item nodes and their app handlers.
   Authoritative discovery records are NEVER modified by this UI.
   Menu IA 2026-12-11: single nav source (this file). */
(function(){'use strict';
const $=q=>document.querySelector(q);const $$=q=>[...document.querySelectorAll(q)];
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const OPS_TAB_LABELS=[
 ['Parasal İcmal','money'],
 ['Malzeme İcmal','material'],
 ['Verilen Malzeme Detayı','given'],
 ['Tüketim Detayı','consumption'],
 ['Keşif','discovery']
];
const WORK_VIEW_CODE={opsBakim:'B',opsKet:'K',opsLed:'L',opsTesis:'T'};
const OPS_VIEWS=new Set(Object.keys(WORK_VIEW_CODE));
/** Prefer app-bound originals. Virtual tab buttons also carry data-view and must never be clicked for view switch (recursion + no loadWorkOperations). */
function navNode(key){
 return $(`.nav-item.q28-menu-original[data-view="${key}"]`)
  || $(`#q28-nav-stash .nav-item[data-view="${key}"]`)
  || $(`.nav-item[data-view="${key}"]:not(.q28-virtual)`);
}
function navTo(key){
 const n=navNode(key);
 if(n){n.click();return;}
 if(key==='dashboard'){ $$('.view').forEach(v=>v.classList.remove('active'));$('#dashboardView')?.classList.add('active');try{window.loadDashboardView?.()}catch(e){console.warn(e)}}
}
function openOpsReportTab(view,tab){
 navTo(view);
 const apply=()=>{
  const code=WORK_VIEW_CODE[view];
  const sec=code?document.querySelector(`.work-operations-view[data-work-code="${code}"]`):null;
  if(!sec||!sec.classList.contains('active'))return;
  const btn=sec.querySelector(`[data-report-tab="${tab}"]`);
  if(btn&&!btn.hidden)btn.click();
 };
 setTimeout(apply,40);setTimeout(apply,200);setTimeout(apply,600);
}
const actions={
  import:()=>{navTo('data-center');setTimeout(()=>$('.dc-tab[data-dc-tab="dataPrep"]')?.click(),100)},
  new:()=>{navTo('kesif');setTimeout(()=>showDraft('NEW'),30)},
  revision:()=>{navTo('kesif');setTimeout(()=>{document.querySelector('#q28-draft-list')?.scrollIntoView({block:'start',behavior:'smooth'});showDraft('REVISION')},50)},
  files:()=>navTo('formLibrary'),
  history:()=>{navTo('decision');document.querySelector('#recordsViewBtn')?.click()},
  reports:()=>openDataCenterTab('reports'),
  users:()=>{
   if(typeof window.showDataCenter==='function'){window.showDataCenter({forUsers:true});return}
   openDataCenterTab('users');
  },
};
function openDataCenterTab(name){
 if(name==='users'&&typeof window.showDataCenter==='function'){window.showDataCenter({forUsers:true});return}
 const link=document.querySelector('.nav-item[data-view="data-center"]');
 if(link){
  if(link.closest('[data-nav-gate]')?.hidden){try{window.toast?.('Bu menü sizin için kapalı. Yönetici görünürlük ataması gerekir.','warn',6500)}catch(_){ }return}
  link.dispatchEvent(new MouseEvent('click',{bubbles:false,cancelable:true}));
 }else navTo('data-center');
 const tab=document.querySelector('.dc-tab[data-dc-tab="'+name+'"]');
 if(tab)tab.click();
}
function mk(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n}
function item(label,action,view,tab){
 const b=mk('button','nav-item nav-item-child q28-virtual',label);b.type='button';
 // Keep data-view for pins/tests, but navTo ignores .q28-virtual so originals drive loadWorkOperations.
 if(view)b.dataset.view=view;
 if(tab)b.dataset.reportTab=tab;
 b.addEventListener('click',()=>{
  if(view&&tab){openOpsReportTab(view,tab);return}
  if(view){navTo(view);return}
  actions[action]?.();
 });
 return b;
}
function opsEntries(view){return OPS_TAB_LABELS.map(([label,tab])=>[label,view,null,tab])}
function menu(){const nav=$('.sidebar-nav');if(!nav||nav.dataset.fix28q)return;
 const orig={};$$('.sidebar-nav .nav-item[data-view], .sidebar-bottom .nav-item[data-view]').forEach(n=>{orig[n.dataset.view]=n;n.classList.add('q28-menu-original')});
 // Keep literal ['Kesin Kayıt','finalRecord'] for hydrate nav regression tests.
 const groups=[
  {name:'Ana Sayfa',entries:[['Genel Bakış','dashboard']]},
  {name:'Rezervasyon kontrol',entries:[['Talep Kontrol','decision'],['Kesin Kayıt','finalRecord'],['Kontrol Geçmişi',null,'history']],open:true},
  {name:'Ket',entries:opsEntries('opsKet')},
  {name:'Bakım',entries:opsEntries('opsBakim')},
  {name:'Tesis',entries:[...opsEntries('opsTesis'),['Tesis Kontrol Geçmişi','tesisHistory']]},
  {name:'Led',entries:opsEntries('opsLed')},
  {name:'Keşif Yönetimi',entries:[['Keşifler ve Taslaklar','kesif']]},
  {name:'SAP Verileri',entries:[['Stok Bilgileri','stocks'],['Stok Hareketleri','movements'],['Teminat','guarantee']]},
  {name:'Veri Merkezi',gate:'dataCenter',entries:[['Veri Merkezi','data-center'],['Excel Formları','formLibrary'],['Yönetim Raporları',null,'reports']]},
  {name:'Yönetim',gate:'management',entries:[['Kullanıcılar ve Yetkiler',null,'users']]},
  {name:'Ayarlar',entries:[['Ayarlar','settings']]},
  {name:'Yardım',entries:[['Kullanım Kılavuzu','help'],['Teknik Referanslar','techRefs']]}
 ];
 nav.replaceChildren();nav.dataset.fix28q='1';const star=mk('div','q28-fav-area');const favTitle=mk('div','q28-fav-title','★ Sık Kullanılanlar');star.appendChild(favTitle);const favList=mk('div','q28-fav-list');star.appendChild(favList);nav.appendChild(star);
 const seen=new Set();const all=[];
 for(const group of groups){
  const det=mk('details','q28-group');det.open=!!group.open;
  if(group.gate)det.dataset.navGate=group.gate;
  const h=mk('summary','q28-group-title',group.name);det.appendChild(h);
  const wrap=mk('div','q28-group-items');
  for(const entry of group.entries){
   const [name,key,action,tab]=entry;
   let node=null;
   if(key&&!tab&&!seen.has(key)&&orig[key]){
    seen.add(key);node=orig[key];
    const txt=node.querySelector('span:last-child');if(txt)txt.textContent=name;
   }else{
    node=item(name,action,key,tab);
   }
   node.classList.add('q28-nav-entry');
   const slot=mk('div','q28-nav-row');
   slot.dataset.menuKey=tab?`${key}:${tab}`:(key||action||name);
   slot.appendChild(node);
   const fav=mk('button','q28-pin','☆');fav.type='button';fav.title=name+' ekranını sabitle';fav.setAttribute('aria-label',fav.title);
   fav.addEventListener('click',()=>{const pins=getPins();const k=slot.dataset.menuKey;setPins(pins.includes(k)?pins.filter(x=>x!==k):[...pins,k]);refreshFav()});
   slot.appendChild(fav);wrap.appendChild(slot);all.push({name,key:slot.dataset.menuKey,node,gate:group.gate||''});
  }
  det.appendChild(wrap);nav.appendChild(det);
 }
 // Ops groups only expose report-tab virtuals; originals would be detached by replaceChildren and
 // navTo would hit those virtuals → no initNav/loadWorkOperations. Stash unused originals (hidden)
 // so programmatic navTo still fires app.js handlers. sidebar-bottom leftovers stay hidden in place.
 let stash=$('#q28-nav-stash');
 if(!stash){stash=mk('div');stash.id='q28-nav-stash';stash.hidden=true;stash.setAttribute('aria-hidden','true');document.body.appendChild(stash)}
 Object.entries(orig).forEach(([k,n])=>{
  if(seen.has(k))return;
  if(n.closest?.('.sidebar-bottom')){n.hidden=true;return}
  if(OPS_VIEWS.has(k)||!n.isConnected){stash.appendChild(n);return}
  if(n.isConnected)n.hidden=true;
 });
 function animateClose(other){
  if(!other.open||other.dataset.q28Closing==='1')return;
  const panel=other.querySelector('.q28-group-items');other.dataset.q28Closing='1';other.classList.add('q28-collapsing');
  const finish=()=>{other.open=false;delete other.dataset.q28Closing;other.classList.remove('q28-collapsing')};
  if(panel&&typeof panel.animate==='function'&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches){
   const h=panel.scrollHeight;const running=panel.animate([{maxHeight:h+'px',opacity:1,transform:'translateY(0)'},{maxHeight:'0px',opacity:0,transform:'translateY(-8px)'}],{duration:230,easing:'ease-in-out'});
   running.onfinish=finish;running.oncancel=finish;
  } else finish();
 }
 const menus=[...nav.querySelectorAll('details.q28-group')];
 menus.forEach(det=>{det.addEventListener('toggle',()=>{if(det.open)menus.forEach(other=>{if(other!==det)animateClose(other)})});det.querySelector('summary')?.addEventListener('click',()=>{if(!det.open)menus.forEach(other=>{if(other!==det)animateClose(other)})})});
 nav.addEventListener('click',e=>{if(!e.target.closest('.q28-nav-entry,.q28-fav-link'))return;const target=e.target.closest('details.q28-group');if(target)menus.forEach(other=>{if(other!==target)animateClose(other)})});
 function getPins(){try{const p=JSON.parse(localStorage.getItem('tk_fix28q_menu_pins')||'[]');return Array.isArray(p)?p:[]}catch(_){return []}}
 function setPins(v){try{localStorage.setItem('tk_fix28q_menu_pins',JSON.stringify(v))}catch(_){}}
 function refreshFav(){
  favList.replaceChildren();const pins=getPins();
  for(const a of all){
   const gateEl=a.node.closest('[data-nav-gate]');
   if(gateEl&&gateEl.hidden){const pin=a.node.parentElement?.querySelector('.q28-pin');if(pin){pin.textContent='☆';pin.setAttribute('aria-pressed','false')}continue}
   const chosen=pins.includes(a.key);const pin=a.node.parentElement.querySelector('.q28-pin');
   if(pin){pin.textContent=chosen?'★':'☆';pin.setAttribute('aria-pressed',String(chosen))}
   if(!chosen)continue;const shortcut=mk('button','q28-fav-link',a.name);shortcut.type='button';shortcut.addEventListener('click',()=>a.node.click());favList.appendChild(shortcut);
  }
  star.hidden=!favList.children.length;
 }
 // Retire pin IDs that used to point to duplicate sidebar actions.
 // Do not silently change an old pin into a different destination.
 const uniqueKeys=new Set(all.map(x=>x.key));
 const validPins=getPins().filter(k=>uniqueKeys.has(k));
 if(validPins.length!==getPins().length)setPins(validPins);
 refreshFav();const current=nav.querySelector('.nav-item.active');
 if(current){menus.forEach(group=>{group.open=group.contains(current)})}
 const ver=$('.sidebar-version');if(ver)ver.textContent='Talep Kontrol';
 window.FIX28QMenu.refreshFav=refreshFav;
 syncNavGates();
}
function gateAllowed(ctx,gate){
 if(!gate)return true;
 if(ctx&&(ctx.aktifAdminAllowed===true||ctx.hermesAdminAllowed===true))return true;
 const r=ctx?.responsibility||{};
 const role=String(r.role||'').toUpperCase();
 const admin=role==='ADMIN'||role==='ADMINISTRATOR';
 if(gate==='dataCenter'){
  if(typeof ctx?.navDataCenter==='boolean')return ctx.navDataCenter;
  if(typeof r.navDataCenter==='boolean')return r.navDataCenter;
  return admin;
 }
 if(gate==='management'){
  if(typeof ctx?.navManagement==='boolean')return ctx.navManagement;
  if(typeof r.navManagement==='boolean')return r.navManagement;
  return admin;
 }
 return true;
}
function syncNavGates(ctx){
 const context=ctx||window.state?.meta?.userContext||null;
 $$('.sidebar-nav details.q28-group[data-nav-gate]').forEach(det=>{
  const allow=gateAllowed(context,det.dataset.navGate);
  det.hidden=!allow;
  if(!allow&&det.open)det.open=false;
 });
 try{window.FIX28QMenu?.refreshFav?.()}catch(_){ }
}
function showDraft(operation='NEW'){
 const modal=$('#q28-draft-modal');if(!modal)return;modal.hidden=false;$('#q28-draft-title').textContent=operation==='REVISION'?'Keşif Revizyon Taslağı':'Yeni Keşif Taslağı';$('#q28-operation').value=operation;$('#q28-reason-field').hidden=operation!=='REVISION';$('#q28-status').textContent='Bu form yalnız yerel taslak oluşturur. Merkezi keşif ve onaylı sürüm değişmez.';modal.querySelector('input')?.focus();
}
async function drafts(){const list=$('#q28-draft-list');if(!list)return;try{const r=await fetch('/api/kesif-drafts',{cache:'no-store'});const x=await r.json();if(!r.ok||!x.ok)throw Error(x.error||'Liste okunamadı');const items=x.items||[];list.innerHTML=items.length?items.slice(0,20).map(v=>`<tr><td>${esc(v.id)}</td><td>${esc(v.workType)}</td><td>${esc(v.depot)}</td><td>${esc(v.materialCode||v.tedasCode)}</td><td>${esc(v.quantity)} ${esc(v.unit||'')}</td><td>Yerel taslak</td></tr>`).join(''):'<tr><td colspan="6">Henüz yerel keşif taslağı yok.</td></tr>'}catch(e){list.innerHTML='<tr><td colspan="6">Taslaklar yüklenemedi: '+esc(e.message)+'</td></tr>'}}
function discoveries(){const view=$('#kesifView');if(!view||$('#q28-discovery-actions'))return;
 const top=view.querySelector('.kesif-head-actions')||view.querySelector('.kesif-head');if(!top)return;
 const bar=mk('div','q28-discovery-actions');bar.id='q28-discovery-actions';bar.innerHTML='<button type="button" data-q28-new>+ Yeni Keşif</button><button type="button" data-q28-import>Excel’den İçe Aktar</button><button type="button" data-q28-revision>Keşfi Revize Et</button><button type="button" data-q28-show>Yerel Taslaklar</button>';
 top.parentElement.insertBefore(bar,top.nextSibling);
 const pane=mk('section','q28-draft-panel');pane.id='q28-draft-pane';pane.innerHTML='<div class="q28-draft-head"><h3>Keşif Taslakları</h3><span>LOCAL · Onaylı keşif değildir</span></div><div class="q28-draft-scroll"><table><thead><tr><th>Taslak ID</th><th>İş Türü</th><th>Depo</th><th>Malzeme/Poz</th><th>Miktar</th><th>Durum</th></tr></thead><tbody id="q28-draft-list"><tr><td colspan="6">Yükleniyor…</td></tr></tbody></table></div>';
 view.appendChild(pane);
 const modal=mk('div','q28-modal-backdrop');modal.id='q28-draft-modal';modal.hidden=true;modal.innerHTML=`<form id="q28-draft-form" class="q28-modal"><header><h3 id="q28-draft-title">Yeni Keşif Taslağı</h3><button type="button" id="q28-close" aria-label="Kapat">×</button></header><p id="q28-status">Yerel taslak</p><input type="hidden" id="q28-operation" name="operation" value="NEW"/><div class="q28-form-grid">
 <label>İş Türü<select name="workType" required><option value="TESIS">TESİS</option><option value="BAKIM">BAKIM</option><option value="KET">KET</option><option value="LED">LED</option></select></label>
 <label>Depo Kodu<input name="depot" required maxlength="30" placeholder="B202" /></label>
 <label>Üretim Yeri<input name="plant" maxlength="20" placeholder="ÜY" /></label>
 <label>Proje Adı (TESİS)<input name="projectName" maxlength="200" placeholder="Proje adını yazın" /></label><label>Proje ID (varsa)<input name="projectId" maxlength="100" placeholder="Boşsa proje adına göre otomatik" /></label>
 <label>SAP Malzeme Kodu<input name="materialCode" maxlength="40" placeholder="5100..." /></label>
 <label>TEDAŞ Pozu<input name="tedasCode" maxlength="80" placeholder="85.105..." /></label>
 <label>Miktar<input name="quantity" required inputmode="decimal" placeholder="0,000" /></label>
 <label>Ölçü<input name="unit" maxlength="25" placeholder="Ad / m / kg" /></label>
 </div><label id="q28-reason-field" hidden>Revizyon açıklaması<textarea name="reason" rows="3" maxlength="500" placeholder="Revizyon gerekçesi"></textarea></label><label>Kaynak kayıt / belge ID (varsa)<input name="sourceRecordId" maxlength="100" /></label>
 <footer><button type="button" id="q28-cancel">Vazgeç</button><button type="submit" id="q28-save">Yalnız Yerel Taslak Kaydet</button></footer></form>`;
 document.body.appendChild(modal);
 bar.querySelector('[data-q28-new]').onclick=()=>showDraft('NEW');bar.querySelector('[data-q28-revision]').onclick=()=>showDraft('REVISION');bar.querySelector('[data-q28-import]').onclick=actions.import;bar.querySelector('[data-q28-show]').onclick=()=>{pane.scrollIntoView({block:'start',behavior:'smooth'});drafts()};
 $('#q28-close').onclick=$('#q28-cancel').onclick=()=>modal.hidden=true;
 modal.addEventListener('click',e=>{if(e.target===modal)modal.hidden=true});
 $('#q28-draft-form').addEventListener('submit',async e=>{e.preventDefault();const f=e.currentTarget;const btn=$('#q28-save');const data=Object.fromEntries(new FormData(f).entries());data.operation=$('#q28-operation').value;btn.disabled=true;try{const response=await fetch('/api/kesif-drafts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}),body=await response.json();if(!response.ok||!body.ok)throw Error(body.error||'Taslak kaydedilemedi');modal.hidden=true;f.reset();await drafts();pane.scrollIntoView({behavior:'smooth',block:'start'})}catch(err){$('#q28-status').textContent='Hata: '+err.message}finally{btn.disabled=false}});
 drafts();
}
function trimNoise(){document.querySelectorAll('.o28-panel-title small').forEach(x=>{if(/Fark Listesi bu tabloya birleştirildi/i.test(x.textContent||''))x.remove()});}
function init(){menu();discoveries();trimNoise();new MutationObserver(trimNoise).observe(document.body,{childList:true,subtree:true})}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
window.FIX28QMenu={showDraft,drafts,syncNavGates,gateAllowed,openOpsReportTab,navTo,navNode};
})();
