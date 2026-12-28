const view=new View($('map')), colors={Adjusted:'#c44b80',Locked:'#7952bb','Garmin / GPS':'#008469',Google:'#2478de',Estimated:'#e68b0c',Unmatched:'#d55243','No time':'#bd4444',Manual:'#0788c9',Existing:'#9255c9'}
let fixed={},tool='select',dragBox=null,previewShift=null,focusId=null,restoreIds=null
let rows=[],visible=[],tracks=[],times={},offsets={},dates={},manual={},meta={},current=null,sel=new Set(),tab='library',projectMap='',src='',out='',recursive=false,back=[],forward=[],dirty=false,version=0,clockTimer,saveTimer,aligning=false,anchor=null,span=null,hover=null,clockBusy=false
const date=t=>new Date(t*1000).toISOString().slice(0,19).replace('T',' '),currentRow=()=>rows.find(r=>r.id===current),url=(r,b=0)=>'preview?uid='+uid+'&i='+r.id+'&big='+b
const dataKeys=['showNames','terrain','zone','force','keep','elev','limit','type','filter','sort','showTimeline','routes','pins']
function projectState(){return {exported,workspaceName:$('workspaceName').value,current,selection:[...sel],tab,syncMode,manualMode,map:projectMap,offsets,dates,manual,meta,fixed,tracks:tracks.map(({pts,allPoints,runs,mask,...t})=>t),settings:Object.fromEntries(dataKeys.map(k=>[k,$(k).type==='checkbox'?$(k).checked:$(k).value]))}}
$('showNames').onchange=()=>{view.showNames=$('showNames').checked;view.draw();saveSoon()}
$('terrain').onchange=()=>{view.terrain=$('terrain').checked;view.releaseTiles();view.draw();saveSoon()}
let exported={}
let saving=Promise.resolve(),revision=0
function saveSoon(){
 if(!uid)return
 dirty=true;revision++;clearTimeout(saveTimer)
 saveTimer=setTimeout(()=>save(true).catch(e=>toast(e.message)),1800)
}
function save(auto=false){
 if(!uid)return
 if(!auto&&edited.size)$('apply').click()
 if(busy){if(auto)saveSoon();return}
 clearTimeout(saveTimer)
 const session=uid
 const write=async()=>{
  if(session!==uid)return
  const rev=revision,project=projectState()
  const path=await api('save',{auto,project})
  if(session!==uid)return
  if($('workspaceName').value===project.workspaceName)$('workspaceName').value=path.split('/').pop().slice(0,-8)
  if(rev===revision)dirty=false
  if(!auto)message('Workspace saved',path)
 }
 saving=saving.catch(()=>{}).then(write)
 return saving
}
async function flushWorkspace(){
 if(edited.size)$('apply').click()
 if(uid&&dirty)await save(true)
 else await saving.catch(()=>{})
}
function snapshot(){return JSON.stringify({offsets,dates,manual,meta,fixed,zone:$('zone').value,force:$('force').checked})}
function remember(){back.push(snapshot());if(back.length>45)back.shift();forward=[]}
function historyStep(a,b){if(!a.length)return;b.push(snapshot());let s=JSON.parse(a.pop());({offsets,dates,manual,meta,fixed}=s);$('zone').value=s.zone;$('force').checked=s.force;clock(true);saveSoon()}
$('undo').onclick=()=>historyStep(back,forward);$('redo').onclick=()=>historyStep(forward,back)
function message(title,msg){$('title').textContent=title;$('message').textContent=msg;$('choices').replaceChildren();$('result').showModal()}
qa('[data-close]').forEach(b=>b.onclick=()=>b.closest('dialog').close())
$('zone').value=Intl.DateTimeFormat().resolvedOptions().timeZone||'UTC'
api('zones').then(z=>options($('zones'),z.map(v=>[v,v])))
$('setup').onclick=$('start').onclick=async()=>{$('src').value=src;$('out').value=out||await api('defaultOutput');$('recursive').checked=recursive;$('dirs').showModal()}
$('browse').onclick=()=>pick('src');$('target').onclick=()=>pick('out')
$('scan').onclick=async()=>{await flushWorkspace();let v=await task('open',{src:$('src').value,out:$('out').value,recursive:$('recursive').checked});$('dirs').close();await initialize(v)}
$('save').onclick=()=>save()
$('resume').onclick=$('open').onclick=async()=>{let path=await chooseServer('workspace');if(path){await flushWorkspace();await initialize(await task('resume',{path}))}}
async function initialize(v){
 unloadMedia();clipboard=null;dirty=false;activeRange='';gesture=panDrag=dragBox=null
 $('choices').replaceChildren();$('tracks').replaceChildren()
 clearTimeout(saveTimer);clearTimeout(clockTimer);version++;uid=v.uid;src=v.source;out=v.out;recursive=v.recursive??$('recursive').checked
 edited.clear();rows=v.items.filter(r=>r.editable);byId=new Map(rows.map(r=>[r.id,r]));let pr=v.project||{}
 $('workspaceName').disabled=false
 $('workspaceName').value=pr.workspaceName||src.split('/').pop()
 $('downloader').hidden=true;$('mapScreen').classList.remove('active')
 exported=pr.exported||{}
 $('which').value='filtered';$('include').value='all'
 fixed=pr.fixed||{};restoreIds=pr.selection||[];previewShift=null;focusId=null;tracks=[];dates=pr.dates||{};offsets=pr.offsets||{};manual=pr.manual||{};meta=pr.meta||{};back=[];forward=[];span=anchor=hover=null;aligning=false;sel.clear();times={}
 for(let [k,v] of Object.entries(pr.settings||{}))if(dataKeys.includes(k)){let el=$(k);el[el.type==='checkbox'?'checked':'value']=v}
 if(!pr.settings){$('type').value=rows.some(jpg)?'jpg':'all';$('filter').value=''}
 $('find').value='';current=pr.current??null
 $('empty').hidden=true;$('layout').hidden=false
 if(v.project){projectMap='';$('namesToggle').hidden=true;$('mapCredit').textContent='';view.map=null;view.releaseTiles();if(pr.map)try{await loadMap(pr.map)}catch(e){toast(e.message)}}
 manualMode=pr.manualMode===true;syncMode=!manualMode&&pr.syncMode===true;await clock(true);switchTab(pr.tab||'library');trackList()
 if(pr.tracks?.length)await importTracks(pr.tracks.map(t=>t.path),pr.tracks)
 let ids=restoreIds.filter(i=>visible.some(r=>r.id===i));if(ids.length){sel=new Set(ids);current=sel.has(pr.current)?pr.current:ids[0];selection(true)}
 restoreIds=null
 if(pr.changed)message('Workspace changes',pr.changed+' missing or changed images. Their saved overrides were skipped.')
 if(!rows.length)toast('No readable photos found.')
 $('statusBar').hidden=false
 if(!v.project&&rows.length)saveSoon()
 channel?.postMessage({uid})
}
async function refreshMaps(){let path=await api('default'),files=await api('maps',{path});$('paths').textContent=path;options($('maps'),files.map(f=>[f,f.split(/[\\/]/).pop()]),files.length?'':'No maps downloaded');if(files.includes(projectMap))$('maps').value=projectMap}
$('reload').onclick=refreshMaps;$('mapPick').onclick=async()=>{await refreshMaps();$('atlas').showModal()}
$('download').onclick=()=>{$('atlas').close();showDownloader()}
$('other').onclick=async()=>{let path=await chooseServer('file');if(path)await loadMap(path)}
$('load').onclick=()=>loadMap($('maps').value)
async function loadMap(path){if(!path)return;view.map=await api('load',{path})
 if(view.map.labels||/ Satellite z[0-9]+[.]pmtiles$/i.test(path))$('terrain').checked=false
 view.terrain=$('terrain').checked

 view.showNames=$('showNames').checked
 $('namesToggle').hidden=!view.map.labels
 $('mapCredit').textContent=view.map.credit?view.map.credit+' · ':''
 view.releaseTiles();view.err=false;projectMap=path;view.fit(view.map.bounds);$('atlas').close();$('mapPick').title=path;saveSoon()}
