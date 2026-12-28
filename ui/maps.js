const presets=[
 ['Singapore',[103.57,1.13,104.12,1.50]],['Southern California',[-120.75,32.45,-114.10,35.90]],
 ['California Central Coast',[-122.25,34.20,-119,37.55]],['San Francisco Bay Area',[-123.30,36.85,-121.15,38.75]],
 ['Seattle Metropolitan Area',[-122.75,47.05,-121.75,48.10]],['Tokyo Metropolitan Area',[138.9,35.1,140.55,36.3]],['World overview',[-180,-85,180,85]]]
api('default').then(p=>{if(!$('output').value)$('output').value=p})
const view=new View($('map')),keys=['west','south','east','north']
let bounds=[],result
function invalidate(){$('metrics').hidden=true;$('download').disabled=true;result=null}
function box(b){let [w,s,e,n]=b;return [[w,s],[e,s],[e,n],[w,n]]}
function show(rings,name,fit=true){
 invalidate();view.city=null;view.locationLabels=name&&name!=='World overview'&&fit&&rings.length===1&&rings[0].length===4?[[name,(rings[0][0][0]+rings[0][2][0])/2,(rings[0][0][1]+rings[0][2][1])/2]]:[];view.rings=rings;view.verts=[];if(name)$('name').value=name
 bounds=[180,90,-180,-90]
 for(let r of rings)for(let [x,y] of r){bounds[0]=Math.min(x,bounds[0]);bounds[1]=Math.min(y,bounds[1]);bounds[2]=Math.max(x,bounds[2]);bounds[3]=Math.max(y,bounds[3])}
 keys.forEach((k,i)=>$(k).value=bounds[i].toFixed(6))
 $('area').textContent=rings.length+' polygon'+(rings.length===1?'':'s')
 if(fit)view.fit(bounds);view.draw()
}
function mode(m){
 view.mode=m;view.verts=[];view.canvas.style.cursor=m==='pan'?'grab':'crosshair'
 for(let k of ['pan','box','polygon'])$(k).classList.toggle('active',m===k)
 $('back').hidden=$('finish').hidden=m!=='polygon'
 $('hint').textContent=m==='box'?'Drag two corners. Hold Shift to pan.':m==='polygon'?'Click the outline, then Finish shape. Hold Shift to pan.':'Drag inside to move. Drag handles to resize. Shift-drag to pan.'
 view.draw()
}
for(let k of ['pan','box','polygon'])$(k).onclick=()=>mode(k)
function custom(r){$('preset').value='';$('country').value='';show([r],'Custom area',false);mode('pan')}
view.onbox=([a,b],[x,y])=>custom(box([Math.min(a,x),Math.min(b,y),Math.max(a,x),Math.max(b,y)]))
view.onclick=p=>{if(view.mode==='polygon'){view.verts.push(p);invalidate();view.draw()}}
$('back').onclick=()=>{view.verts.pop();view.draw()}
$('finish').onclick=()=>view.verts.length<3?toast('Add at least three points.'):custom(view.verts)
$('plus').onclick=()=>view.zoom(1);$('minus').onclick=()=>view.zoom(-1);$('world').onclick=()=>view.fit([-180,-76,180,76])
$('fit').onclick=()=>view.fit(bounds)
$('setBounds').onclick=()=>{
 let b=keys.map(k=>Number($(k).value))
 if(!(b[0]<b[2]&&b[1]<b[3]&&b[0]>=-180&&b[2]<=180&&b[1]>=-90&&b[3]<=90))return toast('Use west < east and south < north.')
 custom(box(b));view.fit(b)
}
options($('preset'),presets.map((p,i)=>[String(i),p[0]]),'Custom area')
view.ready=items=>options($('country'),items.map(([name],j)=>[String(j),name]).sort((a,b)=>a[1].localeCompare(b[1])),'Select country…')
$('country').onchange=()=>{if(!$('country').value)return;let [n,p]=view.world[+$('country').value];$('preset').value='';mode('pan');show(p.map(a=>a[0]),n)}
$('preset').onchange=()=>{if(!$('preset').value)return;let [name,b]=presets[+$('preset').value];$('country').value='';mode('pan');show([box(b)],name);if(name==='World overview')$('high').value=6;detail()}
function detail(){
 invalidate();let v=+$('high').value
 if(!$('satOptions').hidden){
 $('detail').textContent=$('source').value==='planetarble'?'Planetarble · NASA Blue Marble. Regional overview only. For buildings, choose custom imagery.':'Use a raster PMTiles file or range URL. Start with a small area at high zoom.'
 return
 }
 $('detail').textContent=$('source').value==='terrain'?'Global terrain archive. Shown as elevation colors.':v===15?'Individual buildings where mapped. Best for small areas.':v>=12?'Street and neighborhood detail.':v>=8?'Regional roads and towns.':'Low-detail overview.'
}
for(let k of ['low','high']){options($(k),Array.from({length:21},(_,i)=>[i,i]));$(k).onchange=detail}
$('source').onchange=()=>{
 let v=$('source').value;$('sourceBox').hidden=['streets','terrain','planetarble'].includes(v)
 $('satOptions').hidden=!['planetarble','satellite'].includes(v)
 $('high').value=v==='terrain'?12:15;detail()
}
$('names').onchange=()=>{$('nameSource').hidden=!$('names').checked;invalidate()}
$('vector').oninput=$('vector').onchange=invalidate
$('vectorPick').onclick=()=>pick('vector','file')
$('url').oninput=invalidate;$('url').onchange=invalidate
$('browse').onclick=()=>pick('url','file');$('choose').onclick=()=>pick('output')
$('estimate').onclick=async()=>{
 if(view.verts.length)return toast('Finish drawing your polygon first.')
 invalidate()
 let source=$('sourceBox').hidden?$('source').value:$('url').value.trim()
 if(!source)throw Error('Choose an archive or HTTPS address.')
 let satellite=!$('satOptions').hidden
 result=await task('estimate',{source,satellite,labels:satellite&&$('names').checked,labelSource:$('vector').value.trim(),rings:view.rings,low:+$('low').value,high:+$('high').value},true)
 $('metrics').hidden=false;$('metrics').innerHTML='<h2>'+size(result.bytes)+'</h2><p class="small">'+size(result.transfer)+' transfer · '+result.tiles.toLocaleString()+' tiles<br>Zoom '+result.low+'–'+result.high+' · '+result.requests.toLocaleString()+' read groups</p>'
 if(result.labels)$('metrics').append('Includes '+size(result.labels)+' of labels')
 $('download').disabled=false;$('download').scrollIntoView({block:'nearest'})
}
$('download').onclick=async()=>{
 if(!$('output').value&&!await pick('output'))return
 let name=$('name').value+($('source').value==='terrain'?' Terrain':!$('satOptions').hidden?' Satellite':'')
 let p=await task('download',{name,out:$('output').value},true)
 $('path').textContent=p;$('result').showModal()
}
$('copy').onclick=async()=>{await navigator.clipboard.writeText($('path').textContent);$('copy').textContent='Copied'}
$('done').onclick=()=>$('result').close()
$('low').value=0;$('high').value=15;$('preset').value='1';$('preset').onchange()
window.onbeforeunload=e=>{if(busy){e.preventDefault();e.returnValue=''}}

