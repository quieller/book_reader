let measured=100,current=null,doc=null,scroller,observer,saveTimer,session=0,draw=0,dwell=0,lastInput=0,lastTick=0,searchId=0,searchTerm='',reflowTimer,ready=false,opening=false
function remember(){clearTimeout(saveTimer);saveTimer=setTimeout(()=>{if(current)save(current)},350)}
function active(){lastInput=performance.now()}
function tick(){
 if(!current||!ready)return
 const now=performance.now(),key=dateKey(new Date()),tag=current.id+'#'+current.page
 const day=log[key]||{date:key,time:0,pages:[]}
 const [count,elapsed,,,next]=call(3,[Math.round(now-lastTick),Math.round(now-lastInput),document.hasFocus()&&!document.hidden&&!dlg.open,dwell,day.pages.includes(tag)])
 lastTick=now;dwell=next
 if(!elapsed)return
 day.time+=elapsed
 if(count)day.pages.push(tag)
 log[key]=day
 store('log','put',day,key).catch(()=>toast('Reading log could not be saved.'))
}
setInterval(tick,1000)
for(const event of ['pointerdown','pointermove','keydown','wheel','touchmove'])document.addEventListener(event,active,{passive:true})
window.addEventListener('blur',()=>{if(current){dwell=0;save(current)}})
window.addEventListener('pagehide',()=>{if(current)save(current)})
window.addEventListener('resize',()=>{clearTimeout(reflowTimer);reflowTimer=setTimeout(()=>{if(current)layout()},180)})
async function openBook(b,n){
 if(opening||!b)return
 opening=true
 try{
  if(current)closeBook()
  const file=await store('files','get',b.id)
  doc=await loadPDF(await file.arrayBuffer())
  current=b;session++;searchTerm='';dwell=0
  if(n){b.page=n;b.ratio=0}
  b.opened=Date.now()
  await save(b)
  document.title=b.title+' • Folio';home.hidden=true;reader.hidden=false;enter(reader,true)
  reader.innerHTML='<div id="bar" class="row">'+button('exit','back','Back to library (Esc)')+button('panel','panel','Contents and bookmarks')+'<h3 class="fill clip">'+esc(b.title)+'</h3>'+button('switch','library','Switch PDF (Ctrl+K)')+button('find','search','Find (Ctrl+F)')+button('bookmark','bookmark','Bookmark (B)')+themeButton()+button('settings','settings','Reading settings')+'</div><div id="stage"><aside id="drawer" hidden></aside><div tabindex="0" id="pages"></div></div><div id="pager" class="row">'+button('page:1','back','Previous page','')+'<input aria-label="Page number" id="pageNum" inputmode="numeric"><span class="dim">/ '+b.count+'</span>'+button('page:2','next','Next page','')+'<span class="divider"></span>'+button('page:4','minus','Zoom out','')+'<small id="zoom"></small>'+button('page:5','plus','Zoom in','')+button('page:6','fit','Cycle column, width and page (F)','')+'</div>'
  scroller=$('#pages');refreshPageTheme()
  scroller.onscroll=onScroll
  scroller.addEventListener('wheel',e=>{if(e.ctrlKey){e.preventDefault();navigate(e.deltaY>0?4:5)}},{passive:false})
  $('#pageNum').onchange=e=>navigate(3,Number.parseInt(e.target.value,10)||b.page)
  $('#pageNum').onkeydown=e=>{if(e.key==='Enter')e.target.blur()}
  scroller.focus()
  active()
  await layout()
 }catch(e){console.error(e);if(current)closeBook();toast('Could not open PDF. '+e.message)}
 finally{opening=false}
}
function closeBook(){
 session++;draw++;searchId++;clearTimeout(saveTimer);observer?.disconnect()
 tick();ready=false
 save(current);current=null
 doc.destroy().catch(()=>{});doc=null
 reader.hidden=true;reader.replaceChildren();home.hidden=false;render();enter(home,false)
}
function footer(){
 if(!current)return
 if(document.activeElement!==$('#pageNum'))$('#pageNum').value=current.page
 $('#zoom').textContent=['Column','Width','Page'][current.zoom]||current.zoom+'%'
 $('#bar [data-do=bookmark]').classList.toggle('active',current.marks.some(m=>m.page===current.page))
 $('[data-do="page:1"]').disabled=current.page===1
 $('[data-do="page:2"]').disabled=current.page===current.count
}
function onScroll(){
 if(!current||!ready)return
 const line=scroller.scrollTop+20.5
 let lo=0,hi=scroller.children.length
 while(lo+1<hi){
  const mid=(hi+lo)>>1
  if(scroller.children[mid].offsetTop<=line)lo=mid;else hi=mid
 }
 const el=scroller.children[lo],num=+el.dataset.n
 if(current.page!==num){dwell=0;current.page=num;footer()}
 current.ratio=Math.max(0,Math.min(1,(scroller.scrollTop+20-el.offsetTop)/el.offsetHeight))
 remember()
}
function jump(){
 const node=$('#p'+current.page)
 if(node)scroller.scrollTop=node.offsetTop-20+node.offsetHeight*current.ratio
 footer()
}
async function paint(el,version){
 const token=el.token={}
 try{
  const p=await doc.getPage(+el.dataset.n)
  if(version!==draw||el.token!==token)return
  const base=p.getViewport({scale:1}),scale=el.clientWidth/base.width,viewport=p.getViewport({scale})
  const old=el.offsetHeight
  el.style.height=Math.round(viewport.height)+'px'
  if(+el.dataset.n<current.page)scroller.scrollTop+=el.offsetHeight-old
  const canvas=document.createElement('canvas'),density=Math.min(window.devicePixelRatio||1,2,Math.sqrt(14000000/(viewport.width*viewport.height)))
  canvas.width=Math.ceil(viewport.width*density);canvas.height=Math.ceil(viewport.height*density)
  const layer=document.createElement('div')
  layer.className='textLayer';layer.style.setProperty('--total-scale-factor',scale)
  el.replaceChildren(canvas,layer)
  const task=el.task=p.render({canvas,viewport,transform:[density,0,0,density,0,0]})
  await task.promise
  if(version!==draw||el.token!==token)return
  const text=new pdfjs.TextLayer({textContentSource:p.streamTextContent(),container:layer,viewport})
  await text.render()
  highlight(layer)
 }catch(e){if(version===draw&&el.token===token&&e.name!=='RenderingCancelledException'){console.error(e);toast('Page '+el.dataset.n+' could not be fully rendered.')}}
}
function clearSheet(el){el.token=null;el.task?.cancel();el.task=null;el.replaceChildren()}
async function layout(){
 const version=++draw
 ready=false;observer?.disconnect()
 for(const el of scroller.children)if(el.token)clearSheet(el)
 const p=await doc.getPage(current.page)
 if(version!==draw)return
 const base=p.getViewport({scale:1}),fit=Math.max(120,scroller.clientWidth-40)
 const [,width,height,percent]=call(6,[Math.round(base.width),Math.round(base.height),fit,Math.max(100,scroller.clientHeight-40),current.zoom])
 measured=percent
 scroller.style.setProperty('--tail',prefs.mode?'0px':Math.max(0,scroller.clientHeight-height-58)+'px')
 let html=''
 for(let n=prefs.mode?current.page:1;n<=(prefs.mode?current.page:current.count);n++)html+='<div class="sheet" aria-label="Page '+n+'" id="p'+n+'" data-n="'+n+'" style="width:'+width+'px;height:'+height+'px"></div>'
 scroller.innerHTML=html
 jump()
 scroller.scrollLeft=Math.max(0,(width-fit)/2)
 observer=new IntersectionObserver(entries=>{
  if(version!==draw)return
  for(const item of entries){
   const el=item.target
   if(item.isIntersecting){if(!el.token)paint(el,version)}
   else if(el.token)clearSheet(el)
  }
 },{root:scroller,rootMargin:'65% 0px'})
 for(const el of scroller.children)observer.observe(el)
 ready=true;lastTick=performance.now()
}
function navigate(action,n=0){
 if(!current)return
 const [changed,page,,zoom]=call(4,[current.page,current.count,current.zoom,action,Math.max(0,n),measured])
 if(changed===2||action===3){current.ratio=0;dwell=0}
 current.page=page;current.zoom=zoom
 if(action>=4||prefs.mode)layout();else jump()
 remember();scroller.focus()
}
function mark(){
 const b=current
 const [,i,exists]=call(5,[b.page,0,...b.marks.map(m=>m.page)])
 function update(note){
  b.marks.splice(i,exists,...(note===null?[]:[{page:b.page,note}]))
  save(b);footer()
  if(!$('#drawer').hidden)drawer(1)
  toast(note===null?'Bookmark removed':'Bookmark saved')
 }
 modal('Bookmark page '+b.page,'Note<textarea name="note" rows="5" placeholder="Optional note">'+esc(exists?b.marks[i].note:'')+'</textarea>',f=>update(f.get('note').trim()),'Save',exists?'<button class="danger" type="button" id="deleteMark">Remove</button>':'')
 if(exists)$('#deleteMark').onclick=()=>{dlg.close();update(null)}
}
function refreshPageTheme(){
 scroller.className=prefs.light?['paper','white'][prefs.tone]:'night'
 $('#bar [data-do=theme]').outerHTML=themeButton()
}
function settings(){
 const tone=prefs.light?prefs.tone:2
 modal('Reading settings','Layout<select name="mode">'+options(['Continuous scroll','Single page'],prefs.mode)+'</select>Page theme<select name="tone">'+options(['Paper','White','Night'],tone)+'</select>',f=>{
  const next=+f.get('tone'),reflow=prefs.mode!==+f.get('mode')
  prefs.mode=+f.get('mode');prefs.light=next!==2
  if(prefs.light)prefs.tone=next
  applyPrefs();refreshPageTheme()
  if(reflow)layout()
 },'Apply')
}
function side(title,content){
 const aside=$('#drawer'),hidden=aside.hidden
 aside.innerHTML='<div class="row split"><h3>'+title+'</h3>'+button('hide','close','Close drawer')+'</div>'+content+'<div id="results"></div>'
 aside.hidden=false;if(hidden)enter(aside,true)
 if(hidden)layout()
 return $('#results')
}
const entry=(n,t,detail='')=>'<button class="entry" data-do="go:'+n+'">'+esc(t)+'<p>'+esc(detail)+'</p></button>'
async function drawer(tab){
 searchId++
 const list=side('Contents',tabs('tab',['Outline','Notes','Pages'],tab)),pdf=doc
 if(tab===1){
  list.innerHTML=current.marks.map(m=>entry(m.page,'Page '+m.page,m.note)).join('')||'<p>Press B to bookmark this page.</p>'
 }else if(tab===2){
  list.innerHTML=Array.from({length:current.count},(_,i)=>'<button class="entry" data-do="go:'+(i+1)+'"><img data-page="'+(i+1)+'" style="min-height:120px" alt="">Page '+(i+1)+'</button>').join('')
  const watcher=new IntersectionObserver(items=>items.forEach(async item=>{
   if(!item.isIntersecting||!list.isConnected)return
   watcher.unobserve(item.target)
   try{item.target.src=await thumbnail(pdf,+item.target.dataset.page,200)}catch{}
  }),{root:$('#drawer')})
  list.querySelectorAll('img').forEach(el=>watcher.observe(el))
  list.children[current.page-1]?.scrollIntoView({block:'nearest'})
 }else{
  async function walk(items,indent=''){
   for(const node of items||[]){
    if(!list.isConnected)return
    try{
     const dest=typeof node.dest==='string'?await pdf.getDestination(node.dest):node.dest
     if(dest){
      const i=typeof dest[0]==='number'?dest[0]:await pdf.getPageIndex(dest[0])
      list.insertAdjacentHTML('beforeend',entry(i+1,indent+node.title,'Page '+(i+1)))
     }
    }catch{}
    if(node.items?.length)await walk(node.items,indent+'· ')
   }
  }
  await walk(await pdf.getOutline())
  if(!list.childElementCount)list.innerHTML='<p>This PDF has no outline. Use Pages to browse.</p>'
 }
}
function highlight(root){
 root.querySelectorAll('.textLayer span,span[role=presentation]').forEach(s=>s.classList.toggle('hit',!!searchTerm&&s.textContent.toLocaleLowerCase().includes(searchTerm)))
}
function find(){
 const list=side('Find in PDF','<label class="field" style="margin:12px 0">'+icon('search')+'<input type="search" id="find" placeholder="Search text" value="'+esc(searchTerm)+'"></label><small id="found"></small>')
 const field=$('#find')
 let delay
 field.oninput=()=>{
  const id=++searchId
  clearTimeout(delay)
  searchTerm=field.value.trim().toLocaleLowerCase()
  list.replaceChildren();highlight(scroller);$('#found').textContent=''
  if(!searchTerm)return
  delay=setTimeout(async()=>{
   let hits=0
   for(let n=1;current&&n<=current.count;n++){
    if(searchId!==id||!list.isConnected)return
    try{
     const p=await doc.getPage(n),raw=await p.getTextContent()
     if(searchId!==id||!list.isConnected)return
     const text=raw.items.map(x=>x.str).join(' ').replace(/\s+/g,' ')
     const at=text.toLocaleLowerCase().indexOf(searchTerm)
     if(at>=0){list.insertAdjacentHTML('beforeend',entry(n,'Page '+n,text.slice(Math.max(0,at-36),at+searchTerm.length+48)));hits++}
     $('#found').textContent=hits+' matching pages · '+n+' / '+current.count
    }catch{if(searchId!==id)return}
   }
  },180)
 }
 field.focus();field.select();field.oninput()
}
function switcher(){
 modal('Switch PDF','<label class="field">'+icon('search')+'<input type="search" placeholder="Title" id="switch"></label><div id="choices"></div>',null,'Close')
 const field=$('#switch')
 field.oninput=()=>$('#choices').innerHTML=sorted(0,0,field.value).map(([b])=>'<button type="button" data-do="switchTo:'+b.id+'"><span class="clip">'+esc(b.title)+'</span></button>').join('')
 field.oninput();field.focus()
}
function readerAction(op,arg){
 if(!current)return
 switch(op){
  case 'exit':closeBook();break
  case 'switch':switcher();break
  case 'switchTo':dlg.close();openBook(books.find(x=>x.id===arg));break
  case 'page':navigate(+arg);break
  case 'go':navigate(3,+arg);if(innerWidth<=850)readerAction('hide');break
  case 'find':find();break
  case 'tab':drawer(+arg);break
  case 'panel':if($('#drawer').hidden)drawer(0);else readerAction('hide');break
  case 'hide':searchId++;searchTerm='';$('#drawer').hidden=true;$('#drawer').replaceChildren();layout();break
  case 'bookmark':mark();break
  case 'settings':settings();break
 }
}
document.addEventListener('keydown',e=>{
 if(dlg.open||!current)return
 const k=e.key.toLowerCase()
 if(k==='escape'){readerAction($('#drawer').hidden?'exit':'hide');return}
 if(e.ctrlKey&&['k','f'].includes(k)){e.preventDefault();return readerAction(k==='k'?'switch':'find')}
 if(e.target.matches('input,textarea,select')||e.metaKey||e.ctrlKey||e.altKey)return
 const op={'/':'find',b:'bookmark',s:'switch'}
 if(op[k]){e.preventDefault();readerAction(op[k]);return}
 const n={arrowleft:1,arrowright:2,j:2,k:1,'-':4,'+':5,'=':5,f:6}[k]
 if(n){e.preventDefault();navigate(n)}
})
window.folioPause=()=>{if(current){tick();save(current)}}
window.folioBack=()=>{
 if(dlg.open)dlg.close()
 else if(current)readerAction($('#drawer').hidden?'exit':'hide')
 else if(section){section=0;render()}
 else if(query||category){query='';category=0;render()}
 else return false
 return true
}