const jpg=r=>['jpg','jpeg'].includes(r.ext)
let route={pts:[],runs:[]},syncMode=false,manualMode=false
function modePane(on){
 syncMode=on;aligning=on&&tab==='tracking'
 $('autoFit').classList.toggle('active',!on&&!manualMode)
 $('photoFit').classList.toggle('active',on)
 $('manualFit').classList.toggle('active',manualMode)
 $('anchorPane').hidden=!on&&!manualMode
 $('syncText').hidden=!on;$('manualText').hidden=!manualMode
 $('clockPane').hidden=on||manualMode
 showTool()
 selection(false)
}
function chooseMode(mode){
 manualMode=mode==='manual';syncMode=mode==='sync'
 if(manualMode||syncMode)$('routes').checked=true

 hover=null;gesture=null
 if(edited.size)$('apply').click()
 if(manualMode&&['Automatic','Estimated','Google','Garmin / GPS'].includes($('filter').value))$('filter').value=''
 tool=syncMode?'sync':manualMode?'place':'select';recalc();modePane(syncMode);saveSoon()
}
$('autoFit').onclick=()=>chooseMode('auto')
$('photoFit').onclick=()=>chooseMode('sync')
$('manualFit').onclick=()=>chooseMode('manual')
$('releasePin').onclick=()=>assign(undefined)
$('removePin').onclick=()=>assign(null)
$('backShot').onclick=()=>advance(-1);$('forwardShot').onclick=()=>advance(1)
$('showShot').onclick=()=>{if(currentRow())$('big').click()}
function match(r){
 let i=r.id,m=r.m,s=times[i]?.[0];r.pt=null;r.track=null;r.gap=null;r.status=s==null?'No time':'Unmatched'
 if(fixed[i]){r.pt=fixed[i].pt;r.status=fixed[i].locked?'Locked':fixed[i].free?'Manual':'Adjusted';return}
 if(i in manual){if(manual[i]){r.pt=manual[i];r.status='Manual'}return}
 if($('keep').checked&&m.lon!=null&&m.lat!=null){r.pt=[m.lon,m.lat,m.alt];r.status='Existing';return}
 if(manualMode||s==null)return
 let v=at(route,s)
 if(v){r.pt=v.pt;r.track=tracks[v.src];r.gap=v.gap;r.status=v.minute||v.gap>30?'Estimated':r.track.google?'Google':'Garmin / GPS'}
}
function recalc(reset=false,rebuild=true){
 if(rebuild)route=buildRoute(tracks)
 $('curveNote').textContent=route.pts.length.toLocaleString()+' points · '+route.runs.filter(a=>a.length>1).length+' curves · split after 60 min'
 rows.forEach(match);located=rows.filter(r=>r.pt&&moment(r)!=null).sort((a,b)=>moment(a)-moment(b));render(reset);view.draw();timeline()
}
async function clock(reset=false){
 let ticket=++version;clockBusy=true
 try{let v=await api('times',{zone:$('zone').value,force:$('force').checked,offsets,dates})
 if(ticket!==version)return;times=v;clockBusy=false;span=null;filterDates();recalc(reset)}
 catch(e){if(ticket===version){clockBusy=false;times={};recalc();toast('Check camera time zone. '+e.message)}}
}
const fields=['days','hours','mins','secs'],units=[86400,3600,60,1]
function shiftSelected(sign){
 let delta=0
 for(let [j,f] of fields.entries()){let n=Number($(f).value);if(!Number.isFinite(n)||n<0)return toast('Enter positive amounts, then choose Add or Subtract.');delta+=n*units[j]}
 if(!delta||!sel.size)return
 remember();let count=0
 for(let i of sel)if(times[i]){offsets[i]=(offsets[i]||0)+sign*delta;count++}
 clock();saveSoon();toast('Shifted '+count+' photos · '+(sel.size-count)+' missing times')
}
$('addTime').onclick=()=>shiftSelected(1);$('subtract').onclick=()=>shiftSelected(-1)
$('setExact').onclick=()=>{
 if(sel.size!==1||!$('exact').value)return toast('Choose one photo and a date and time.')
 remember();let suffix=(dates[current]||currentRow().m.date||'').match(/[+-]\d\d:\d\d$/)?.[0]||''
 dates[current]=$('exact').value+suffix;delete offsets[current];clock();saveSoon()
}
$('reset').onclick=()=>{remember();for(let i of sel){delete offsets[i];delete dates[i]}clock();saveSoon()}
$('pacific').onclick=()=>{$('zone').value='America/Los_Angeles';$('force').checked=true;clock();saveSoon()}
for(let k of ['zone','force'])$(k).onchange=()=>{clock();saveSoon()}
for(let k of ['keep','elev'])$(k).onchange=()=>{tracks.forEach(segments);trackList();recalc();saveSoon()}