let cityDir=''
$('findTown').onclick=async()=>{
 let query=$('town').value.trim();if(query.length<2)return toast('Enter at least two letters.')
 if(!$('output').value&&!await pick('output'))return
 if(cityDir!==$('output').value){
 await task('mapcities',{out:$('output').value});cityDir=$('output').value
 }
 let items=await api('towns',{query}),el=$('resultList');el.replaceChildren()
 for(let [n,lat,lon] of items){
 let b=document.createElement('button');b.textContent=n+' · '+lat.toFixed(3)+', '+lon.toFixed(3)
 b.onclick=()=>{let dy=0.14,dx=dy/Math.max(.1,Math.cos(lat*Math.PI/180));custom(box([Math.max(-180,lon-dx),Math.max(-85,lat-dy),Math.min(180,lon+dx),Math.min(85,lat+dy)]));view.city=[n,lat,lon];$('name').value=n;view.fit(bounds);el.replaceChildren()}
 el.appendChild(b)}
 if(!items.length)el.textContent='No matches.'
}
$('town').onkeydown=e=>{if(e.key==='Enter')$('findTown').click()}
function rectangle(){
 let a=view.rings[0]
 return view.rings.length===1&&a?.length===4&&a[0][1]===a[1][1]&&a[0][0]===a[3][0]&&a[2][0]===a[1][0]&&a[2][1]===a[3][1]
}
function grips(){
 let [l,b]=view.xy(bounds.slice(0,2)),[r,t]=view.xy(bounds.slice(2))
 return [[l,t,'nw'],[r,t,'ne'],[r,b,'se'],[l,b,'sw'],[(l+r)/2,t,'n'],[r,(t+b)/2,'e'],[(l+r)/2,b,'s'],[l,(t+b)/2,'w']]
}
view.drawHandles=c=>{
 if(!rectangle()||view.mode!=='pan')return
 c.fillStyle='white';c.strokeStyle='#086a4c';c.lineWidth=2
 for(let [x,y] of grips()){c.fillRect(x-5,y-5,10,10);c.strokeRect(x-5,y-5,10,10)}
}
view.hitBox=([x,y])=>{
 if(!rectangle())return
 let pts=grips(),hit=pts.find(([a,b])=>Math.abs(a-x)<10&&Math.abs(b-y)<10)
 let side=hit?.[2]||(x>pts[0][0]&&x<pts[2][0]&&y>pts[0][1]&&y<pts[2][1]?'move':null)
 return side?{side,start:bounds.slice()}:null
}
view.dragBox=({side,start},[x,y],[x0,y0])=>{
 let [w,s,e,n]=start
 if(side==='move'){
  let dx=clamp(x-x0,-180-w,180-e),dy=clamp(y-y0,-85.051-s,85.051-n)
  w+=dx;e+=dx;s+=dy;n+=dy
 }else{
  if(side.includes('w'))w=Math.min(x,e-.00001)
  if(side.includes('e'))e=Math.max(x,w+.00001)
  if(side.includes('n'))n=Math.max(y,s+.00001)
  if(side.includes('s'))s=Math.min(y,n-.00001)
 }
 $('preset').value='';$('country').value='';show([box([w,s,e,n])],null,false)
}
view.canvas.addEventListener('pointermove',e=>{
 if(view.mode!=='pan')return
 let side=view.track?.region?.side||view.hitBox([e.offsetX,e.offsetY])?.side
 view.canvas.style.cursor=side==='move'?'move':side?side+'-resize':'grab'
})
mode('pan')
