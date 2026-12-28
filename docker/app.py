import sys
sys.dont_write_bytecode=True
from workspace import *
import tracking, mounts
import secrets, urllib.request, http.server, time, functools, traceback
MODE='photos'
BLOCK=None

state=None;archive=None;overlay=None;mapdir=None;planned=None;download_dir=None
lock=threading.RLock();job={};cancel=threading.Event();last_contact=time.monotonic()
def progress(label,n=0,total=0):
    if cancel.is_set() and MODE=='maps':raise ValueError('Cancelled. Any partial data remains in the new output directory.')
    job.update(label=label,n=n,total=total)
def run(func):
    global job
    if job.get('busy'):raise ValueError('Please wait for the current operation')
    cancel.clear();job=dict(ticket=secrets.token_hex(12),busy=True,label='Preparing',n=0,total=0)
    def worker():
        try:job['result']=func()
        except Exception as e:job['error']=str(e) or type(e).__name__;traceback.print_exc()
        finally:
            job['busy']=False
    threading.Thread(target=worker,daemon=False).start()
    return {'task':True,'ticket':job['ticket']}
def status():
    return dict(uid=state.uid,undo=bool(state.undo),redo=bool(state.redo),cities=state.places.count,pending=state.count())
def listing():
    return dict(**status(),items=state.listing(),recursive=state.recursive,source=str(state.src),out=str(state.out))
def release():
    global state,archive,overlay,job,planned
    if state:state.db.close()
    state=archive=overlay=planned=None
    preview.cache_clear()
    job={}

def scan(d):
    global state
    s=Session(d['src'],d['out'],d['recursive']);s.scan(progress)
    if state:state.db.close()
    state=s;preview.cache_clear()
    return listing()
def obtain_cities(places,dest):
    progress('Downloading GeoNames cities')
    with urllib.request.urlopen('https://download.geonames.org/export/dump/cities500.zip',timeout=60) as f:b=f.read(70000000)
    places.load(io.BytesIO(b))
    target=fresh(dest,'Fieldmark Cities');write(target/'cities500.zip',b)
def protect_maps(dest):
    separate(BLOCK,dest)
    if any(p.suffix.lower() in ('.jpg','.jpeg','.nef','.arw','.cr2','.dng','.cr3') for p in dest.iterdir()):
        raise ValueError('Photos found in the destination. Choose a separate maps folder.')
def map_cities(dest):
    global locator
    protect_maps(dest)
    places=Places()
    for z in dest.glob('Fieldmark Cities */cities500.zip'):
        if z.resolve()==z:
            try:places.load(z);break
            except Exception:pass
    if not places.count:obtain_cities(places,dest)
    locator=places
    return places.count
locator=None
def maps(p):
    global mapdir
    mapdir=folder(p);results=[]
    for path in list(mapdir.glob('*.pmtiles'))+list(mapdir.glob('*/'+'*.pmtiles')):
        if not path.name.endswith('.labels.pmtiles') and path.resolve()==path and path.is_file():results.append(str(path))
    return sorted(set(results))