$('add').onclick=async()=>{let paths=await chooseServer('tracks');if(paths.length)await importTracks(paths)}
async function importTracks(paths,old=[]){
 let range=null
 let v=await task('tracks',{paths,range})
 for(let t of v.tracks){let prior=old.find(p=>p.path===t.path)
 if(prior&&String(prior.stamp)!==String(t.stamp))v.errors.push(t.name+' changed since the workspace was saved. Matches recalculated.')
 t.on=prior?.on??true;t.google=prior?.google??t.google;t.allPoints=t.pts
 tracks=tracks.filter(q=>q.path!==t.path);tracks.push(t)}
 if(v.tracks.length&&!old.length)$('routes').checked=true
 filterDates(true);updateTracks();fitRoute()
 let matched=visible.filter(r=>r.pt)
 if(matched.length&&tracks.some(t=>t.google)&&!$('limit').checked){
   let samples=matched.map(r=>[0,...r.pt])
   fitRoute([{pts:samples}]);if(view.z>15){view.z=15;view.draw()}
 }
 if(v.errors.length)message('Recording import',v.errors.join('\n'))
}
let activeRange=''
function filterDates(force=false){
 let start=Infinity,end=-Infinity,first,last
 for(let v of Object.values(times)){
 if(v[2]<start){start=v[2];first=v[4]}
 if(v[3]>end){end=v[3];last=v[5]}}
 let enabled=$('limit').checked
 $('windowDates').textContent=!enabled?'Full recordings':first?first+' through '+last:'No timed photos · uncheck to see all'
 if(!enabled){start=-Infinity;end=Infinity}
 let key=start+'|'+end
 if(!force&&key===activeRange)return
 activeRange=key;span=null;hover=null
 for(let t of tracks){
 let a=t.allPoints;t.pts=a.slice(lower(a,start,p=>p[0]),lower(a,end,p=>p[0]))
 t.minutes=0;t.shared=0;let lastMinute=null,shared=false
 for(let p of t.pts)if(p[5]){t.minutes++;let m=Math.floor(p[0]/60);if(m!==lastMinute)shared=false;else if(!shared){t.shared++;shared=true}lastMinute=m}
 segments(t)}
 trackList()
}
$('limit').onchange=()=>{filterDates(true);recalc();saveSoon()}
function updateTracks(){tracks.sort((a,b)=>Number(a.google)-Number(b.google));span=null;trackList();recalc();saveSoon()}
function trackList(){
 $('recCount').textContent='Recordings ('+tracks.length+')';$('tracks').replaceChildren()
 for(let t of tracks){let el=document.createElement('div'),p=t.pts;el.className='card'
 let seconds=0,km=0,n=0
 for(let a of t.runs)for(let j=1;j<a.length;j++){let q=a[j],r=a[j-1];seconds+=q[0]-r[0];n++;km+=111.2*Math.hypot(q[2]-r[2],(q[1]-r[1])*Math.cos(q[2]*Math.PI/180))}
 el.innerHTML='<label><input type=checkbox '+(t.on?'checked':'')+'>'+esc(t.name)+'</label><small>'+(p.length?date(p[0][0])+' UTC<br>to '+date(p.at(-1)[0])+' UTC<br>':'No fixes in photo dates<br>')+p.length.toLocaleString()+' fixes · '+km.toFixed(1)+' km · '+(seconds/(n||1)).toFixed(1)+'s avg'+(t.minutes?'<br>Minute precision · '+t.shared+' shared times':'')+'</small><div class="row mini"><button>'+(t.google?'Google':'Garmin / GPS')+'</button><button>Fit</button><button>Remove</button></div>'
 el.querySelector('input').onchange=e=>{t.on=e.target.checked;updateTracks()}
 let [a,b,c]=el.querySelectorAll('button');a.title='Switch priority group';a.style.color=t.google?'#80baff':'#79e1bd';a.onclick=()=>{t.google=!t.google;segments(t);updateTracks()};b.onclick=()=>fitRoute([t]);c.onclick=()=>{tracks=tracks.filter(q=>q!==t);updateTracks()};$('tracks').append(el)}
}
const lazy=new IntersectionObserver(entries=>{for(let {target:im,isIntersecting} of entries){if(isIntersecting&&im.isConnected&&!document.hidden&&$('downloader').hidden)im.src=im.dataset.src;else im.removeAttribute('src')}},{rootMargin:'450px'})
let layoutKey='',edited=new Set()
function switchTab(name){
 stopHover()
 if(!$('downloader').hidden){
  $('downloader').hidden=true;$('mapScreen').classList.remove('active')
  $('layout').hidden=!uid;$('empty').hidden=!!uid;$('statusBar').hidden=false
 }
 if(!uid){$('layout').hidden=true;$('empty').hidden=false;return}
 if(name==='library')view.releaseTiles()
 
 if(edited.size)$('apply').click()
 cancelShift();focusId=null;tab=name;tool=name==='tracking'&&syncMode?'sync':manualMode?'place':'select';$('metaPanel').open=name==='library';aligning=syncMode&&name==="tracking";qa('[data-tab]').forEach(b=>b.classList.toggle('active',name===b.dataset.tab))
 for(let id of ['grid','sync','timePanel','box','detail','strip'])$(id).hidden=!({grid:['library'],sync:['tracking'],timePanel:['tracking'],box:['tracking','review'],detail:['library','review'],strip:['review']}[id].includes(name))
 hover=null;gesture=null;panel();render(true);modePane(syncMode);view.draw();timeline()
}
qa('[data-tab]').forEach(b=>b.onclick=()=>switchTab(b.dataset.tab))
for(let k of ['filter','type','find','sort'])$(k).oninput=()=>{if(edited.size)$('apply').click();hover=null;gesture=null;panel();render(true);modePane(syncMode);view.draw();timeline()}
function render(scroll=false){
 visible=rows.filter(r=>($('type').value==='all'||($('type').value==='jpg'?jpg(r):r.ext==='nef'))&&(!$('filter').value||($('filter').value==='Automatic'&&r.track)||r.status===$('filter').value||($('filter').value==='Google'&&r.track?.google))&&r.file.toLowerCase().includes($('find').value.toLowerCase()))
 visible.sort((a,b)=>($('sort').selectedIndex?0:(times[a.id]?.[0]??Infinity)-(times[b.id]?.[0]??Infinity))||a.file.localeCompare(b.file))
 timedRows=visible.filter(r=>moment(r)!=null).sort((a,b)=>moment(a)-moment(b));
 let allowed=new Set(visible.map(r=>r.id));sel=new Set([...sel].filter(i=>allowed.has(i)))
 if(!allowed.has(current))current=sel.size?[...sel][0]:visible[0]?.id??null
 if(!sel.size&&current!=null)sel.add(current)
 let key=uid+tab+visible.map(r=>r.id).join(',')
 if(key!==layoutKey&&!document.hidden&&$('downloader').hidden){
 releaseShots();layoutKey=key
 if(tab!=='tracking'){
 let host=$(tab==='library'?'grid':'strip'),frag=document.createDocumentFragment()
 for(let r of visible){let b=document.createElement('button');b.className='shot';b.dataset.id=r.id
 b.innerHTML='<img alt="" decoding=async><i></i>'+esc(r.name)
 let img=b.firstChild;img.dataset.src=url(r);lazy.observe(img)
 b.oncontextmenu=e=>{if(e.shiftKey){e.preventDefault();groupSelect([r],{shiftKey:true,remove:true})}}
 b.onclick=e=>select(r,e);b.ondblclick=()=>switchTab('review');frag.append(b)}
 host.append(frag);if(!visible.length)host.textContent='No matching photos. Check filters.'}}
 for(let b of qa('.shot')){let r=byId.get(+b.dataset.id);b.querySelector('i').style.background=colors[r.status];b.title=r.file+' · '+r.status}
 selection(scroll)
}
let byId=new Map()
function selection(scroll){
 for(let b of qa('.shot')){b.classList.toggle('sel',sel.has(+b.dataset.id));if(scroll&&+b.dataset.id===current)b.scrollIntoView({block:'nearest',inline:'nearest'})}
 let placed=visible.filter(r=>r.pt).length
 $('footer').textContent=visible.length+' shown · '+sel.size+' selected · '+placed+' placed · '+(visible.length-placed)+' missing · '+visible.filter(r=>fixed[r.id]||r.id in manual).length+' protected'
 showTool();groupInfo()
 updatePool();detail();view.pin=currentRow()?.pt;view.draw();timeline()
}
function select(r,e={}){
 if(!r)return
 if(e.shiftKey&&currentRow()){
 let a=visible.indexOf(currentRow()),b=visible.indexOf(r)
 groupSelect(visible.slice(Math.min(a,b),Math.max(a,b)+1),{ctrlKey:e.ctrlKey},r.id)
 }else groupSelect([r],e,r.id)
}
function advance(step,issue=false){let j=visible.indexOf(currentRow());for(let k=1;k<=visible.length;k++){let r=visible[(j+step*k+visible.length)%visible.length];if(!issue||!r.pt||r.status==='Estimated')return select(r)}toast('No photos needing review')}
$('next').onclick=()=>advance(1);$('prev').onclick=()=>advance(-1);$('missing').onclick=()=>advance(1,true)
$('strip').onwheel=e=>{if(e.deltaY){e.preventDefault();$('strip').scrollLeft+=e.deltaY}}
const metaKeys=['description','tags','rating']
function detail(){
 let r=currentRow()
 $('libraryTime').hidden=tab!=='library'
 $('singleTime').hidden=sel.size!==1
 $('timeTitle').textContent='Capture time · '+sel.size+' selected'
 $('exact').value=(times[current]?.[1]||'').replace(/[+-]\d\d:\d\d$/,'').slice(0,23)
 $('detail').hidden=tab==='tracking'||!r
 if(tab==='tracking'||!r)$('big').removeAttribute('src')
 if(!r){$('selected').textContent='No photo selected';return}
 let time=times[current]?.[1]||'No time',summary=esc(r.name)+'<br>'+esc(r.m.date||'No time')+'<br>→ '+esc(time)+'<br>'+esc(r.status)+(r.track?' · '+esc(r.track.name)+' · '+r.gap.toFixed(1)+'s gap':'')
 if(tab!=='tracking'||document.hidden||!$('downloader').hidden)$('selected').replaceChildren()
 else $('selected').innerHTML='<img style="width:100%;height:'+(aligning||manualMode?175:110)+'px;object-fit:contain" src="'+url(r,1)+'"><br>'+summary+'<br>'+(manualMode?sel.size+' selected':Object.keys(times).length+' timed photos')
 if(fixed[current]?.time!=null)summary+='<br>Route time · '+date(fixed[current].time)+' UTC'
 $('name').textContent=r.name;$('info').innerHTML=summary.slice(summary.indexOf('<br>')+4)+'<br>'+(r.pt?r.pt[1].toFixed(6)+', '+r.pt[0].toFixed(6)+(r.pt[2]!=null?' · '+r.pt[2].toFixed(1)+' m':''):'No location')
 if(tab!=='tracking'&&!document.hidden&&$('downloader').hidden&&$('big').getAttribute('src')!==url(r,1))$('big').src=url(r,1)
 neighborInfo(r)
 $('batch').textContent='Metadata · '+sel.size+' selected';edited.clear()
 for(let k of metaKeys){let values=new Set([...sel].map(i=>({...byId.get(i).m,...meta[i]})[k]??''));$(k).value=values.size===1?[...values][0]:'';$(k).placeholder=values.size>1?'Mixed values':''}
 $('metadata').innerHTML='<small>'+esc([r.m.camera,r.m.lens,r.m.iso?'ISO '+r.m.iso:'',r.issue].filter(Boolean).join(' · '))+'</small>'
}
metaKeys.forEach(k=>$(k).oninput=()=>edited.add(k))
$('apply').onclick=()=>{if(!edited.size)return;remember();for(let i of sel)for(let k of edited)(meta[i]??={})[k]=$(k).value;edited.clear();updatePool();saveSoon();toast('Pending metadata applied')}
$('big').onclick=()=>{$('large').src=url(currentRow(),1);$('zoom').showModal()};$('zoom').onclick=()=>$('zoom').close()
function assign(p){
 if(p===undefined)return revertGroup()
 let ids=[...sel].filter(i=>!fixed[i]?.locked)
 if(!ids.length)return toast('Unlock the selection to change its pins.')
 remember();for(let i of ids){delete fixed[i];manual[i]=p}
 refreshGroup()
}
$('auto').onclick=()=>assign(undefined);$('clear').onclick=()=>assign(null)
function locate(){if(currentRow()?.pt){view.center=project(currentRow().pt);view.draw()}}
$('locate').onclick=locate;$('plus').onclick=()=>view.zoom(1);$('minus').onclick=()=>view.zoom(-1)
$('home').onclick=()=>view.fit(view.map?.bounds||[-180,-75,180,75])
function fitRoute(list=tracks.filter(t=>t.on)){
 let w=180,e=-180,s=90,n=-90
 for(let t of list)for(let [,x,y] of t.pts){w=Math.min(w,x);e=Math.max(e,x);s=Math.min(s,y);n=Math.max(n,y)}
 if(w<=e)view.fit([w,s,e,n]);else locate()
}
$('fit').onclick=()=>fitRoute()
for(let k of ['routes','pins'])$(k).onchange=()=>{view.draw();saveSoon()}
function drawSplineOverlay(c){
 const line=new Path2D(),singles=[],blue='#005CFF'
 for(const a of route.runs){
  if(a.length===1){singles.push([wrapLon(a[0][1]),a[0][2]]);continue}
  let pen=false
  for(let i=0;i<a.length-1;i++){
   const p=a[i],q=a[i+1]
   let [x,y]=view.xy([wrapLon(p[1]),p[2]]),[xx,yy]=view.xy([wrapLon(q[1]),q[2]])
   if(Math.min(x,xx)>view.w+9||Math.max(x,xx)<-9||Math.min(y,yy)>view.h+9||Math.max(y,yy)<-9){pen=false;continue}
   if(!pen)line.moveTo(x,y)
   pen=true
   const steps=clamp(Math.ceil(Math.hypot(x-xx,y-yy)/5),2,256)
   for(let k=1;k<=steps;k++){
    let [u,v]=view.xy(spline(a,i,k/steps))
    if(Math.abs(u-x)>view.scale/2)line.moveTo(u,v)
    else line.lineTo(u,v)
    x=u
   }
  }
 }
 // Project world coordinates into CSS pixels on each paint. Only the display
 // pixel ratio scales the strokes, so width is independent of map zoom.
 c.save()
 c.lineCap='round';c.lineJoin='round'
 c.strokeStyle='rgba(255,255,255,.96)';c.lineWidth=8;c.stroke(line)
 c.strokeStyle=blue;c.lineWidth=5;c.stroke(line)
 for(const pt of singles){
  c.beginPath();c.arc(...view.xy(pt),3.5,0,Math.PI*2)
  c.strokeStyle='white';c.lineWidth=2;c.stroke();c.fillStyle=blue;c.fill()
 }
 c.restore()
}
view.drawHandles=c=>{
 if($('routes').checked)drawSplineOverlay(c)
 function dot(pt,color,size){c.beginPath();c.arc(...view.xy(pt),size,0,7);c.fillStyle=color;c.fill();c.strokeStyle='white';c.lineWidth=1.4;c.stroke()}
 if($('pins').checked){
 for(let r of visible)if(r.pt&&!sel.has(r.id))dot(r.pt,colors[r.status],4)
 for(let i of sel){let r=byId.get(i),p=previewShift?.points.get(i)||r?.pt;if(!p)continue
 dot(p,'#202a37',8);dot(p,previewShift?.points.has(i)?'#ff9334':'#ffcd48',5)}
 }
 if(hover!=null){let v=at(route,hover);if(v)dot(v.pt,'#f04437',9)}
}
async function syncPhoto(time){
 let original=times[current][0]-(offsets[current]||0)
 let delta=Math.round((time-original)*1000000)/1000000
 remember()
 for(let r of rows)if(canSync(r))offsets[r.id]=delta
 await clock();saveSoon()
 toast('Applied '+delta.toFixed(2)+' s to '+rows.filter(canSync).length+' photos · Ctrl+Z to undo')
}
function median(values){
 const a=values.slice().sort((x,y)=>x-y),j=Math.floor(a.length/2)
 return a.length%2?a[j]:(a[j-1]+a[j])/2
}
function placementGroup(){
 const group=[...sel].filter(i=>!fixed[i]?.locked).map(i=>byId.get(i))
 if(!group.length)toast('Select unlocked photos to place.')
 return group
}
function placeSpatial(point){
 const group=placementGroup()
 if(!group.length)return
 const located=group.filter(r=>r.pt)
 let dx=0,dy=0
 if(located.length){
 const origin=located[0].pt[0]
 const middle=origin+median(located.map(r=>wrapLon(r.pt[0]-origin)))
 dx=wrapLon(point[0]-middle)
 dy=point[1]-median(located.map(r=>r.pt[1]))
 }
 const moves=group.map(r=>({id:r.id,time:moment(r)??null,
 pt:r.pt?[wrapLon(r.pt[0]+dx),r.pt[1]+dy,null]:[point[0],point[1],null]}))
 if(moves.some(m=>Math.abs(m.pt[1])>85.05112878))return toast('Move cancelled. Part of the group would leave the map.')
 remember()
 for(const m of moves){
 delete manual[m.id]
 fixed[m.id]={pt:m.pt,time:m.time,free:true,locked:false}
 }
 refreshGroup()
 const unplaced=group.length-located.length
 toast('Placed '+group.length+' off path'+(unplaced&&group.length>1?' · '+unplaced+' without prior positions placed at the click':'')+(sel.size>group.length?' · '+(sel.size-group.length)+' locked skipped':''))
}
function pathPlacement(hits){
 const group=placementGroup()
 if(!group.length)return
 const stamps=group.map(moment)
 if(stamps.some(t=>t==null))return toast('Each photo needs a time for path placement. Set missing times in Library.')
 const mid=median(stamps)
 function applyPass(h){
 const moves=group.map((r,i)=>{
 const time=h.time+(stamps[i]-mid)
 return {id:r.id,time,pt:at(route,time)?.pt}
 })
 const missing=moves.filter(m=>!m.pt).length
 if(missing)return toast('Move cancelled. '+missing+' would fall in a gap or outside the route.')
 remember()
 for(const m of moves){
 delete manual[m.id]
 fixed[m.id]={pt:m.pt,time:m.time,locked:false}
 }
 refreshGroup()
 toast('Placed '+moves.length+' on path · Median '+local(h.time)+(sel.size>moves.length?' · '+(sel.size-moves.length)+' locked skipped':''))
 }
 // Collapse adjacent portions of one pass, retaining distinct visits at crossings.
 const candidates=[]
 for(const h of hits){
 if(h.dist>hits[0].dist+3)break
 if(!candidates.some(v=>Math.abs(v.time-h.time)<20))candidates.push(h)
 }
 if(candidates.length===1)return applyPass(candidates[0])
 message('Place on path','This spot has several nearby passes. Choose the time for the group median.')
 for(const h of candidates){
 const b=document.createElement('button')
 b.textContent=local(h.time)+' · '+tracks[h.src].name
 b.onclick=()=>{$('result').close();applyPass(h)}
 $('choices').append(b)
 }
}


