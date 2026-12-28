"""PMTiles v3 byte-range reader and regional extractor. No external commands."""
import bisect, functools, json, gzip, struct, math, re, datetime, urllib.request, urllib.error, io, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
def project(lon,lat):
    return ((lon+180)/360,(1-math.asinh(math.tan(math.radians(max(-85.05112878,min(lat,85.05112878)))))/math.pi)/2)
def hilbert(z,x,y):
    n=1<<z;d=(n*n-1)//3;s=n>>1
    while s:
        a,b=int(bool(x&s)),int(bool(y&s));d+=s*s*((3*a)^b)
        if b==0:
            if a:x,y=s-1-x,s-1-y
            x,y=y,x
        s>>=1
    return d
def inside(x,y,ring):
    c=False;x1,y1=ring[-1]
    for x2,y2 in ring:
        if (y2>y)!=(y1>y) and x<(x1-x2)*(y-y2)/(y1-y2)+x2:c=not c
        x1,y1=x2,y2
    return c
def coverage(rings,zmin,zmax):
    # Recursively cover each intersecting map tile, collapsing full Hilbert subtrees.
    regions=[]
    for ring in rings:
        pts=[project(*p) for p in ring]
        if len(pts)<3:continue
        edges=list(zip(pts,pts[1:]+pts[:1]))
        regions.append((pts,edges))
    if not regions:raise ValueError('Select a region first.')
    intervals=[]
    def walk(x,y,z,reg):
        u=1<<z;l=x/u;r=(x+1)/u;t=y/u;b=(y+1)/u
        keep=[];full=False
        for pts,edges in reg:
            e=[(a,c) for a,c in edges if not (max(a[0],c[0])<l or min(a[0],c[0])>r or max(a[1],c[1])<t or min(a[1],c[1])>b) and
               abs((c[0]-a[0])*((t+b)/2-a[1])-(c[1]-a[1])*((l+r)/2-a[0])) <= (abs(c[0]-a[0])+abs(c[1]-a[1]))/(2*u)+1e-15]
            if e:keep.append((pts,e))
            elif inside((l+r)/2,(t+b)/2,pts):full=True;break
        if not full and not keep:return
        if z>=zmin:
            v=hilbert(z,x,y);intervals.append((v,v+1))
        if z==zmax:return
        if full:
            for j in range(max(z+1,zmin),zmax+1):
                n=1<<(j-z);v=hilbert(j,x*n,y*n);v-= (v-((1<<(2*j))-1)//3)%(n*n)
                intervals.append((v,v+n*n))
        else:
            for a in (0,1):
                for c in (0,1):walk(2*x+a,2*y+c,z+1,keep)
        if len(intervals)>3000000:raise ValueError('Choose a smaller area or lower detail.')
    walk(0,0,0,regions)
    out=[]
    for a,b in sorted(intervals):
        if out and a<=out[-1][1]:out[-1]=(out[-1][0],max(out[-1][1],b))
        else:out.append((a,b))
    return out
def decode(data,kind):
    if kind in (0,1):return data
    if kind==2:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as f:raw=f.read(32000001)
        if len(raw)>32000000:raise ValueError('Tile or index too large')
        return raw
    raise ValueError('Use a PMTiles v3 archive with gzip or no compression.')
def unpack(raw):
    it=iter(raw)
    def get():
        v=0
        for shift in range(0,70,7):
            x=next(it);v|=(x&127)<<shift
            if x<128:return v
        raise ValueError('Invalid directory')
    n=get()
    if n>2000000:raise ValueError('Oversized index')
    rows=[];v=0
    for i in range(n):
        v+=get();rows.append([v])
    for _ in (0,1):
        for row in rows:row.append(get())
    for i,row in enumerate(rows):
        x=get();row.append(x-1 if x else rows[i-1][3]+rows[i-1][2])
    return rows
def pack(rows):
    raw=bytearray()
    def put(v):
        while v>127:raw.append((v&127)|128);v>>=7
        raw.append(v)
    put(len(rows));prev=0
    for t,_,_,_ in rows:put(t-prev);prev=t
    for j in (1,2):
        for row in rows:put(row[j])
    prev=-1
    for _,_,n,offset in rows:
        put(0 if prev==offset else offset+1);prev=offset+n
    return gzip.compress(bytes(raw),compresslevel=5,mtime=0)
class ArchiveRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        from urllib.parse import urlsplit
        from mounts import source
        if urlsplit(newurl).netloc!=urlsplit(req.full_url).netloc:
            source(newurl)
        if not newurl.startswith('https://'):raise ValueError('Expected an HTTPS archive redirect.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def http(url,offset=None,n=None):
    h={'User-Agent':'Fieldmark-local/1.0','Accept-Encoding':'identity'}
    if n:h['Range']=f'bytes={offset}-{offset+n-1}'
    req=urllib.request.Request(url,headers=h)
    for attempt in range(3):
        try:
            with urllib.request.build_opener(ArchiveRedirect).open(req,timeout=25) as r:
                if n and (r.status!=206 or not r.headers.get('Content-Range','').startswith(f'bytes {offset}-{offset+n-1}/')):raise ValueError('Source must support exact HTTP range requests.')
                b=r.read(n or 3000000)
                if n and len(b)!=n:raise OSError('Short download')
                return b
        except (OSError,urllib.error.URLError) as e:
            if attempt==2 or getattr(e,'code',0) in (403,404):raise
            time.sleep(.5+attempt)
def source(name):
    if name=='planetarble':return 'https://z.yuiseki.net/static/planetarble/planet.pmtiles'
    if name=='terrain':return 'https://download.mapterhorn.com/planet.pmtiles'
    if name!='streets':return name
    try:
        index=json.loads(http('https://build-metadata.protomaps.dev/builds.json'))
        if isinstance(index,dict):index=index.get('builds',[])
        key=max(o['key'] for o in index if re.fullmatch(r'\d{8}\.pmtiles',o.get('key','')) and str(o.get('version','4')).startswith('4'))
        return 'https://build.protomaps.com/'+key
    except Exception:
        for ago in range(1,8):
            d=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(days=ago)
            url=f'https://build.protomaps.com/{d:%Y%m%d}.pmtiles'
            try:
                if http(url,0,8)==b'PMTiles\x03':return url
            except Exception:pass
    raise ValueError('No online Protomaps build found. Check your connection or choose a local archive.')
class Archive:
    def __init__(self,path):
        self.path=str(path);self.remote=self.path.startswith(('https://','http://'))
        if not self.remote and Path(path).suffix.lower()!='.pmtiles':raise ValueError('Choose a .pmtiles file.')
        self.header=h=self.read(0,127)
        if h[:8]!=b'PMTiles\x03':raise ValueError('Expected PMTiles version 3')
        ro,rl,self.mo,self.ml,self.leaf,_,self.data,self.size=struct.unpack_from('<8Q',h,8)
        self.internal,self.compression,self.kind,self.low,self.high=h[97:102]
        if not 0<=self.low<=self.high<=26:raise ValueError('Invalid zoom range')
        self.bounds=[i/1e7 for i in struct.unpack_from('<4i',h,102)]
        self.root=unpack(decode(self.read(ro,rl),self.internal))
        self.directory=functools.lru_cache(maxsize=10)(self._directory)
    def read(self,offset,n):
        if n>64000000 or n<0 or offset<0:raise ValueError('Invalid archive range')
        if not n:return b''
        if self.remote:return http(self.path,offset,n)
        with open(self.path,'rb') as f:f.seek(offset);data=f.read(n)
        if len(data)!=n:raise ValueError('Truncated PMTiles archive')
        return data
    def _directory(self,offset,n):
        return unpack(decode(self.read(self.leaf+offset,n),self.internal))
    def tile(self,z,x,y):
        if not self.low<=z<=self.high or not 0<=x<2**z or not 0<=y<2**z:return b''
        t=hilbert(z,x,y);rows=self.root
        for _ in range(4):
            j=bisect.bisect_left(rows,[t+1])-1
            if j<0:return b''
            a,k,n,o=rows[j]
            if k:return decode(self.read(self.data+o,n),self.compression) if t<a+k else b''
            rows=self.directory(o,n)
        raise ValueError('Too many nested directories')
    def select(self,intervals,progress):
        starts=[a for a,b in intervals];result=[]
        def visit(rows,end,depth):
            if depth>4:raise ValueError('Invalid directory')
            for j,(a,k,n,o) in enumerate(rows):
                limit=a+k if k else rows[j+1][0] if j+1<len(rows) else end
                i=max(0,bisect.bisect_right(starts,a)-1)
                while i<len(intervals) and intervals[i][0]<limit:
                    l,r=intervals[i]
                    if r>a:
                        if not k:
                            progress('Reading regional index',len(result),0)
                            visit(self.directory(o,n),limit,depth+1);break
                        if o+n>self.size:raise ValueError('Index points outside map data')
                        result.append((max(l,a),min(limit,r)-max(l,a),n,o))
                        if len(result)>2500000:raise ValueError('Over 2.5 million index records. Split this area or lower detail.')
                    i+=1
        visit(self.root,1<<62,0)
        return result
def plan(name,rings,low,high,progress):
    progress('Opening map source',0,0);a=Archive(source(name))
    high=min(high,a.high);low=max(low,a.low)
    if high<low:raise ValueError('Selected zoom levels are unavailable.')
    progress('Calculating area',0,0)
    rows=a.select(coverage(rings,low,high),progress)
    if not rows:raise ValueError('No tiles in this area at these zoom levels.')
    offsets={};pos=0;index=[];groups=[];total=0
    for t,k,n,o in rows:
        if (o,n) not in offsets:
            offsets[o,n]=pos;pos+=n
            if groups and 0<=o-groups[-1][1]<=8192 and o+n-groups[-1][0]<=4194304:
                total+=o-groups[-1][1];groups[-1][1]=o+n;groups[-1][2].append((o,n))
            else:groups.append([o,o+n,[(o,n)]])
            total+=n
        index.append((t,k,n,offsets[o,n]))
    meta=decode(a.read(a.mo,a.ml),a.internal) if a.ml else b'{}'
    info=json.loads(meta);info.setdefault('attribution','© OpenStreetMap contributors' if name=='streets' else 'Mapterhorn' if name=='terrain' else '')
    if name=='planetarble':info['attribution']='Planetarble · NASA Blue Marble'
    xs,ys=zip(*(p for ring in rings for p in ring));bounds=[min(xs),min(ys),max(xs),max(ys)]
    for key in ('bounds','center','minzoom','maxzoom'):info.pop(key,None)
    meta=gzip.compress(json.dumps(info).encode())
    leaves=bytearray();root=pack(index)
    if len(root)>16257:
        dirs=[]
        for i in range(0,len(index),8192):
            block=pack(index[i:i+8192]);dirs.append((index[i][0],0,len(block),len(leaves)));leaves.extend(block)
        root=pack(dirs)
    if len(root)>16257:raise ValueError('Split this archive into smaller regions')
    h=bytearray(a.header);mo=127+len(root);lo=mo+len(meta);data=lo+len(leaves)
    struct.pack_into('<11Q',h,8,127,len(root),mo,len(meta),lo,len(leaves),data,pos,sum(r[1] for r in index),len(index),len(offsets))
    h[96:102]=bytes([1,2,a.compression,a.kind,low,high])
    struct.pack_into('<4iB2i',h,102,*[round(x*1e7) for x in bounds],min(10,high),round((min(xs)+max(xs))*5e6),round((min(ys)+max(ys))*5e6))
    return (a,h+root+meta+leaves,groups,dict(bytes=data+pos,transfer=total,requests=len(groups),tiles=sum(r[1] for r in index),low=low,high=high,url=a.path,kind=a.kind))
def download(pl,f,progress):
    a,header,groups,summary=pl
    def fetch(g):
        start,end,entries=g;data=a.read(a.data+start,end-start)
        return b''.join(data[o-start:o-start+n] for o,n in entries)
    f.write(header);count=len(header)
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending={}
        for i in range(len(groups)):
            progress('Downloading map',count,summary['bytes'])
            for j in range(i,min(i+6,len(groups))):
                if j not in pending:pending[j]=pool.submit(fetch,groups[j])
            b=pending.pop(i).result();f.write(b);count+=len(b)
    if count!=summary['bytes']:raise ValueError('Incomplete download')