def action(d):
    global state,archive,overlay,planned,download_dir
    op=d['op']
    if op=='poll':
        if job.get('ticket')!=d.get('ticket'):raise ValueError('Job is no longer active in this tab.')
        result=job.copy()
        if not result.get('busy'):job.clear()
        return result
    if op=='cancel' and MODE=='maps':cancel.set();return True
    if op=='ping':return True
    if job.get('busy'):raise ValueError('An operation is running')
    if op=='regions':
        labels=[]
        for c,s,polys in world():
            if not polys or not c:continue
            def bounds(p):
                x,y=zip(*p[0])
                return [min(x),min(y),max(x),max(y)]
            def area(b):return (b[2]-b[0])*(b[3]-b[1])
            b=max((bounds(p) for p in polys if p and p[0]),key=area,default=None)
            if b:labels.append([s or c,b,int(not s),area(b)])
        return sorted(labels,key=lambda r:-r[-1])
    if op=='world':return [[c,p] for c,s,p in world() if not s and c]
    if MODE=='maps':
        if op=='mapcities':return run(lambda:map_cities(folder(d['out'])))
        if op=='towns':return locator.search(d['query']) if locator else []
        if op=='estimate':
            def estimate():
                global planned
                planned=None
                low=int(d['low']);high=int(d['high'])
                if not 0<=low<=high<=20:raise ValueError('Check zoom levels (0–20)')
                rings=d['rings']
                if not rings or any(not (-180<=x<=180 and -90<=y<=90) for r in rings for x,y in r):raise ValueError('Select a valid region.')
                base=atlas.plan(d['source'],rings,low,high,progress)
                if d.get('satellite') and base[0].kind not in (2,3,4,5):
                    raise ValueError('Satellite imagery requires a raster PMTiles archive.')
                layers=[base]
                stats=base[3].copy()
                if d.get('labels'):
                    labels=atlas.plan(d.get('labelSource') or 'streets',rings,min(low,14),min(high,15),progress)
                    if labels[0].kind!=1:raise ValueError('Labels require vector PMTiles.')
                    layers.append(labels)
                    stats['labels']=labels[3]['bytes']
                    for k in ('bytes','transfer','requests','tiles'):stats[k]+=labels[3][k]
                planned=layers
                return stats
            return run(estimate)
        if op=='download':
            if not planned:raise ValueError('Estimate first')
            dest=folder(d['out']);protect_maps(dest)
            if shutil.disk_usage(dest).free<sum(layer[3]['bytes'] for layer in planned):raise ValueError('Not enough disk space. Lower max zoom or choose another drive.')
            name=re.sub(r'[^\w .()-]+','_',d['name']).strip('. ')[:85] or 'Map'
            def get():
                global planned
                progress('Preparing file');p=fresh(dest,'Fieldmark Map')
                result=p/(name+' z'+str(planned[0][3]['high'])+'.pmtiles')
                # Publish the selectable map last so it never references unfinished labels.
                for i in reversed(range(len(planned))):
                    layer=planned[i]
                    target=result.with_suffix('.labels.pmtiles') if i else result
                    partial=p/('labels.part' if i else 'incomplete.part')
                    with partial.open('xb') as f:
                        atlas.download(layer,f,progress);f.flush();os.fsync(f.fileno())
                    progress('Checking map')
                    if partial.stat().st_size!=layer[3]['bytes']:raise ValueError('File size verification failed')
                    os.link(partial,target)
                    # Only remove our own temporary link after exclusive publication.
                    partial.unlink()
                    if not atlas.Archive(target).root:raise ValueError('Empty archive')
                planned=None
                return str(result)
            return run(get)
        raise ValueError('Unknown map operation')
    if op=='resume':
        def restore():
            doc=json.loads(Path(d['path']).read_bytes())
            if doc.get('version')!='track1':raise ValueError('Choose a Track workspace')
            mounts.directories(doc)
            result=scan(doc)
            result['project']=tracking.restore(state,doc)
            p=Path(d['path'])
            if p.parent==mounts.SAVES:
                state.save_path=p
                state.saved_stat=mounts.identity(p)
                result['project']['workspaceName']=p.stem
            return result
        return run(restore)
    if op=='zones':return tracking.zones()
    if op=='open':return run(lambda:scan(d))
    if op=='maps':return maps(d['path'])
    if op=='load':
        p=Path(d['path']).resolve(strict=True);a=atlas.Archive(p)
        if a.kind not in (1,2,3,4,5):raise ValueError('Unsupported tile type')
        companion=p.with_suffix('.labels.pmtiles')
        labels=None
        if a.kind!=1 and companion.is_file() and not reparse(companion):
            labels=atlas.Archive(companion)
            if labels.kind!=1:raise ValueError('The companion labels file must be vector PMTiles.')
        def credit(layer):
            if not layer or not layer.ml:return ''
            info=json.loads(atlas.decode(layer.read(layer.mo,layer.ml),layer.internal))
            return re.sub('<[^>]*>', '', str(info.get('attribution') or ''))
        credits=' · '.join(filter(None,[credit(a),credit(labels)]))
        archive,overlay=a,labels
        return dict(credit=credits,labels=dict(low=labels.low,high=labels.high) if labels else None,low=a.low,high=a.high,bounds=a.bounds,type=a.kind,name=p.name,key=secrets.token_hex(4))
    if not state or d.get('uid')!=state.uid:raise ValueError('Please reopen the photo folder.')
    if op=='save':return mounts.save(state,d)
    if op=='tracks':
        state.recordings=[Path(p) for p in d['paths']]+getattr(state,'recordings',[])
        return run(lambda:tracking.load(d,progress))
    if op=='times':return tracking.times(state,d)
    if op=='export':return run(lambda:tracking.export(state,d,progress,mounts.export_folder))
    raise ValueError('Unknown operation')
decode_slots=threading.BoundedSemaphore(4)
@functools.lru_cache(32 if media.Image else 2)
def preview(uid,i,large):
    s=state
    if uid!=s.uid or i<0:raise ValueError('Old preview')
    r=s.assets[i];path=s.src/r['file'];verify(path,s.src,r['stat'])
    if not r['editable']:raise ValueError('No image')
    with decode_slots:
        if state is not s:raise ValueError('Workspace closed')
        return media.preview(path,r['pre'],large,r['m'].get('orientation'))
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,b,mime='application/json',code=200):
        self.send_response(code)
        for k,v in [('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('Referrer-Policy','no-referrer'),('Content-Security-Policy',"default-src 'self'; frame-ancestors 'self'; object-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; base-uri 'none'"),('Content-Type',mime),('Content-Length',str(len(b)))]:self.send_header(k,v)
        self.end_headers();self.wfile.write(b)
    def do_POST(self):self.handleit(True)
    def do_GET(self):self.handleit(False)