view.onclick=p=>{
 view.pin=currentRow()?.pt
 if(!currentRow()||clockBusy)return
 if(tool==='place')return placeSpatial(p)
 if(tool!=='sync'&&tool!=='path'){view.draw();return}
 if(tool==='sync'&&!canSync(currentRow()))return toast('Choose an automatic, timed reference. Revert protected positions first.')
 if(!$('routes').checked)return toast('Enable Route in View first')
 let hits=nearestPasses(route,q=>view.xy(q),p)
 if(!hits.length)return toast('Click closer to a route line')
 if(tool==='path')return pathPlacement(hits)
 let used=[];message('Synchronize from '+currentRow().name,'Choose a pass in UTC. Apply the offset to '+rows.filter(canSync).length+' automatic or unmatched photos, including hidden files. Protected photos stay fixed.')
 for(let h of hits){
 if(used.some(s=>Math.abs(h.time-s)<20))continue
 used.push(h.time)
 let b=document.createElement('button'),delta=h.time-times[current][0]+(offsets[current]||0)
 b.textContent=date(h.time)+' UTC · '+tracks[h.src].name+' · '+(delta>=0?'+':'')+delta.toFixed(2)+' s'
 b.onclick=async()=>{$('result').close();await syncPhoto(h.time)};$('choices').append(b)}
}
function nearest(list,t,key){
 let j=lower(list,t,key)
 if(!j)return list[0]
 if(j===list.length)return list[j-1]
 return t-key(list[j-1])<=key(list[j])-t?list[j-1]:list[j]
}
function neighborInfo(r){
 let b=$('neighbor');b.hidden=true;$('nearInfo').textContent=''
 if(r.pt||!times[r.id])return
 let t=times[r.id][0],other=nearest(located,t,moment),fix=nearest(route.pts,t,q=>q[0])
 let point=other?.pt||fix?.slice(1,4)
 if(!point)return
 let delta=(other?moment(other):fix[0])-t
 b.hidden=false;$('nearInfo').textContent=(other?other.name:'Nearest GPS fix')+' · '+Math.round(Math.abs(delta))+' s '+(delta<0?'earlier':'later')
 b.onclick=()=>{remember();delete fixed[r.id];manual[r.id]=point.slice();recalc();saveSoon()}
}
function moment(r){return fixed[r.id]?.time??times[r.id]?.[0]}
function canSync(r){
 return !!r&&!!times[r.id]&&!fixed[r.id]&&!(r.id in manual)&&r.status!=='Existing'
}
function movable(r){
 return r&&moment(r)!=null&&!fixed[r.id]?.locked&&!fixed[r.id]?.free&&!(r.id in manual)&&r.status!=='Existing'&&(!manualMode||r.status==='Adjusted')
}
function groupInfo(){
 let items=[...sel].map(i=>byId.get(i)).filter(Boolean),n=items.filter(movable).length
 $('moveCount').textContent=n+'/'+items.length+' movable'
 $('slide').disabled=!n||!route.pts.length||clockBusy
 $('lockGroup').disabled=!items.some(r=>r.pt&&moment(r)!=null&&!fixed[r.id]?.locked&&r.status!=='Existing')
 $('unlockGroup').disabled=!items.some(r=>fixed[r.id]?.locked)
 $('revertGroup').disabled=!items.some(r=>fixed[r.id]||r.id in manual)
}
function groupSelect(list,e={},preferred){
 if(!list.length)return
 if(edited.size)$('apply').click()
 let next=e.shiftKey||e.ctrlKey||e.metaKey?new Set(sel):new Set()
 for(let r of list){
 if(e.remove||((e.ctrlKey||e.metaKey)&&next.has(r.id)))next.delete(r.id)
 else next.add(r.id)
 }
 if(!next.size){sel.clear();current=null}
 else{sel=next;current=sel.has(preferred)?preferred:sel.has(current)?current:[...sel][0]}
 focusId=null;hover=null;selection(true)
}
function refreshGroup(){
 if(edited.size)$('apply').click()
 if(['Automatic','Estimated','Google','Garmin / GPS','Adjusted','Locked','Manual','Unmatched'].includes($('filter').value))$('filter').value=''
 recalc(false,false);saveSoon()
}
function revertGroup(){
 if(!sel.size)return
 remember()
 for(let i of sel){delete fixed[i];delete manual[i]}
 refreshGroup()
}
$('revertGroup').onclick=revertGroup
$('lockGroup').onclick=()=>{
 remember()
 for(let i of sel){
 let r=byId.get(i)
 if(!r.pt||r.status==='Existing'||moment(r)==null||fixed[i]?.locked)continue
 fixed[i]={pt:r.pt.slice(),time:moment(r),locked:true,prior:fixed[i]||null}
 }
 refreshGroup()
}
$('unlockGroup').onclick=()=>{
 remember()
 for(let i of sel)if(fixed[i]?.locked){
 let prior=fixed[i].prior
 if(prior)fixed[i]=prior
 else delete fixed[i]
 }
 refreshGroup()
}
let spacePan=false,panDrag=null
function panning(){return spacePan||tool==='pan'}
function showTool(){
 const active=panning()?'pan':tool
 $('syncTool').hidden=!aligning
 for(const [id,mode] of [['pickTool','select'],['syncTool','sync'],['panTool','pan'],['pointTool','place'],['pathTool','path']])$(id).classList.toggle('active',active===mode)
 $('placeTool').classList.toggle('active',active==='place'||active==='path')
 $('placeTool').textContent=tool==='path'?'Place on path ▾':'Place ▾'
 $('map').style.cursor=panning()?'grab':'crosshair'
 $('line').style.cursor=panning()?'grab':'crosshair'
 $('hint').textContent=active==='pan'?'Drag map or timeline to pan':active==='select'?'Shift + left adds · Shift + right removes · Hold Space to pan':active==='sync'?'Click the route to sync a reference photo':active==='path'?'Click the route to move the group median in time · Tab advances':'Click to move the group together · Tab advances'
}
for(let [id,k] of [['pickTool','select'],['pointTool','place'],['pathTool','path'],['syncTool','sync'],['panTool','pan']]){
 $(id).onclick=()=>{
 tool=k;$('placeMenu').open=false
 if(k==='path'||k==='sync')$('routes').checked=true
 if(k==='select'){$('pins').checked=true;if(tab==='review'){$('showTimeline').checked=true;panel()}}
 showTool();view.draw();timeline()
 }
}
const mapCanvas=$('map')
function mapPoint(e){let r=mapCanvas.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]}
function mapDrag(e){
 if(panDrag){
 e.stopImmediatePropagation()
 const p=mapPoint(e),g=panDrag
 view.center=g.center.map((v,i)=>clamp(v-(p[i]-g.p[i])/view.scale,0,1));view.draw()
 return
 }
 if(!dragBox)return
 e.stopImmediatePropagation()
 let [x,y]=mapPoint(e),a=dragBox,b=$('marquee')
 b.hidden=false
 b.style.borderColor=a.remove?'#e94545':'#075aea'
 b.style.background=a.remove?'#ee393930':'#3d91ff36'
 Object.assign(b.style,{left:Math.min(x,a.x)+'px',top:Math.min(y,a.y)+'px',width:Math.abs(x-a.x)+'px',height:Math.abs(y-a.y)+'px'})
}
mapCanvas.addEventListener('pointerdown',e=>{
 if(e.button===1||panning()&&e.button===0&&!e.shiftKey||spacePan&&e.button===0){
 e.preventDefault();e.stopImmediatePropagation();document.activeElement?.blur()
 mapCanvas.setPointerCapture(e.pointerId)
 panDrag={p:mapPoint(e),center:view.center.slice()};mapCanvas.style.cursor='grabbing';return
 }
 if(!(e.shiftKey&&(e.button===0||e.button===2))&&!(tool==='select'&&e.button===0))return
 document.activeElement?.blur();e.stopImmediatePropagation();mapCanvas.setPointerCapture(e.pointerId)
 let [x,y]=mapPoint(e);dragBox={x,y,ctrlKey:e.ctrlKey||e.metaKey,shiftKey:e.shiftKey,remove:e.button===2}
},true)
mapCanvas.addEventListener('pointermove',mapDrag,true)
mapCanvas.addEventListener('pointercancel',()=>{panDrag=dragBox=null;$('marquee').hidden=true;showTool()},true)
mapCanvas.addEventListener('pointerup',e=>{
 if(panDrag){e.stopImmediatePropagation();panDrag=null;showTool();return}
 if(!dragBox)return
 e.stopImmediatePropagation();let [x,y]=mapPoint(e),g=dragBox
 $('marquee').hidden=true;dragBox=null
 let click=Math.hypot(x-g.x,y-g.y)<5,hits=[]
 for(let r of visible)if(r.pt){
 let [u,v]=view.xy(r.pt)
 if(click?Math.hypot(x-u,y-v)<12:u>=Math.min(x,g.x)&&u<=Math.max(x,g.x)&&v>=Math.min(y,g.y)&&v<=Math.max(y,g.y))hits.push([r,Math.hypot(x-u,y-v)])
 }
 if(click)hits.sort((a,b)=>a[1]-b[1])
 if(click&&g.shiftKey)hits=hits.filter(([r])=>sel.has(r.id)===g.remove)
 groupSelect((click?hits.slice(0,1):hits).map(q=>q[0]),g)
},true)
function stopSpacePan(){
 if(!spacePan)return
 spacePan=false;showTool()
}
window.addEventListener('keyup',e=>{if(e.code==='Space'||e.key===' ')stopSpacePan()})
window.addEventListener('blur',stopSpacePan)
function navKey(e){
 if(!uid||document.querySelector('dialog[open]')||e.ctrlKey||e.altKey||e.metaKey)return false
 const el=e.target
 if(el.isContentEditable||el.matches('textarea,select,input:not([type=range]):not([type=checkbox])'))return false
 if(e.key==='Tab'){
 e.preventDefault();advance(e.shiftKey?-1:1);return true
 }
 if((e.code==='Space'||e.key===' ')&&tab!=='library'){
 e.preventDefault()
 if(!spacePan){spacePan=true;showTool()}
 return true
 }
 return false
}

