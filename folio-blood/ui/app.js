const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)]
const home=$('#home'),reader=$('#reader'),dlg=$('dialog')
const esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const bytes=s=>Uint8Array.fromBase64?Uint8Array.fromBase64(s):Uint8Array.from(atob(s),c=>c.charCodeAt(0))
const moduleURL=s=>URL.createObjectURL(new Blob([bytes(s)],{type:'text/javascript'}))
const button=(id,i,title,cls='ico')=>'<button class="'+cls+'" data-do="'+id+'" title="'+esc(title)+'" aria-label="'+esc(title)+'">'+icon(i)+'</button>'
const tabs=(name,labels,value)=>'<div class="tabs">'+labels.map((l,i)=>'<button data-do="'+name+':'+i+'" class="'+(value===i?'chosen':'')+'">'+l+'</button>').join('')+'</div>'
const options=(labels,v)=>labels.map((l,i)=>'<option value="'+i+'" '+(v===i?'selected':'')+'>'+l+'</option>').join('')
let db,wasm,pdfjs,books=[],log={},section=0,category=0,order=0,query='',span=0,metric=0,toastTimer
let prefs=JSON.parse(localStorage.getItem('folio.preferences')||'{"light":false,"mode":0,"tone":0,"invert":true}')
function applyPrefs(){
 document.documentElement.classList.toggle('light',prefs.light)
 localStorage.setItem('folio.preferences',JSON.stringify(prefs))
}
function toast(msg){clearTimeout(toastTimer);$('#toast').textContent=msg;$('#toast').hidden=false;toastTimer=setTimeout(()=>$('#toast').hidden=true,3600)}
function call(command,array){
 const size=array.length*4, ptr=wasm.blood_alloc(size,16)>>>0
 if(!ptr)throw Error('Insufficient reader memory')
 try{
  new Uint32Array(wasm.memory.buffer,ptr,array.length).set(array)
  const result=wasm.folio_run(command,ptr,array.length)
  return [result,...new Uint32Array(wasm.memory.buffer,ptr,array.length)]
 }finally{wasm.blood_free(ptr,size)}
}
function store(name,method,...args){
 return new Promise((resolve,reject)=>{
  const tx=db.transaction(name,method.startsWith('get')?'readonly':'readwrite')
  const request=tx.objectStore(name)[method](...args)
  tx.oncomplete=()=>resolve(request.result)
  tx.onabort=()=>reject(tx.error||Error('Storage unavailable'))
 })
}
function changeBook(b,file,remove=false){
 return new Promise((resolve,reject)=>{
  const tx=db.transaction(['books','files'],'readwrite')
  for(const [name,value] of [['books',b],['files',file]]){
   if(remove)tx.objectStore(name).delete(b.id)
   else if(value)tx.objectStore(name).put(value,b.id)
  }
  tx.oncomplete=resolve
  tx.onabort=()=>reject(tx.error)
 })
}
function save(b){return store('books','put',b,b.id).catch(()=>toast('Could not save. Check available browser storage.'))}
class Resources{async fetch({filename,name}){
 if(name)return {cMapData:bytes(assets.resources[name+'.bcmap']),isCompressed:true}
 return bytes(assets.resources[filename])
}}
function loadPDF(data){return pdfjs.getDocument({data,useWorkerFetch:false,isEvalSupported:false,StandardFontDataFactory:Resources,CMapReaderFactory:Resources,WasmFactory:Resources}).promise}
async function thumbnail(doc,n=1,width=420){
 const page=await doc.getPage(n),base=page.getViewport({scale:1})
 const viewport=page.getViewport({scale:Math.min(width/base.width,2*width/base.height)})
 const canvas=document.createElement('canvas')
 canvas.width=viewport.width;canvas.height=viewport.height
 await page.render({canvas,viewport}).promise
 return canvas.toDataURL('image/jpeg',.9)
}
async function add(file,title,kind,index=-1){
 const data=await file.arrayBuffer()
 const id=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('')
 if(books.some(b=>b.id===id))return false
 const doc=await loadPDF(data)
 try{
  const b={id,title,kind,sample:index>=0,added:index>=0?10-index:Date.now(),opened:0,page:1,count:doc.numPages,ratio:0,zoom:0,marks:[],cover:await thumbnail(doc),tint:assets.samples[index]?.color||['#5f4984','#35576a','#694344','#4c655a'][books.length%4]}
  await changeBook(b,file)
  books.push(b)
  return true
 }finally{await doc.destroy()}
}
let importing=false
async function importFiles(files,kind){
 if(importing||current)return
 importing=true
 let count=0,skipped=0,failed=[]
 try{
  for(const file of files){
   toast('Opening '+file.name+'…')
   try{if(await add(file,file.name.replace(/\.pdf$/i,''),kind))count++;else skipped++}
   catch(e){failed.push(file.name+' — '+e.message)}
  }
  category=0;order=2;query='';section=0;render()
  toast(count+' imported'+(skipped?' · '+skipped+' already in library':''))
  if(failed.length)modal('Could not import','<p>'+failed.map(esc).join('<br>')+'</p>',null,'Close')
 }finally{importing=false}
}
function modal(title,contents,submit,label='Save',extra=''){
 dlg.innerHTML='<form><h2>'+esc(title)+'</h2>'+contents+'<div class="row">'+extra+(submit?'<button type="button" data-do="cancel">Cancel</button>':'')+'<button class="primary">'+label+'</button></div></form>'
 $('dialog form').onsubmit=e=>{e.preventDefault();dlg.close();submit?.(new FormData(e.target))}
 if(!dlg.open){dlg.showModal();enter(dlg,false)}
}
function choose(files){
 modal('Import PDFs','<p>'+esc(files.length===1?files[0].name:files.length+' files')+' · A copy will be saved in your library.</p>Category<select name="kind">'+options(['Book','Module'],category===2?1:0)+'</select>',f=>importFiles(files,+f.get('kind')+1),'Import')
}
function edit(b){
 modal('Edit details','Title<label class="field"><input name="title" required maxlength="250" value="'+esc(b.title)+'"></label>Category<select name="kind">'+options(['Book','Module'],b.kind-1)+'</select>',async f=>{
  b.title=f.get('title').trim()||b.title;b.kind=+f.get('kind')+1;await save(b);render()
 },'Save','<button type="button" class="danger" data-do="remove:'+b.id+'">Remove</button>')
}
function remove(list){
 modal('Remove from library?','<p>'+esc(list.length===1?list[0].title:list.length+' sample PDFs')+' and associated bookmarks will be removed. Your original files and reading history will be kept.</p>',async ()=>{
  for(const b of list){await changeBook(b,null,true);books=books.filter(x=>x!==b)}
  render()
 },'Remove')
}
const dateKey=d=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')
function stats(weeks,m){
 const today=new Date();today.setHours(12,0,0,0)
 const start=new Date(today);start.setDate(start.getDate()-(weeks-1)*7-(today.getDay()+6)%7)
 const first=Object.keys(log).sort()[0]
 const d=first&&first<dateKey(start)?new Date(first+'T12:00:00'):new Date(start)
 let data=[m,0,0,0,0,0,0,0],days=[]
 for(;d<=today;d.setDate(d.getDate()+1)){
  const row=log[dateKey(d)],time=row?.time||0,pages=row?.pages.length||0
  if(d<start)data[1]++
  else days.push({date:new Date(d),time,pages})
  data.push(time,pages)
 }
 const out=call(2,data)
 days.forEach((x,i)=>x.level=out[9+2*(data[1]+i)])
 return {days,streak:out[1],best:out[2],active:out[3],minutes:out[4],pages:out[5]}
}
const weekNames=['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
const describe=d=>d.date.toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'})+' · '+Math.floor(d.time/60000)+'m '+Math.floor(d.time%60000/1000)+'s · '+d.pages+' pages'
function week(){
 const s=stats(1,0)
 const units=(v,u)=>v+' '+u+(v===1?'':'s')
 const marks=weekNames.map((day,i)=>{
  const item=s.days[i],today=i===s.days.length-1
  const cls=item?.time>=60000?'read':today?'today':''
  return '<span class="'+cls+'" title="'+(item?describe(item):day)+'">'+day[0]+'</span>'
 }).join('')
 return '<button data-do="nav:1" class="weekly" aria-label="Reading statistics">'+
  '<span class="summary"><b>This week</b><span>'+s.minutes+' min &nbsp; · &nbsp; '+units(s.pages,'page')+' &nbsp; · &nbsp; '+s.streak+' day streak</span></span>'+
  '<span class="rhythm">'+marks+'</span>'+icon('next')+'</button>'
}
function statistics(){
 const n=[12,26,52][span],s=stats(n,metric)
 const cells=s.days.map(d=>'<div class="box l'+d.level+'" title="'+describe(d)+'"></div>').join('')
 return '<div class="card stat"><div class="row split"><h3>Reading activity</h3>'+tabs('metric',['Minutes','Pages'],metric)+tabs('span',['12w','26w','1y'],span)+'</div><div class="heat" style="grid-template-columns:repeat('+n+',1fr)">'+cells+'</div><div class="row split"><small>'+s.days[0].date.toLocaleDateString()+' – Today</small><small class="row legend">Less '+[0,1,2,3,4].map(i=>'<span class="box l'+i+'"></span>').join('')+' More</small></div></div><div class="statGrid">'+[['clock',s.minutes,'Minutes'],['pages',s.pages,'Pages read'],['calendar',s.active,'Active days'],['fire',s.streak,'Current streak'],['trophy',s.best,'Best streak']].map(([i,v,l])=>'<div class="card">'+icon(i)+'<b class="big">'+v+'</b><small>'+l+'</small></div>').join('')+'</div><p>Read for a minute to earn an active day. Streaks use your full history.</p>'
}
function sorted(filter,sort,q){
 const rank=key=>[...books].sort((a,b)=>a[key]-b[key])
 const added=rank('added'),recent=rank('opened'),titles=[...books].sort((a,b)=>a.title.localeCompare(b.title,undefined,{numeric:true}))
 const term=q.trim().toLocaleLowerCase()
 let data=[filter,sort]
 books.forEach((b,i)=>data.push(i,b.kind,b.title.toLocaleLowerCase().includes(term),titles.indexOf(b),added.indexOf(b),b.opened?recent.indexOf(b)+1:0,b.opened?b.page:0,b.count))
 const out=call(1,data)
 return Array.from({length:out[0]},(_,i)=>[books[out[1+2*i]],out[2+2*i]])
}
function shelf(){
 const b=sorted(0,0,'')[0]?.[0]
 return '<div class="heroGrid"><div class="card spot"><img class="scenery" alt="" src="'+scene+'">'+(b?'<img class="cover" alt="" src="'+b.cover+'"><div class="fill"><div class="row eyebrow">'+icon('book')+(b.opened?'Continue reading':b.sample?'Featured sample':'Recently added')+'</div><h2>'+esc(b.title)+'</h2><p>'+(b.opened?'Page '+b.page+' of '+b.count:(b.kind===1?'Book':'Module')+' · '+b.count+' pages')+'</p><button class="primary" data-do="read:'+b.id+'">'+(b.opened?'Resume':'Start reading')+icon('arrow')+'</button></div>':'<div><h2>Your next read</h2><p>Drop a PDF here to get started.</p><button class="primary" data-do="add">Import PDF</button></div>')+'</div>'+week()+'</div><div class="row split section"><h1>My shelf <small>'+books.length+'</small></h1>'+tabs('category',['All','Books','Modules'],category)+'<div class="row tools"><label class="field">'+icon('search')+'<input type="search" placeholder="Search titles" aria-label="Search library" id="filter" value="'+esc(query)+'"></label><select aria-label="Sort" id="order">'+options(['Recent','Title','Date added','Progress'],order)+'</select></div></div><div class="grid"></div>'+(books.some(x=>x.sample)?'<div class="row foot">Includes sample PDFs <button data-do="samples">Remove samples</button></div>':'')
}
function grid(){
 $('.grid').innerHTML=sorted(category,order,query).map(([b,percent])=>'<article class="tile card"><button class="poster" aria-label="Read '+esc(b.title)+'" data-do="read:'+b.id+'" style="--tint:'+b.tint+'"><img alt="" src="'+b.cover+'"></button><div class="desc"><div class="row"><button class="fill clip" data-do="read:'+b.id+'" title="'+esc(b.title)+'">'+esc(b.title)+'</button>'+button('edit:'+b.id,'more','Edit '+b.title)+'</div><small>'+(b.kind===1?'Book':'Module')+' · '+b.count+' pages'+(b.opened?' · '+percent+'%':'')+'</small><div class="track"><div style="width:'+percent+'%"></div></div></div></article>').join('')||'<div class="empty"><h2>'+(books.length?'No matches':'Your shelf is empty')+'</h2><p>'+(books.length?'Try another title or category.':'Use Import PDF or drop a file anywhere.')+'</p></div>'
 if(document.activeElement!==$('#filter'))enter($('.grid'),true)
}
function notes(){
 return books.flatMap(b=>b.marks.map(mark=>'<div class="note card"><img alt="" src="'+b.cover+'"><div class="fill"><h3 class="clip">'+esc(b.title)+'</h3><p>'+esc(mark.note)+'</p><small>Page '+mark.page+'</small></div><button data-do="read:'+b.id+':'+mark.page+'">Open '+icon('arrow')+'</button></div>')).join('')||'<div class="card empty"><h2>No bookmarks yet</h2><p>Tap the bookmark while reading to save a page and add a note.</p></div>'
}
function render(){
 const labels=['Library','Reading log','Bookmarks']
 document.title='Folio • '+labels[section]
 home.innerHTML='<header><div class="row"><button class="brand" data-do="nav:0">'+logo+'Folio</button><nav class="fill">'+labels.map((l,i)=>'<button aria-label="'+l+'" data-do="nav:'+i+'" class="'+(section===i?'active':'')+'">'+icon(['library','stats','bookmark'][i])+l+'</button>').join('')+'</nav>'+button('theme',prefs.light?'moon':'sun','Toggle theme')+'<button class="primary" aria-label="Import PDF" data-do="add">'+icon('plus')+'Import PDF</button></div></header><main><div '+(section===0?'hidden':'')+' class="row welcome split"><h1>'+labels[section]+'</h1><p>'+new Date().toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric'})+'</p></div>'+(section===0?shelf():section===1?statistics():notes())+'</main>'
 if(section===0){
  grid()
  $('#filter').oninput=e=>{query=e.target.value;grid()}
  $('#order').onchange=e=>{order=+e.target.value;grid()}
 }
}
async function start(){
 applyPrefs()
 wasm=(await WebAssembly.instantiate(bytes(assets.core))).instance.exports
 wasm.__wasm_call_ctors?.()
 pdfjs=await import(moduleURL(assets.pdf))
 pdfjs.GlobalWorkerOptions.workerSrc=moduleURL(assets.worker)
 db=await new Promise((resolve,reject)=>{
  let req=indexedDB.open('folio.blood.v1',1)
  req.onupgradeneeded=()=>['books','files','log','settings'].forEach(n=>req.result.createObjectStore(n))
  req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error)
 })
 books=await store('books','getAll')
 for(const day of await store('log','getAll'))log[day.date]=day
 if(!await store('settings','get','seeded')){
  for(const [i,s] of assets.samples.entries())await add(new Blob([bytes(s.data)],{type:'application/pdf'}),s.title,s.kind,i)
  await store('settings','put',true,'seeded')
 }
 render()
 $('#picker').onchange=e=>{const files=[...e.target.files];e.target.value='';if(files.length)choose(files)}
 document.addEventListener('dragover',e=>{e.preventDefault();if(!current&&e.dataTransfer.types.includes('Files'))$('#drop').hidden=false})
 document.addEventListener('dragleave',e=>{if(!e.relatedTarget)$('#drop').hidden=true})
 document.addEventListener('drop',e=>{e.preventDefault();$('#drop').hidden=true;if(!current&&e.dataTransfer.files.length)choose([...e.dataTransfer.files])})
 document.addEventListener('click',e=>{
  const action=e.target.closest('[data-do]')?.dataset.do
  if(!action)return
  const [op,arg,n]=action.split(':'),b=books.find(x=>x.id===arg)
  switch(op){
   case 'theme':prefs.light=!prefs.light;applyPrefs();break
   case 'nav':{const old=section;section=+arg;render();window.scrollTo(0,0);if(old!==section)enter($('main'),false);return}
   case 'category':{
    category=+arg;document.querySelectorAll('.section .tabs button').forEach((el,i)=>el.classList.toggle('chosen',i===category));grid();return
   }
   case 'span':span=+arg;break
   case 'metric':metric=+arg;break
   case 'add':return $('#picker').click()
   case 'edit':return edit(b)
   case 'remove':return remove([b])
   case 'samples':return remove(books.filter(x=>x.sample))
   case 'cancel':return dlg.close()
   case 'read':return openBook(b,+n)
   default:return readerAction(op,arg)
  }
  render()
 })
}

