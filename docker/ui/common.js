if(!Element.prototype.replaceChildren)Element.prototype.replaceChildren=function(...nodes){this.textContent="";this.append(...nodes)}
const $=id=>document.getElementById(id), qa=s=>[...document.querySelectorAll(s)]
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const icons={mark:'M2 6V2h5M17 2h5v4M22 18v4h-5M7 22H2v-4M5 16l5-8 4 6 2-3 3 5H5M16 6h.1',folder:'M2 6V4h7l2 3h11v13H2V6 M2 10h20',photos:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',edit:'M3 6h5m4 0h9M3 18h10m4 0h4M3 12h11m4 0h3M8 4v4h4V4zM13 16v4h4v-4zM14 10v4h4v-4z',map:'M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3zM9 2v17M15 5v17',pin:'M12 22Q3 13 4 9a8 8 0 1 1 16 0q1 4-8 13M15 9a3 3 0 1 1-6 0 3 3 0 1 1 6 0',undo:'M9 5l-6 6 6 6M4 11h10q7 0 7 8',redo:'M15 5l6 6-6 6M20 11H10q-7 0-7 8',gear:'M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2M19 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',next:'M5 12h14m-6-6 6 6-6 6',prev:'M19 12H5m6-6-6 6 6 6',download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',expand:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',plus:'M4 12h16M12 4v16',minus:'M4 12h16',close:'M5 5l14 14M19 5L5 19',check:'M4 12l6 6L20 6',sort:'M4 6h12M4 12h8M4 18h4M18 10v11m-3-3 3 3 3-3',search:'M16 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0M15 15l6 6',lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3',reset:'M4 10a8 8 0 1 1 1 8M4 4v6h6',panel:'M3 4h18v16H3zM15 4v16'}
function icon(k){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+icons[k]+'"/></svg>'}
function decorate(){qa('[data-i]').forEach(el=>{el.insertAdjacentHTML('afterbegin',icon(el.dataset.i));delete el.dataset.i})}
let uid='',busy=false,timer
function toast(s,duration=4500){$('toast').textContent=s;$('toast').hidden=false;clearTimeout(timer);timer=setTimeout(()=>$('toast').hidden=true,duration)}
window.addEventListener('unhandledrejection',e=>{toast(e.reason?.message||String(e.reason),8500);e.preventDefault()})
async function api(op,data={},signal){
 const r=await fetch('api',{signal,method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({op,uid,...data})})
 const v=await r.json();if(!r.ok)throw Error(v.error||'Operation failed')
 return v
}
async function task(op,d,cancellable=false){
 if(busy)throw Error('Operation in progress')
 busy=true
 $('bar').removeAttribute('value');$('progressText').textContent='Preparing…';$('stop').hidden=!cancellable
 $('stop').onclick=()=>api('cancel');$('progress').showModal()
 try{
 const {ticket}=await api(op,d)
 while(true){
 await new Promise(r=>setTimeout(r,250))
 const j=await api('poll',{ticket})
 if(j.error)throw Error(j.error)
 if(!j.busy)return j.result
 $('progressText').textContent=j.label+(j.total?' · '+Math.round(100*j.n/j.total)+'%':j.n?' · '+j.n.toLocaleString():'')
 if(j.total)$('bar').value=j.n/j.total
 }
 }finally{busy=false;$('progress').close()}
}
function size(n){if(!n)return '0 B';let i=Math.min(4,Math.floor(Math.log2(n)/10));return (n/1024**i).toFixed(i===0?0:1)+' '+['B','KiB','MiB','GiB','TiB'][i]}
function options(el,items,first=''){
 const keep=el.value
 const choices=document.createDocumentFragment()
 if(first)choices.append(new Option(first,''))
 for(const [value,label] of items)choices.append(new Option(label,value))
 el.replaceChildren(choices)
 if(el.tagName==='SELECT'&&[...el.options].some(o=>o.value===keep))el.value=keep
}
async function chooseServer(kind){
 const multi=kind==='tracks', selected=new Set()
 const box=document.createElement('dialog')
 box.className='serverPicker'
 box.innerHTML='<h2></h2><div class="row"><button class="up">↑ Up</button><strong class="grow"></strong></div><input type="search" placeholder="Filter this folder"><div class="entries"></div><p role="status"></p><div class="row"><button class="cancel">Cancel</button><button class="primary"></button></div>'
 const find=s=>box.querySelector(s),confirm=find('.primary'),entries=find('.entries'),filter=find('input')
 find('h2').textContent=({src:'Photo directory',out:'Output folder',output:'Download folder',file:'PMTiles archive',workspace:'Workspace or recovery snapshot',tracks:'GPS recordings'})[kind]
 let page,answer=multi?[]:'',seq=0
 if(multi||kind==='file'){
  const up=document.createElement('button')
  up.textContent=multi?'Upload recordings':'Upload maps'
  find('h2').after(up)
  up.onclick=async()=>{
   const files=await uploadFiles(kind)
   if(!files.length)return
   if(multi){for(const p of files)selected.add(p);await openAt()}
   else {answer=files.find(p=>!p.endsWith('.labels.pmtiles'))||files[0];box.close()}
  }
 }
 if(kind==='workspace'){
  for(const [label,k] of [['Saves','workspace'],['Recovery','recovery'],['Old exports','legacy']]){
   const b=document.createElement('button');b.textContent=label
   b.onclick=()=>{kind=k;openAt()};filter.before(b)
  }
 }
 function refresh(){
  confirm.disabled=!page.folder&&!selected.size
  confirm.textContent=page.folder?'Use this folder':multi?'Import ('+selected.size+')':'Open'
 }
 function render(){
  entries.replaceChildren()
  const matches=name=>name.toLowerCase().includes(filter.value.toLowerCase())
  for(const names of [page.dirs,page.files]){
   const folder=names===page.dirs
   for(const name of names.filter(matches)){
    const path=page.path+'/'+name,b=document.createElement('button')
    b.textContent=(folder?'▸  ':'')+name
    if(!folder)b.setAttribute('aria-pressed',selected.has(path))
    b.onclick=()=>{
     if(folder)return openAt(path)
     if(!multi){answer=path;box.close();return}
     if(selected.has(path))selected.delete(path);else selected.add(path)
     b.setAttribute('aria-pressed',selected.has(path));refresh()
    }
    entries.append(b)
   }
  }
  find('p').textContent=entries.childElementCount?'':'No matching folders or files here.'
 }
 async function openAt(path){
  const request=++seq
  try{
   const data=await api('browse',{kind,path})
   if(request!==seq)return
   page=data
   find('strong').textContent=page.path
   find('.up').disabled=!page.parent
   filter.value='';render();refresh();entries.scrollTop=0
  }catch(e){find('p').textContent=e.message}
 }
 find('.up').onclick=()=>openAt(page.parent)
 find('.up').disabled=confirm.disabled=true
 filter.oninput=()=>{if(page)render()}
 find('.cancel').onclick=()=>box.close()
 confirm.onclick=()=>{answer=page.folder?page.path:[...selected];box.close()}
 document.body.append(box)
 const done=new Promise(resolve=>box.onclose=()=>{box.remove();resolve(answer)})
 box.showModal();openAt()
 return done
}
async function pick(id,kind){let p=await chooseServer(kind||id);if(p){$(id).value=p;$(id).dispatchEvent(new Event('change',{bubbles:true}))}return p}
document.body.insertAdjacentHTML('beforeend','<dialog id="progress"><h3 id="progressText"></h3><progress id="bar" max="1"></progress><button id="stop">Cancel download</button></dialog><div id="toast" role="status" hidden></div>')
$('progress').oncancel=e=>e.preventDefault()
decorate()