function previewMove(seconds){
 if(clockBusy||!route.pts.length)return
 let points=new Map(),missing=0
 for(let id of sel){
 let r=byId.get(id);if(!movable(r))continue
 let result=at(route,moment(r)+seconds)
 if(result)points.set(id,result.pt)
 else missing++
 }
 previewShift={seconds,points,missing}
 $('shiftRead').textContent=(seconds>0?'+':'')+seconds+' s'
 $('moveCount').textContent=missing?missing+' in gaps':points.size+' moving'
 $('moveCount').style.color=missing?'#ff916c':'#b6e5a1'
 view.pin=null;view.draw();timeline()
}
function cancelShift(){
 previewShift=null;$('slide').value=0;$('shiftRead').textContent='0 s';$('moveCount').style.color=''
 view.pin=currentRow()?.pt;groupInfo();view.draw();timeline()
}
function commitMove(){
 let m=previewShift
 if(!m||!m.seconds||!m.points.size||m.missing){
 if(m?.missing)toast('Move cancelled. '+m.missing+' would fall outside the recorded route or into a gap.')
 cancelShift();return
 }
 remember()
 for(let [id,pt] of m.points)fixed[id]={pt,time:moment(byId.get(id))+m.seconds,locked:false}
 cancelShift();refreshGroup()
}
$('slide').oninput=()=>previewMove(Math.round(+$('slide').value*+$('reach').value/1000))
$('slide').onchange=commitMove
$('slide').onpointercancel=cancelShift
function keyMove(e){
 if(tab==='library'||$('timePanel').hidden||document.querySelector('dialog[open]'))return false
 if(e.key==='Escape'){gesture=null;cancelShift();return true}
 if(!['ArrowUp','ArrowDown'].includes(e.key)||e.altKey||e.ctrlKey||e.metaKey)return false
 if(e.target!==$('slide')&&/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))return false
 if($('slide').disabled||gesture)return false
 e.preventDefault()
 previewMove((e.key==='ArrowDown'?1:-1)*Number($('nudge').value))
 commitMove();return true
}


