// Fix layout: UTC seconds, longitude, latitude, altitude, segment, minute precision, recording index.
function lower(a,t,key){let lo=0,hi=a.length;while(lo<hi){let m=(lo+hi)>>1;if(key(a[m])<t)lo=m+1;else hi=m}return lo}
function segments(t){
 let runs=[],a,last
 for(let fix of t.pts){
  let p=fix.slice()
  if(!last||p[0]-last[0]>3600){a=[];runs.push(a)}
  else p[1]+=360*Math.round((last[1]-p[1])/360)
  a.push(p);last=p
 }
 t.runs=runs
}
function buildRoute(list){
 const points=new Map(),gps=[]
 for(let [idx,t] of list.entries())if(t.on&&!t.google)for(let p of t.pts){
  if(!points.has(p[0])){points.set(p[0],[...p.slice(0,6),idx]);gps.push(p[0])}
 }
 gps.sort((a,b)=>a-b)
 for(let [idx,t] of list.entries())if(t.on&&t.google)for(let p of t.pts){
  if(points.has(p[0]))continue
  let j=lower(gps,p[0],x=>x)
  if(j&&j<gps.length&&gps[j]-gps[j-1]<=60)continue
  points.set(p[0],[...p.slice(0,6),idx])
 }
 const route={pts:[...points.values()].sort((p,q)=>p[0]-q[0])}
 segments(route);return route
}
const wrapLon=x=>x>=-180&&x<=180?x:((x+180)%360+360)%360-180
// Nonuniform, shape-preserving Hermite slopes. Time is linear within each interval.
function spline(a,i,u){
 let p=a[i],q=a[i+1],h=q[0]-p[0]
 function axis(k){
  const slope=j=>(a[j+1][k]-a[j][k])/(a[j+1][0]-a[j][0])
  function tangent(j){
   if(!j||j===a.length-1)return slope(i)
   let l=slope(j-1),r=slope(j)
   if(l*r<=0)return 0
   let left=a[j][0]-a[j-1][0],right=a[j+1][0]-a[j][0]
   return 3*(left+right)/((2*right+left)/l+(right+2*left)/r)
  }
  return p[k]+(q[k]-p[k])*u*u*(3-2*u)+h*u*(1-u)*((1-u)*tangent(i)-u*tangent(i+1))
 }
 return [wrapLon(axis(1)),axis(2),p[3]!=null&&q[3]!=null?p[3]+u*(q[3]-p[3]):null]
}
function at(t,s){
 let a=t.runs[lower(t.runs,s,a=>a.at(-1)[0])]
 if(!a||s<a[0][0])return
 let j=lower(a,s,p=>p[0]),q=a[j]
 if(q[0]===s)return {pt:[wrapLon(q[1]),q[2],q[3]],gap:0,minute:q[5],src:q[6]}
 let p=a[j-1],gap=q[0]-p[0],u=(s-p[0])/gap
 return {pt:spline(a,j-1,u),gap,minute:p[5]||q[5],src:p[5]?p[6]:q[5]?q[6]:u<.5?p[6]:q[6]}
}
// Minimize projected distance on the same curve used for photo placement.
// Search within each interval to retain distinct passes at crossings.
function nearestPasses(route,xy,point){
 let [x,y]=xy(point),hits=[]
 for(let a of route.runs){
  for(let i=0;i<a.length-1;i++){
   let p=a[i],q=a[i+1],u=xy([wrapLon(p[1]),p[2]]),v=xy([wrapLon(q[1]),q[2]])
   if(Math.abs(p[1]-q[1])<180&&Math.abs(wrapLon(p[1])-wrapLon(q[1]))<180&&
     (x<Math.min(u[0],v[0])-35||x>Math.max(u[0],v[0])+35||y<Math.min(u[1],v[1])-35||y>Math.max(u[1],v[1])+35))continue
   function distance(r){let [l,m]=xy(spline(a,i,r));return Math.hypot(x-l,y-m)}
   let best=0,d=distance(0)
   for(let k=1;k<=12;k++){let nd=distance(k/12);if(nd<d){d=nd;best=k/12}}
   let lo=Math.max(0,best-1/12),hi=Math.min(1,best+1/12)
   for(let k=0;k<32;k++){
    let l=(2*lo+hi)/3,r=(lo+2*hi)/3
    if(distance(l)<distance(r))hi=r;else lo=l
   }
   let f=(lo+hi)/2
   if(distance(f)<d){best=f;d=distance(f)}
   if(d<=35){let time=p[0]+best*(q[0]-p[0]);hits.push({time,dist:d,...at(route,time)})}
  }
 }
 return hits.sort((a,b)=>a.dist-b.dist)
}