function uploadFiles(kind){
 const input=document.createElement('input')
 input.type='file';input.multiple=true
 input.accept=kind==='tracks'?'.fit,.gpx,.tcx,.kml,.kmz,.json':'.pmtiles'
 return new Promise(resolve=>{
  input.oncancel=()=>resolve([])
  input.onchange=async()=>{
   const results=[],errors=[]
   const box=document.createElement('dialog')
   box.innerHTML='<h3>Upload to server</h3><p></p><progress max="1"></progress><button>Cancel</button>'
   document.body.append(box);box.showModal()
   let cancelled=false,xhr
   box.oncancel=e=>{e.preventDefault();cancelled=true;xhr?.abort()}
   box.querySelector('button').onclick=()=>{cancelled=true;xhr?.abort()}
   for(const file of input.files){
    if(cancelled)break
    box.querySelector('p').textContent=file.name
    const bar=box.querySelector('progress');bar.value=0
    try{
     const existing=await api('uploadCheck',{kind,name:file.name})
     if(existing){results.push(existing);continue}
     const result=await new Promise((ok,fail)=>{
      xhr=new XMLHttpRequest()
      xhr.open('POST','upload?'+new URLSearchParams({kind,name:file.name}))
      xhr.setRequestHeader('Content-Type','application/octet-stream')
      xhr.responseType='json'
      xhr.upload.onprogress=e=>bar.value=e.loaded/file.size
      xhr.onload=()=>xhr.status===200?ok(xhr.response):fail(Error(xhr.response?.error||'Upload failed'))
      xhr.onerror=()=>fail(Error('Connection failed'));xhr.onabort=()=>fail(Error('Cancelled'))
      xhr.send(file)
     })
     results.push(result)
    }catch(e){errors.push(file.name+' · '+e.message)}
   }
   box.close();box.remove()
   const skipped=results.filter(r=>r.skipped).length
   const msg=(results.length-skipped)+' uploaded · '+skipped+' already present, skipped'
   if(errors.length||skipped)alert([msg,...errors].join('\n'))
   else toast(msg)
   resolve(results.map(r=>r.path))
  }
  input.click()
 })
}

function resizePane(element,key,axis,sign,minimum,maximum){
 const handle=document.createElement('div'),vertical=axis==='width'
 handle.className='resizeGrip '+(vertical?'vertical':'horizontal')
 handle.title='Drag to resize · Double-click to reset'
 const set=value=>{
  value=Math.max(minimum,Math.min(maximum(),value))
  element.style.setProperty(axis,value+'px','important')
  if(key==='filmstrip')element.style.setProperty('--film',value+'px')
 }
 const saved=Number(localStorage.getItem('pane-'+key))
 if(saved)set(saved)
 if(sign===1)element.after(handle);else element.before(handle)
 handle.onpointerdown=e=>{
  e.preventDefault();handle.setPointerCapture(e.pointerId)
  const start=vertical?e.clientX:e.clientY,size=element.getBoundingClientRect()[axis]
  handle.onpointermove=ev=>set(size+sign*((vertical?ev.clientX:ev.clientY)-start))
 }
 handle.onlostpointercapture=()=>{handle.onpointermove=null;localStorage.setItem('pane-'+key,parseFloat(element.style[axis]))}
 handle.ondblclick=()=>{localStorage.removeItem('pane-'+key);element.style.removeProperty(axis);element.style.removeProperty('--film')}
 const sync=()=>handle.hidden=element.hidden
 new MutationObserver(sync).observe(element,{attributes:true,attributeFilter:['hidden']});sync()
}
const downloadSide=document.querySelector('#down aside')
if(downloadSide)resizePane(downloadSide,'download','width',1,275,()=>innerWidth*.6)