const line=$('line')
let timedRows=[],located=[],gesture=null,formatter,zoneName
function panel(){
 $('timelineToggle').hidden=tab!=='review'
 $('timePanel').hidden=!(tab==='tracking'||tab==='review'&&$('showTimeline').checked)
}
$('showTimeline').onchange=()=>{hover=null;gesture=null;panel();timeline();view.draw();saveSoon()}
function local(t){
 if(zoneName!==$('zone').value)try{
 formatter=new Intl.DateTimeFormat('en-US',{timeZone:$('zone').value,month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZoneName:'short'})
 zoneName=$('zone').value
 }catch{formatter=null}
 return formatter?formatter.format(t*1000):date(t)+' UTC'
}
function timeX(t){return 10+(t-span[0])/(span[1]-span[0])*(line.clientWidth-20)}
function lineTime(x){return span[0]+(x-10)/(line.clientWidth-20)*(span[1]-span[0])}
function timeline(){
 if($('timePanel').hidden||!line.clientWidth)return
 let w=line.clientWidth,h=line.clientHeight,c=line.getContext('2d'),d=devicePixelRatio
 line.width=w*d;line.height=h*d;c.scale(d,d);c.font='13px Segoe UI'
 let bounds=[]
 if(timedRows.length)bounds.push(moment(timedRows[0]),moment(timedRows.at(-1)))
 if(route.pts.length)bounds.push(route.pts[0][0],route.pts.at(-1)[0])
 if(!bounds.length){$('range').textContent='Waiting for timed photos or tracks';return}
 if(!span){let l=Math.min(...bounds),r=Math.max(...bounds),pad=Math.max(10,(r-l)*.04);span=[l-pad,r+pad]}
 let [l,r]=span
 $('range').textContent=hover!=null?local(hover):local(l)+' – '+local(r)
 c.fillStyle='#273338';c.fillRect(10,2,w-20,32)
 c.save();c.beginPath();c.rect(10,2,w-20,33);c.clip()
 // Use the same priority and time breaks as the map.
 for(let a of route.runs){
 let start=0
 for(let i=0;i<a.length;i++){
 if(i+1<a.length&&a[i][6]===a[i+1][6])continue
 let left=timeX(a[start][0]),right=timeX(a[Math.min(i+1,a.length-1)][0])
 c.fillStyle=tracks[a[i][6]]?.google?'rgba(86,161,255,.55)':'rgba(56,205,148,.55)'
 c.fillRect(left,2,Math.max(1,right-left),32);start=i+1
 }}
 let bins=new Map(),high=[]
 for(let q of timedRows){
 let chosen=sel.has(q.id),dt=previewShift?.points.has(q.id)?previewShift.seconds:0
 let x=timeX(moment(q)+dt);if(x<7||x>w-7)continue
 if(chosen)high.push(x)
 else{let k=Math.floor(x/2)*2;bins.set(k,(bins.get(k)||0)+1)}
 }
 for(let [x,n] of bins){
 c.fillStyle='#bcd5d9';c.fillRect(x,6,2,24)
 c.fillStyle='rgba(2,14,25,'+Math.min(.99,.4+.19*Math.log2(n))+')';c.fillRect(x,6,2,24)
 }
 for(let x of high){c.fillStyle='#142e36';c.fillRect(x-2,2,5,32);c.fillStyle=previewShift?'#ff9849':'#ffdb64';c.fillRect(x-1,2,3,32)}
 if(gesture?.kind==='box'){
 let g=gesture,x=Math.min(g.x,g.end),width=Math.abs(g.x-g.end)
 c.fillStyle='#95d8ff44';c.fillRect(x,2,width,32);c.strokeStyle='white';c.strokeRect(x,2,width,32)
 }
 if(hover!=null){c.fillStyle='#ff594e';c.fillRect(timeX(hover)-1,1,2,34)}
 c.restore();c.fillStyle='#c5d3d5'
 let count=Math.max(2,Math.floor(w/150))
 for(let j=0;j<=count;j++){
 let t=l+(r-l)*j/count;c.textAlign=j===0?'left':j===count?'right':'center'
 let label=local(t).replace(/ [A-Z]{2,5}$/,'')
 if(r-l<86400)label=label.split(', ').at(-1)
 c.fillText(label,timeX(t),49)
 }
}
new ResizeObserver(timeline).observe(line)
let hoverTimer,pendingHover
function stopHover(){
 clearTimeout(hoverTimer);hoverTimer=pendingHover=null
}
function hoverPhoto(r){
 if(!r){stopHover();displayHover(null);return}
 pendingHover=r
 if(!hoverTimer)hoverTimer=setTimeout(()=>{
  const row=pendingHover
  stopHover();displayHover(row)
 },50)
}
function displayHover(r){
 if(document.hidden||!$('downloader').hidden||!uid)return
 if(focusId===(r?.id??null))return
 focusId=r?.id??null
 let q=r||currentRow();if(!q)return
 if(tab==='review'){
 $('big').src=url(q,1);$('name').textContent=q.name
 $('info').textContent=r?local(moment(q))+' · '+q.status:''
 if(!r)detail()
 }else if(tab==='tracking'){
 if(!r)detail()
 else $('selected').innerHTML='<img style="width:100%;height:130px;object-fit:contain" src="'+url(q)+'"><br>'+esc(q.name)+'<br>'+esc(local(moment(q)))
 }
}
function scrub(x){
 if(!span||x<10||x>line.clientWidth-10){
 hover=null;hoverPhoto(null);view.pin=currentRow()?.pt;timeline();view.draw();return
 }
 hover=lineTime(x)
 if(!edited.size)hoverPhoto(nearest(timedRows,hover,moment))
 view.pin=null;timeline();view.draw()
}
line.onwheel=e=>{
 e.preventDefault();if(!span||gesture)return
 let t=lineTime(e.offsetX),k=e.deltaY>0?1.3:.77
 if((span[1]-span[0])*k>1&&(span[1]-span[0])*k<2e10)span=span.map(v=>t+(v-t)*k)
 scrub(e.offsetX)
}
line.oncontextmenu=e=>e.preventDefault()
line.onpointerdown=e=>{
 if(!span||(e.button===2&&!e.shiftKey))return
 document.activeElement?.blur();e.preventDefault();line.setPointerCapture(e.pointerId)
 let x=e.offsetX,t=lineTime(x),q=nearest(timedRows,t,moment)
 let onSelected=[...sel].some(i=>{let r=byId.get(i);return movable(r)&&Math.abs(timeX(moment(r))-x)<=5})
 let kind=spacePan||e.button===1||e.altKey?'pan':e.shiftKey?'box':tool==='pan'||e.offsetY>35?'pan':onSelected&&!e.ctrlKey&&!e.shiftKey&&!e.metaKey?'move':'box'
 if(e.shiftKey&&kind==='box'){
 let choices=timedRows.filter(r=>sel.has(r.id)===(e.button===2)&&Math.abs(timeX(moment(r))-x)<=6)
 q=nearest(choices,t,moment)||q
 }
 gesture={kind,x,end:x,s:span.slice(),q,remove:e.button===2,ctrlKey:e.ctrlKey||e.metaKey,shiftKey:e.shiftKey}
 hover=null;hoverPhoto(null)
}
line.onpointermove=e=>{
 let g=gesture
 if(!g)return panning()?scrub(-1):scrub(e.offsetX)
 g.end=e.offsetX;let delta=(g.end-g.x)*(g.s[1]-g.s[0])/(line.clientWidth-20)
 if(g.kind==='pan')span=g.s.map(t=>t-delta)
 if(g.kind==='move'&&Math.abs(g.end-g.x)>2)previewMove(Math.round(delta))
 else timeline()
}
line.onpointerleave=()=>{if(!gesture)scrub(-1)}
line.onpointercancel=()=>{gesture=null;cancelShift();scrub(-1)}
line.onpointerup=e=>{
 let g=gesture;gesture=null;if(!g)return
 let delta=e.offsetX-g.x
 if(Math.abs(delta)<=2){
 cancelShift()
 if(g.q&&g.kind!=='pan')groupSelect([g.q],g,g.q.id)
 }else if(g.kind==='move'){previewMove(Math.round(delta*(g.s[1]-g.s[0])/(line.clientWidth-20)));commitMove()}
 else if(g.kind==='box'){
 let a=lineTime(g.x),b=lineTime(e.offsetX)
 groupSelect(timedRows.filter(r=>(moment(r)-a)*(moment(r)-b)<=0),g)
 }
 view.pin=currentRow()?.pt;view.draw();timeline()
}
$('fitTime').onclick=()=>{span=null;timeline()}
$('zoomGroup').onclick=()=>{
 const group=timedRows.filter(r=>sel.has(r.id))
 if(!group.length)return toast('Select photos with capture times.')
 const l=moment(group[0]),r=moment(group.at(-1)),pad=Math.max(30,(r-l)*.2)
 span=[l-pad,r+pad];timeline()
}
$('reach').onchange=$('nudge').onchange=()=>$('slide').focus({preventScroll:true})
document.addEventListener('pointerdown',e=>{if(!$('placeMenu').contains(e.target))$('placeMenu').open=false;if(!$('mapOptions').contains(e.target))$('mapOptions').open=false})



