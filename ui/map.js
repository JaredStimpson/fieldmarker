// PMTiles is indexed by the Python host. Decode Mapbox Vector Tiles locally, without a CDN.
function mvt(data){
 const dec=new TextDecoder()
 function fields(bytes){
 let p=0,m={}
 function v(){let n=0,s=1;for(let i=0;i<10;i++){if(p>=bytes.length)throw Error('Invalid tile');let b=bytes[p++];n+=(b&127)*s;if(b<128)return n;s*=128}throw Error('Bad varint')}
 while(p<bytes.length){let t=v(),id=t>>3,w=t&7,b
 if(w===0)b=v()
 else if(w===2){let n=v();b=bytes.subarray(p,p+n);p+=n}
 else if(w===1||w===5){let a=new DataView(bytes.buffer,bytes.byteOffset+p);b=w===1?a.getFloat64(0,true):a.getFloat32(0,true);p+=w===1?8:4}
 else throw Error('Invalid wire type')
 ;(m[id]||(m[id]=[])).push(b)}
 return m}
 function ints(a){let list=[],n=0,s=1;for(let b of a||[]){n+=(b&127)*s;if(b<128){list.push(n);n=0;s=1}else s*=128}return list}
 let all=[]
 for(let l of fields(data)[3]||[]){
 let a=fields(l),name=dec.decode(a[1][0]),extent=a[5]?.[0]||4096
 let keys=(a[3]||[]).map(b=>dec.decode(b)),vals=(a[4]||[]).map(b=>{let f=fields(b);return f[1]?dec.decode(f[1][0]):Object.values(f)[0]?.[0]})
 for(let f of a[2]||[]){
 let g=fields(f),tags=ints(g[2]?.[0]),m=Object.create(null)
 for(let j=0;j<tags.length;j+=2)m[keys[tags[j]]]=vals[tags[j+1]]
 let type=g[3]?.[0],nums=ints(g[4]?.[0]),x=0,y=0,pts=[],path=new Path2D()
 for(let j=0;j<nums.length;){
 let a=nums[j++],cmd=a&7,n=a>>>3
 if(cmd===7){path.closePath();continue}
 if(n>nums.length||![1,2].includes(cmd))break
 for(let k=0;k<n;k++){
 let u=nums[j++],v=nums[j++];x+=(u>>>1)^-(u&1);y+=(v>>>1)^-(v&1)
 let X=x/extent,Y=y/extent
 if(cmd===1)path.moveTo(X,Y);else path.lineTo(X,Y)
 pts.push([X,Y])
 }}
 if(pts.length)all.push({name,m,type,path,pts})
 }}
 return all
}
function tileCanvas(items,z,namesOnly=false){
 let cn=document.createElement('canvas');cn.width=cn.height=namesOnly?1:768
 let c=cn.getContext('2d'),labels=[]
 c.scale(768,768);c.lineCap='round';c.lineJoin='round'
 const rank=f=>({earth:0,landcover:1,landuse:2,natural:2,park:2,water:3,waterway:3,buildings:4,building:4,roads:5,transportation:5,boundaries:6,boundary:6}[f.name]??7)
 for(let f of items.sort((a,b)=>rank(a)-rank(b))){
 let {type,path,name,m,pts}=f,k=m.kind||m.class||'',r=rank(f)
 if(!namesOnly&&type===3){
 c.fillStyle=r===0?'#f7f5ec':r===3?'#a7d2df':r===4?'#d5cec2':/wood|park|garden|grass|forest|nature|tree|green|recreation|scrub|golf/.test(k)?'#caddbd':/sand|beach/.test(k)?'#f8e6bf':/industrial|commercial/.test(k)?'#e9e4df':r<3?'#eeeede':'transparent'
 c.fill(path,'evenodd')
 if(r===4){c.strokeStyle='#beb9b0';c.lineWidth=.45/512;c.stroke(path)}
 }else if(!namesOnly&&type===2&&[3,5,6,7].includes(r)){
 let major=/major|highway|primary|trunk|motorway/.test(k),minor=/path|rail|track|foot|cycle/.test(k)
 let w=r===6?1.2:r===3?1.6:minor?1.15:major?(z>12?6:3):z>=14?4:1.6
 if(r===5&&!minor){c.lineWidth=(w+1.4)/512;c.strokeStyle='#c8c6bd';c.stroke(path)}
 c.lineWidth=w/512;c.strokeStyle=r===6?'#9a92a0':r===3?'#8dbfd3':minor?'#b89e84':major?'#f5c575':r===5?'#fff':'#bbc0b9'
 if(r===6||minor)c.setLineDash([4/512,3/512]);c.stroke(path);c.setLineDash([])
 }
 let text=m['name:en']||m.name_en||m.name||m.addr_housenumber||m.housenumber
 if(text&&(type===1||type===2&&z>10&&r===5)){
 let p=pts[pts.length>>1];if(p[0]<0||p[1]<0||p[0]>1||p[1]>1)continue
 let score=/place/.test(name)?100-(+m.min_zoom||0):r===5?50:r===4?5:20
 labels.push([p[0],p[1],String(text),score])
 }}
 return {cn,labels}
}
const project=([x,y])=>[(x+180)/360,(1-Math.asinh(Math.tan(Math.max(-85.0511287,Math.min(85.0511287,y))*Math.PI/180))/Math.PI)/2]
const unproject=([x,y])=>[x*360-180,Math.atan(Math.sinh(Math.PI*(1-2*y)))*180/Math.PI]
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x))
class View{
 constructor(canvas){
 this.canvas=canvas;this.c=canvas.getContext('2d');this.z=1;this.center=[.5,.45];this.cache=new Map();this.pins=[];this.rings=[];this.mode='pan';this.labels=[];this.track=null
 let point=e=>{let r=canvas.getBoundingClientRect();this.w=r.width;this.h=r.height;return [e.clientX-r.left,e.clientY-r.top]}
 canvas.onwheel=e=>{e.preventDefault();this.zoom(e.deltaY<0?.5:-.5,point(e))}
 canvas.onpointerdown=e=>{if(e.button===2)return;canvas.setPointerCapture(e.pointerId);let p=point(e);this.track={p,world:this.at(p),center:this.center,mode:e.button===1||e.shiftKey?'pan':this.mode,drag:false}
 if(this.hitBox&&this.mode==='pan'&&e.button===0&&!e.shiftKey){
 let hit=this.hitBox(p)
 if(hit)this.track.region=hit
 }
 if(this.pin&&Math.hypot(...this.xy(this.pin).map((v,i)=>v-p[i]))<22)this.track.mode='move'}
 canvas.oncontextmenu=e=>e.preventDefault()
 canvas.onpointermove=e=>{
 let p=point(e),t=this.track
 if(t){
 let dx=p[0]-t.p[0],dy=p[1]-t.p[1];if(Math.hypot(dx,dy)>3)t.drag=true
 if(t.region){if(t.drag)this.dragBox(t.region,this.at(p),t.world)}
 else if(t.mode==='pan')this.center=t.center.map((q,i)=>clamp(q-(i?dy:dx)/this.scale,0,1))
 if(t.mode==='box')this.temp=[t.world,this.at(p)]
 if(t.mode==='move')this.pin=this.at(p)
 this.draw()
 }
 $('readout').textContent='z'+this.z.toFixed(1)+'   '+this.at(p).reverse().map(v=>v.toFixed(5)).join(', ')
 }
 canvas.onpointercancel=()=>{this.track=null;this.temp=null;this.draw()}
 canvas.onpointerup=e=>{let t=this.track;this.track=null;this.temp=null;if(!t)return
 let v=this.at(point(e))
 if(t.region){if(t.drag)this.dragBox(t.region,v,t.world)}
 else if(t.mode==='box'&&t.drag)this.onbox?.(t.world,v)
 else if(t.mode==='move'||!t.drag)this.onclick?.(v)
 this.draw()}
 new ResizeObserver(()=>this.draw()).observe(canvas)
 this.isEditor=!!$('layout')
 if(!this.isEditor){
  api('regions').then(a=>{this.regions=a;this.draw()})
  this.loadWorld()
 }
 }
 loadWorld(){
  if(this.world||this.worldTask)return
  const controller=this.worldTask=new AbortController()
  api('world',{},controller.signal).then(data=>{
   if(controller.signal.aborted)return
   this.world=data;this.draw();this.ready?.(data)
  }).catch(e=>{if(!controller.signal.aborted)toast(e.message)})
 }
 get scale(){return 512*2**this.z}
 xy(v){let [x,y]=project(v);return [(x-this.center[0])*this.scale+this.w/2,(y-this.center[1])*this.scale+this.h/2]}
 at(p){return unproject(p.map((v,i)=>clamp(this.center[i]+(v-(i?this.h:this.w)/2)/this.scale,0,1)))}
 zoom(d,p){let a=p?project(this.at(p)):null;this.z=clamp(this.z+d,0,21)
 if(a)this.center=a.map((v,i)=>clamp(v-(p[i]-(i?this.h:this.w)/2)/this.scale,0,1))
 this.draw()}
 fit(bounds){let [w,s,e,n]=bounds,a=project([w,n]),b=project([e,s])
 this.center=a.map((v,i)=>(v+b[i])/2)
 this.z=clamp(Math.log2(Math.min((this.canvas.clientWidth||790)/Math.max(.000001,b[0]-a[0]),(this.canvas.clientHeight||550)/Math.max(.000001,b[1]-a[1]))/610),0,18);this.draw()}
 releaseTiles(){
  if(this.isEditor){
   this.worldTask?.abort();this.worldTask=null;this.world=null
  }
  this.requests?.abort()
  this.requests=new AbortController()
  for(const cache of [this.cache,this.labelCache]){
   if(!cache)continue
   for(const tile of cache.values())this.dispose(tile)
   cache.clear()
  }
  this.cache=new Map();this.labelCache=new Map()
  this.canvas.width=this.canvas.height=1
 }
 dispose(tile){
  if(!tile?.cn)return
  if(tile.cn.close)tile.cn.close()
  else tile.cn.width=tile.cn.height=1
 }
 async fetchTile(id,z,x,y,namesOnly=false){
 const {signal}=this.requests??=new AbortController()
 let cache=namesOnly?this.labelCache:this.cache,map=this.map
 try{
 let r=await fetch('tile?z='+z+'&x='+x+'&y='+y+'&v='+map.key+(namesOnly?'&labels=1':''),{signal})
 if(r.status===204){cache.set(id,null);return}
 if(!r.ok)throw Error((await r.json()).error)
 if(namesOnly||map.type===1)cache.set(id,tileCanvas(mvt(new Uint8Array(await r.arrayBuffer())),z,namesOnly))
 else{
 let im=await createImageBitmap(await r.blob())
 if(signal.aborted){im.close();return}
 if(this.terrain){
 let c=document.createElement('canvas');c.width=im.width;c.height=im.height
 let g=c.getContext('2d');g.drawImage(im,0,0);let img=g.getImageData(0,0,c.width,c.height),d=img.data
 for(let i=0;i<d.length;i+=4){let h=d[i]*256+d[i+1]+d[i+2]/256-32768,v=clamp(Math.sqrt(Math.max(0,h)/4200),0,1)
 d[i]=h<0?125:112+140*v;d[i+1]=h<0?170:160+70*v;d[i+2]=h<0?190:116+80*v}
 g.putImageData(img,0,0);im.close();im=c}
 cache.set(id,{cn:im,labels:[]})
 }
 }catch(e){if(signal.aborted)return;cache.set(id,null);if(!this.err)toast('Map tile: '+e.message);this.err=true}
 finally{
  if(signal.aborted)this.dispose(cache.get(id))
  else{
   while(cache.size>78){const oldest=cache.keys().next().value;this.dispose(cache.get(oldest));cache.delete(oldest)}
   this.draw()
  }
 }
 }
 draw(){if(this.frame)return;this.frame=requestAnimationFrame(()=>{this.frame=0;this.paint()})}
 paint(){
 let {canvas,c}=this,w=this.w=canvas.clientWidth,h=this.h=canvas.clientHeight
 if(!w||!h||document.hidden)return
 let ratio=Math.min(2,devicePixelRatio);canvas.width=w*ratio;canvas.height=h*ratio;c.scale(ratio,ratio)
 c.fillStyle='#a9cfda';c.fillRect(0,0,w,h)
 const ring=(a)=>{c.beginPath();for(let p of a)c.lineTo(...this.xy(p));c.closePath();c.fill();c.stroke()}
 if(!this.map||this.z<5)this.loadWorld()
 if(this.world&&(!this.map||this.z<5)){
 c.fillStyle='#eef0df';c.strokeStyle='#9caea1';c.lineWidth=.75
 for(let [country,polys] of this.world)for(let poly of polys)ring(poly[0])
 if(!this.map&&this.regions){
 let placed=[];c.textAlign='center';c.textBaseline='middle';c.lineJoin='round'
 for(let [label,[w0,s0,e0,n0],country,area] of this.regions){
 if(country&&this.z>4||!country&&this.z<3)continue
 let [x,y]=this.xy([(w0+e0)/2,(s0+n0)/2]);if(x<0||x>w||y<0||y>h)continue
 c.font=country?'bold 13px Segoe UI, sans-serif':'12px Segoe UI, sans-serif'
 let half=c.measureText(label).width/2+7
 if((e0-w0)*this.scale/360<half*.8||placed.some(([u,v,d])=>Math.abs(u-x)<d+half&&Math.abs(v-y)<22))continue
 placed.push([x,y,half]);c.lineWidth=3;c.strokeStyle='#ffffffd0';c.strokeText(label,x,y);c.fillStyle='#324b49';c.fillText(label,x,y)
 }
 if(this.city){let [n,lat,lon]=this.city,[x,y]=this.xy([lon,lat]);c.fillStyle='#c74328';c.beginPath();c.arc(x,y,5,0,7);c.fill();c.strokeText(n,x,y-18);c.fillText(n,x,y-18)}
 }
 }
 if(!this.map&&this.locationLabels){c.textAlign='center';c.textBaseline='middle';c.font='bold 13px Segoe UI, sans-serif';for(let [label,lon,lat] of this.locationLabels){let [x,y]=this.xy([lon,lat]);if(x<0||x>w||y<0||y>h)continue;c.lineWidth=3;c.strokeStyle='#ffffffe0';c.strokeText(label,x,y);c.fillStyle='#304645';c.fillText(label,x,y)}}
 if(this.map){
 let z=clamp(Math.floor(this.z),this.map.low,this.map.high),n=2**z,s=this.scale/n,l=this.center[0]*n-w/2/s,t=this.center[1]*n-h/2/s,labels=[],found=0,loading=0
 if(s>=70&&(Math.ceil(w/s)+1)*(Math.ceil(h/s)+1)<76){
 for(let x=Math.max(0,Math.floor(l));x<Math.min(n,l+w/s);x++)for(let y=Math.max(0,Math.floor(t));y<Math.min(n,t+h/s);y++){
 let id=[z,x,y].join('/'),tile=this.cache.get(id)
 if(tile===undefined){this.cache.set(id,false);this.fetchTile(id,z,x,y);loading++;continue}
 if(!tile){if(tile===false)loading++;continue}
 found++;let dx=(x-l)*s,dy=(y-t)*s
 c.drawImage(tile.cn,dx,dy,s+.5,s+.5)
 for(let [u,v,str,score] of tile.labels)labels.push([dx+u*s,dy+v*s,str,score])
 }}
 if(this.map.labels&&this.showNames){
 const level=clamp(Math.floor(this.z),this.map.labels.low,this.map.labels.high)
 const count=2**level,side=this.scale/count,left=this.center[0]*count-w/2/side,top=this.center[1]*count-h/2/side
 if((Math.ceil(w/side)+1)*(Math.ceil(h/side)+1)<76){
 for(let x=Math.max(0,Math.floor(left));x<Math.min(count,left+w/side);x++)
 for(let y=Math.max(0,Math.floor(top));y<Math.min(count,top+h/side);y++){
 const id=[level,x,y].join('/'),tile=this.labelCache.get(id)
 if(tile===undefined){this.labelCache.set(id,false);this.fetchTile(id,level,x,y,true)}
 if(tile)for(let [u,v,str,score] of tile.labels)labels.push([(x-left+u)*side,(y-top+v)*side,str,score])
 }
 }
 }
 let boxes=[];c.textAlign='center';c.textBaseline='middle';c.lineJoin='round'
 for(let [x,y,str,rank] of labels.sort((a,b)=>b[3]-a[3])){
 if(x<0||x>w||y<0||y>h||boxes.length>220)continue
 c.font=rank>65?'600 14px Segoe UI, sans-serif':'12px Segoe UI, sans-serif'
 let half=c.measureText(str).width/2+6
 if(boxes.some(([a,b,d])=>Math.abs(b-y)<18&&Math.abs(a-x)<d+half))continue
 boxes.push([x,y,half]);c.lineWidth=3;c.strokeStyle='#ffffffee';c.strokeText(str,x,y);c.fillStyle='#354448';c.fillText(str,x,y)
 }
 if(!found){c.font='bold 14px sans-serif';c.fillStyle='#233';c.fillText(loading?'Loading tiles…':'No tiles here · use Fit map or choose another file',w/2,45)}
 }
 c.lineWidth=2;c.fillStyle='#07826530';c.strokeStyle='#087358'
 for(let r of this.rings)ring(r)
 if(this.drawHandles)this.drawHandles(c)
 if(this.temp){let [[a,b],[x,y]]=this.temp;ring([[a,b],[a,y],[x,y],[x,b]])}
 if(this.verts?.length){ring(this.verts);for(let p of this.verts){c.fillStyle='#087358';c.beginPath();c.arc(...this.xy(p),4,0,7);c.fill()}}
 for(let p of this.pins){let [x,y]=this.xy(p);if(x<0||x>w||y<0||y>h)continue;c.fillStyle='#175e64';c.strokeStyle='white';c.lineWidth=1.5;c.beginPath();c.arc(x,y,5,0,7);c.fill();c.stroke()}
 if(this.pin){let [x,y]=this.xy(this.pin);c.translate(x,y);c.fillStyle='#c74328';c.strokeStyle='white';c.lineWidth=2;c.beginPath();c.moveTo(0,0);c.bezierCurveTo(-26,-35,26,-35,0,0);c.fill();c.stroke();c.beginPath();c.arc(0,-17,4,0,7);c.fillStyle='white';c.fill()}
 }
}