// Evaluate a damped unit spring, sampled by the compositor during release.
function spring(ratio,k,duration){
 const rate=Math.sqrt(k), omega=rate*Math.sqrt(1-ratio*ratio)
 return Array.from({length:41},(_,i)=>{
  const t=i*duration/40
  return i===40?1:1-Math.exp(-ratio*rate*t)*(Math.cos(omega*t)+ratio*rate/omega*Math.sin(omega*t))
 })
}
const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)')
const settle=spring(.68,460,.42),pop=spring(.55,380,.55)
function enter(el,slide){
 if(!el||reduceMotion.matches)return
 const time=slide?450:300
 el.animate(slide?[{translate:'10% 0'},{translate:'0 0'}]:[{scale:.96},{scale:1}],
  {duration:time,easing:'cubic-bezier(.215,.61,.355,1)'})
 el.animate([{opacity:0},{opacity:1}],{delay:slide?0:time*.3,duration:time*(slide?.6:.7),fill:'backwards',easing:'ease-out'})
}
document.addEventListener('pointerup',e=>{
 const el=e.target.closest('button')
 if(!el||reduceMotion.matches)return
 const prominent=el.matches('.primary,.poster')
 el.animate((prominent?pop:settle).map(x=>({scale:String(.965+.035*x)})),{duration:prominent?450:300})
})