function updatePool(){
 const {data,gps}=payload()
 const scope={selected:'selected',filtered:'filtered',library:'directory'}[$('which').value]
 const subset={all:'',changed:' · new changes',gps:' · with GPS',side:' · with XMP'}[$('include').value]
 $('pool').textContent=data.items.length+' ready · '+gps+' GPS · '+(data.mode==='jpeg'?'XMP + JPEG':'XMP')+' · '+scope+subset
 $('process').textContent='Process ('+data.items.length+')'
}
function exportPatch(r){
 const patch={...meta[r.id]}
 if(r.pt&&r.status!=='Existing'){
  patch.lon=r.pt[0];patch.lat=r.pt[1];patch.alt=$('elev').checked?r.pt[2]??null:null
 }
 if(r.id in manual&&!manual[r.id]&&r.m.lat!=null)Object.assign(patch,{lat:null,lon:null,alt:null})
 return patch
}
function signature(r,patch){
 const edits=[]
 for(const key of Object.keys(patch).sort()){
  const value=patch[key]??'',original=r.m[key]??''
  if(String(value)!==String(original))edits.push([key,value])
 }
 if(offsets[r.id]||dates[r.id])edits.push(['time',times[r.id]?.[1]??null,dates[r.id],offsets[r.id]])
 return JSON.stringify(edits)
}
function payload(){
 const mode=$('mode').value,scope=$('which').value,include=$('include').value
 const list=scope==='library'?rows:scope==='selected'?visible.filter(r=>sel.has(r.id)):visible
 const items=[],sent=new Map()
 let gps=0,unsupported=0
 for(const r of list){
  if(mode==='jpeg'&&!jpg(r)){unsupported++;continue}
  const patch=exportPatch(r)
  const hasGPS=('lat' in patch?patch.lat!=null&&patch.lon!=null:r.m.lat!=null&&r.m.lon!=null)
  if(include==='gps'&&!hasGPS||include==='side'&&!r.side)continue
  const current=signature(r,patch)
  if(include==='changed'&&current===(exported[r.id]?.[mode]??'[]'))continue
  sent.set(r.id,current)
  items.push({id:r.id,patch})
  if(hasGPS)gps++
 }
 let text=items.length+' of '+list.length+' photos · '+gps+' with GPS'
 if(unsupported)text+=' · '+unsupported+' non-JPEG skipped'
 if(!list.length)text+=scope==='selected'?' · Select photos in Library first.':' · No photos in this scope.'
 else if(!items.length&&unsupported===list.length)text+=' · Choose XMP only.'
 else if(!items.length)text+=' · Choose All to export these photos again.'
 $('count').textContent=text
 $('go').disabled=!items.length
 return {data:{mode,items,zone:$('zone').value,force:$('force').checked,offsets,dates},sent,gps}
}
$('mode').onchange=$('which').onchange=$('include').onchange=updatePool
$('process').onclick=()=>{if(!uid)return toast('Open a directory first');if(previewShift)return toast('Finish the current move first.');if(clockBusy)return toast('Wait for clock matching or check the time zone')
 if(edited.size)$('apply').click()
 $('summary').textContent=out;updatePool();$('export').showModal()}
