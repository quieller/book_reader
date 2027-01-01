import fs from 'node:fs'
import {titles,pdf} from './books.mjs'
const read=p=>fs.readFileSync(p,'utf8'), b64=p=>fs.readFileSync(p).toString('base64')
const npm=process.argv[2]||'node_modules', dist=npm+'/pdfjs-dist/'
const font=name=>b64(npm+'/@fontsource-variable/'+name+'/files/'+name+'-latin-wght-normal.woff2')
const resources={}
for(const folder of ['standard_fonts','cmaps','wasm']) for(const name of fs.readdirSync(dist+folder))if(/\.(pfb|ttf|bcmap|wasm)$/.test(name))resources[name]=b64(dist+folder+'/'+name)
const textStyles=read(dist+'web/pdf_viewer.css').split('\n').slice(884,942).join('\n')
const css=read('ui/style.css').replace('OUTFIT_DATA',font('outfit')).replace('DM_DATA',font('dm-sans'))
const samples=titles.map(([title,kind,color],i)=>({title,kind:kind==='Book'?1:2,color:'#'+color,data:pdf(i)}))
const data={samples,resources,core:b64('folio.wasm'),pdf:b64(dist+'build/pdf.min.mjs'),worker:b64(dist+'build/pdf.worker.min.mjs')}
const html='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Folio • Library</title><style>'+css+'\n'+textStyles+'</style><body><div id="home"><main><h1>Opening Folio…</h1></main></div><div id="reader" hidden></div><dialog></dialog><input type="file" accept="application/pdf,.pdf" multiple hidden id="picker"><div hidden id="toast" role="status"></div><div hidden id="drop"><h2>Drop PDFs into your library</h2></div><script type="module">\nconst assets='+JSON.stringify(data)+';\n'+['icons','app','reader'].map(name=>read('ui/'+name+'.js').replaceAll('\r','')).join('\n')+'\nstart().catch(error=>{console.error(error);document.querySelector("main").textContent="Could not open Folio. "+error.message})</script></body></html>'
fs.writeFileSync('Folio.html',html)
fs.mkdirSync('licenses',{recursive:true})
for(const name of ['dm-sans','outfit'])fs.copyFileSync(npm+'/@fontsource-variable/'+name+'/LICENSE','licenses/'+name+'.txt')
for(const folder of ['','wasm/','standard_fonts/','cmaps/'])for(const f of fs.readdirSync(dist+folder))if(f.startsWith('LICENSE'))fs.copyFileSync(dist+folder+f,'licenses/pdfjs-'+folder.replace('/','-')+f+'.txt')