$('go').onclick=async()=>{
 const {data,sent}=payload()
 if(!data.items.length)return
 $('export').close();await save(true)
 const v=await task('export',data)
 for(const id of v.completed)(exported[id]??={})[data.mode]=sent.get(id)
 updatePool()
 let warning=''
 if(v.completed.length){
  dirty=true
  try{await save(true)}catch(e){warning='\nCould not save export history: '+e.message}
 }
 message('Export complete',v.photos+' JPEG copies · '+v.sidecars+' XMP · '+v.errors.length+' errors\n'+v.path+warning+'\n'+v.errors.slice(0,10).join('\n'))
}
let clipboard=null
document.addEventListener('keydown',e=>{
 if(!$('downloader').hidden||navKey(e)||keyMove(e))return
 if(e.target===$('slide')&&e.ctrlKey&&['z','y'].includes(e.key.toLowerCase())){e.preventDefault();$(e.key.toLowerCase()==='z'?'undo':'redo').click();return}
 if(document.querySelector('dialog[open]')||!uid||/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))return
 let k=e.key.toLowerCase()
 if(e.ctrlKey){
 if(['s','z','y','a','c','v'].includes(k))e.preventDefault()
 if(k==='s')save();if(k==='z')$('undo').click();if(k==='y')$('redo').click()
 if(k==='a'){sel=new Set(visible.map(r=>r.id));selection(false)}
 if(tab==='library'&&k==='c'&&currentRow()){let r=currentRow();clipboard={...r.m,...meta[current],location:r.pt,offset:offsets[current]||0};toast('Copied '+r.name)}
 if(tab==='library'&&k==='v'&&clipboard){
 message('Paste to '+sel.size+' photos','Choose fields to replace')
 for(let f of ['location','offset',...metaKeys])if(clipboard[f]!=null)$('choices').insertAdjacentHTML('beforeend','<label><input type=checkbox value="'+f+'">'+f+'</label>')
 let b=document.createElement('button');b.textContent='Paste';$('choices').append(b);b.onclick=()=>{remember();for(let el of qa('#choices input:checked'))for(let i of sel){let f=el.value;if(f==='offset')offsets[i]=clipboard.offset;else if(f==='location'){if(!fixed[i]?.locked){delete fixed[i];manual[i]=clipboard.location}}else(meta[i]??={})[f]=clipboard[f]}
 $('result').close();clock();saveSoon()}}
 return}
 if(k==='arrowright'||k==='arrowleft'||k==='n'){e.preventDefault();advance(k==='arrowleft'||e.shiftKey?-1:1,k==='n')}
 if(k==='r')assign(undefined);if(k==='f')locate()
})
window.addEventListener('pagehide',()=>{if(uid&&dirty&&!busy)navigator.sendBeacon('api',new Blob([JSON.stringify({uid,op:'save',auto:true,project:projectState()})],{type:'application/json'}))})

function releaseShots(){
 lazy.disconnect()
 for(const im of qa('.shot img'))im.removeAttribute('src')
 $('grid').replaceChildren();$('strip').replaceChildren();layoutKey=''
}
function unloadMedia(){
 stopHover()
 releaseShots();view.releaseTiles()
 $('big').removeAttribute('src');$('large').removeAttribute('src')
 $('selected').replaceChildren()
 line.width=line.height=1
}
$('zoom').onclose=()=>$('large').removeAttribute('src')
const channel=typeof BroadcastChannel==='function'?new BroadcastChannel('fieldmark-editor'):null
if(channel)channel.onmessage=e=>{
 if(uid&&uid!==e.data.uid){
  clearTimeout(saveTimer);uid='';dirty=false;unloadMedia()
  location.reload()
 }
}
document.addEventListener('visibilitychange',()=>{
 if(document.hidden){
  if(edited.size)$('apply').click()
  if(dirty&&!busy)save(true).catch(e=>toast(e.message))
  unloadMedia()
 }else if(uid&&$('downloader').hidden){
  focusId=null;render(true);view.draw();timeline()
  if($('zoom').open&&currentRow())$('large').src=url(currentRow(),1)
 }
})
function showDownloader(){
 if(edited.size)$('apply').click()
 const frame=$('downloader')
 if(!frame.hasAttribute('src'))frame.src='/downloader/'
 $('empty').hidden=$('layout').hidden=$('statusBar').hidden=true
 frame.hidden=false
 qa('[data-tab]').forEach(b=>b.classList.remove('active'))
 $('mapScreen').classList.add('active')
 unloadMedia()
}
$('mapScreen').onclick=showDownloader
$('workspaceName').onchange=saveSoon
$('workspaceName').onkeydown=e=>{if(e.key==='Enter')e.target.blur()}
$('clearWorkspace').onclick=async()=>{
 if(busy)return toast('Wait for the current task to finish.')
 if(!confirm('Save pending edits and clear the current workspace? Your files will stay on disk.'))return
 await flushWorkspace()
 await api('clear')
 uid='';dirty=false;unloadMedia();location.reload()
}
$('uploadMap').onclick=async()=>{
 const files=await uploadFiles('file')
 if(files.length){
  await refreshMaps()
  const base=files.find(p=>!p.endsWith('.labels.pmtiles'))
  if(base)await loadMap(base)
 }
}
resizePane($('sync'),'tracking','width',1,285,()=>innerWidth*.66)
resizePane($('detail'),'details','width',-1,270,()=>innerWidth*.66)
resizePane($('big'),'preview','height',1,120,()=>innerHeight*.72)
resizePane($('selected'),'trackingPreview','height',1,140,()=>innerHeight*.72)
resizePane($('strip'),'filmstrip','height',-1,95,()=>innerHeight*.45)
resizePane($('charts'),'timeline','height',-1,50,()=>innerHeight*.35)

$('storage').onclick=()=>{
 const box=document.createElement('dialog')
 box.className='serverPicker'
 box.innerHTML='<h2>Server files</h2><div class="row"><select><option value="saves">Workspaces</option><option value="tracks">Trackers</option><option value="maps">Maps</option><option value="output">Exports</option><option value="cache">Cache</option></select><button class="up">↑ Up</button><button class="refresh">Refresh</button></div><p></p><div class="entries"></div><p role="status"></p><button class="done">Done</button>'
 const find=s=>box.querySelector(s),folder=find('select'),entries=find('.entries'),status=find('[role=status]')
 let seq=0,page
 async function load(path){
  const n=++seq,area=folder.value
  entries.replaceChildren();status.textContent='Loading…';find('.up').disabled=true
  try{
   const data=await api('manage',{area,path})
   if(n!==seq)return
   page=data;find('p').textContent=data.path;find('.up').disabled=!data.parent
   for(const item of data.items){
    const full=data.path+'/'+item.name
    const row=document.createElement('div'),title=document.createElement(item.folder?'button':'span'),del=document.createElement('button')
    row.className='fileRow';title.textContent=(item.folder?'▸  ':'')+item.name
    if(item.folder)title.onclick=()=>load(full)
    else title.title=size(item.size)
    del.className='trash';del.title='Delete '+item.name;del.setAttribute('aria-label',del.title)
    del.innerHTML='<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 9v9m4-9v9"/></svg>'
    del.onclick=async()=>{
     if(!confirm('Permanently delete '+full+(item.folder?' and all its contents':'')+'?'))return
     try{await api('remove',{area,path:full,stamp:item.stamp});if(n===seq)load(data.path)}
     catch(e){status.textContent=e.message}
    }
    row.append(title,del);entries.append(row)
   }
   status.textContent=data.items.length?'':'Empty folder'
  }catch(e){status.textContent=e.message}
 }
 folder.onchange=()=>load();find('.up').onclick=()=>load(page.parent)
 find('.refresh').onclick=()=>load(page?.path);find('.done').onclick=()=>box.close()
 box.onclose=()=>box.remove();document.body.append(box);box.showModal();load()
}
