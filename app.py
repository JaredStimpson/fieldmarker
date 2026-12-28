import sys
sys.dont_write_bytecode=True
from workspace import *
import tracking
import secrets, webbrowser, subprocess, mimetypes, urllib.request, http.server, time, functools, traceback
from urllib.parse import urlparse,parse_qs
MODE='maps' if '--maps' in sys.argv or 'downloader' in Path(sys.executable).stem.lower() else 'photos'
APP_DIR=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else HOME
BLOCK=folder(sys.argv[sys.argv.index('--protect')+1]) if '--protect' in sys.argv else None
key=secrets.token_urlsafe(28)
state=None;archive=None;overlay=None;mapdir=None;planned=None;download_dir=None
lock=threading.RLock();job={};cancel=threading.Event();last_contact=time.monotonic()
def progress(label,n=0,total=0):
    if cancel.is_set() and MODE=='maps':raise ValueError('Cancelled. Any partial data remains in the new output directory.')
    job.update(label=label,n=n,total=total)
def run(func):
    global job
    if job.get('busy'):raise ValueError('Please wait for the current operation')
    cancel.clear();job=dict(busy=True,label='Preparing',n=0,total=0)
    def worker():
        try:job['result']=func()
        except Exception as e:job['error']=str(e) or type(e).__name__;traceback.print_exc()
        finally:job['busy']=False
    threading.Thread(target=worker,daemon=True).start()
    return {'task':True}
def pick(kind):
    # A helper process keeps the native dialog on its UI thread.
    path=Path(sys.executable)
    if path.name.lower()=='pythonw.exe':path=path.with_name('python.exe')
    cmd=[str(path)] if getattr(sys,'frozen',False) else [str(path),'-B',str(HOME/'app.py')]
    return subprocess.check_output(cmd+['--dialog',kind],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).decode('utf8').strip()
def status():
    return dict(uid=state.uid,undo=bool(state.undo),redo=bool(state.redo),cities=state.places.count,pending=state.count())
def listing():
    return dict(**status(),items=state.listing(),sessions=state.recoveries(),source=str(state.src),out=str(state.out))
def scan(d):
    global state
    dest=APP_DIR/'metadataOut'
    if d['out']==str(dest):
        src=folder(d['src'])
        if dest.resolve()!=dest or src==dest or src in dest.parents or dest in src.parents:
            raise ValueError('Choose a separate output folder outside the photo directory.')
        dest.mkdir(exist_ok=True)
    s=Session(d['src'],d['out'],d['recursive']);s.scan(progress);state=s;preview.cache_clear()
    return listing()
def obtain_cities(places,dest):
    progress('Downloading GeoNames cities')
    with urllib.request.urlopen('https://download.geonames.org/export/dump/cities500.zip',timeout=60) as f:b=f.read(70000000)
    places.load(io.BytesIO(b))
    target=fresh(dest,'Fieldmark Cities');write(target/'cities500.zip',b)
def cities():
    obtain_cities(state.places,state.out)
    return listing()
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
def save_workspace(d):
    separate(state.src,state.out.resolve(strict=True))
    if state.out.resolve()!=state.out:raise ValueError('Output moved')
    records=[]
    for row in state.assets:
        pending=state.delta(row['id'])
        if pending or row.get('exported'):
            records.append([row['file'],row['stat'],row['hash'],row.get('exported',{}),pending])
    label=re.sub(r'[^\w .()-]+','_',d['label']).strip(' .')[:70] or 'Workspace'
    path=state.out/('Fieldmark '+label+' '+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+' '+uuid.uuid4().hex[:6]+'.fieldmark')
    write(path,enc(dict(version=1,source=str(state.src),output=str(state.out),recursive=state.recursive,records=records,ui=d['ui'])))
    return str(path)

def resume(path):
    global state,archive
    p=Path(path)
    if p.suffix.lower()!='.fieldmark':raise ValueError('Choose a .fieldmark workspace')
    doc=json.loads(p.read_bytes())
    if doc['version']!=1:raise ValueError('Unsupported workspace')
    session=Session(doc['source'],doc['output'],doc['recursive'])
    session.scan(progress);changes={};skipped=[]
    for rel,st,h,exported,pending in doc['records']:
        i=session.ref.get(rel)
        row=session.assets[i] if i is not None else None
        if not row or not row['editable'] or st!=row['stat'] or row['hash']!=h:
            skipped.append(rel);continue
        row['exported']=clean(exported);row['m'].update(row['exported'])
        if pending:changes[i]=clean(pending)
    if changes:session.set(changes)
    state=session;archive=None;preview.cache_clear()
    return dict(**listing(),ui=doc['ui'],skipped=skipped,recursive=state.recursive)

clients=set()
deadline=None
def action(d):
    global state,archive,overlay,planned,download_dir
    op=d['op']
    if op=='poll':return job.copy()
    if op=='cancel' and MODE=='maps':cancel.set();return True
    if op=='pick':return pick(d['kind'])
    if op=='defaultOutput':return str(APP_DIR/'metadataOut')
    if op=='default':
        dest=APP_DIR/'maps'
        if dest.resolve()!=dest:raise ValueError('Maps directory redirected')
        separate(BLOCK if MODE=='maps' else state.src if state else None,dest)
        dest.mkdir(exist_ok=True)
        return str(dest)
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
                    if os.name=='nt':partial.rename(target)
                    else:os.link(partial,target)
                    if not atlas.Archive(target).root:raise ValueError('Empty archive')
                return str(result)
            return run(get)
        raise ValueError('Unknown map operation')
    if op=='resume':
        def restore():
            doc=json.loads(Path(d['path']).read_bytes())
            if doc.get('version')!='track1':raise ValueError('Choose a Track workspace')
            result=scan(doc)
            result['project']=tracking.restore(state,doc)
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
    if op=='launch':
        if getattr(sys,'frozen',False):cmd=[str(Path(sys.executable).with_name('PMTiles Downloader.exe'))]
        else:cmd=[sys.executable,'-B',str(HOME/'app.py'),'--maps']
        if state:cmd+=['--protect',str(state.src)]
        subprocess.Popen(cmd,cwd=APP_DIR,env={**os.environ,'PYINSTALLER_RESET_ENVIRONMENT':'1'});return True
    if not state or d.get('uid')!=state.uid:raise ValueError('Please reopen the photo folder.')
    if op=='save':return tracking.save(state,d)
    if op=='tracks':return run(lambda:tracking.load(d,progress))
    if op=='times':return tracking.times(state,d)
    if op=='export':return run(lambda:tracking.export(state,d,progress))
    if op=='summary':return state.summary()
    if op=='edit':return dict(items=state.edit(d['ids'],d['patch']),**status())
    if op=='history':return dict(items=state.history(d['redo']),**status())
    if op=='recover':return dict(skipped=state.recover(d['name']),**listing())
    if op=='cities':return run(cities)
    if op=='process':return run(lambda:dict(report=state.process(d['copies'],progress),**status()))
    if op=='show':
        p=state.last or state.out
        if os.name=='nt':os.startfile(str(p))
        else:subprocess.Popen(['xdg-open',str(p)])
        return True
    if op=='search':
        q=d['query'].strip().lower()
        return state.places.search(q)
    raise ValueError('Unknown operation')
decode_slots=threading.BoundedSemaphore(4)
@functools.lru_cache(72 if media.Image else 2)
def preview(uid,i,large):
    s=state
    if uid!=s.uid or i<0:raise ValueError('Old preview')
    r=s.assets[i];path=s.src/r['file'];verify(path,s.src,r['stat'])
    if not r['editable']:raise ValueError('No image')
    with decode_slots:return media.preview(path,r['pre'],large,r['m'].get('orientation'))
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,b,mime='application/json',code=200):
        self.send_response(code)
        for k,v in [('Cache-Control','private, max-age=600' if mime.startswith('image/') else 'no-store'),('X-Content-Type-Options','nosniff'),('Referrer-Policy','no-referrer'),('Content-Security-Policy',"default-src 'self'; frame-ancestors 'none'; object-src 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; base-uri 'none'"),('Content-Type',mime),('Content-Length',str(len(b)))]:self.send_header(k,v)
        self.end_headers();self.wfile.write(b)
    def do_POST(self):self.handleit(True)
    def do_GET(self):self.handleit(False)
    def handleit(self,post):
        global last_contact,deadline
        try:
            u=urlparse(self.path);base='/'+key+'/'
            if not u.path.startswith(base) or self.headers.get('Host')!=host or (post and self.headers.get('Origin')!='http://'+host):return self.send(b'Forbidden','text/plain',403)
            last_contact=time.monotonic();name=u.path[len(base):];q=parse_qs(u.query)
            if name=='alive':
                token=object()
                with lock:clients.add(token);deadline=None
                try:
                    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Cache-Control','no-store');self.end_headers()
                    while True:
                        self.wfile.write(b': connected\n\n');self.wfile.flush()
                        time.sleep(.45)
                finally:
                    with lock:
                        clients.discard(token)
                        if not clients:deadline=time.monotonic()+.65
            if post and name=='close':
                with lock:deadline=time.monotonic()+.6
                return self.send(b'{}')
            if post and name=='api':
                n=int(self.headers['Content-Length'])
                if not 1<=n<=16000000:raise ValueError('Request too large')
                d=json.loads(self.rfile.read(n))
                with lock:res=action(d)
                return self.send(enc(res))
            if name=='preview':
                return self.send(*preview(q['uid'][0],int(q['i'][0]),q.get('big')==['1']))
            if name=='tile':
                a=overlay if 'labels' in q else archive
                if not a:return self.send(b'','text/plain',204)
                b=a.tile(*(int(q[k][0]) for k in ('z','x','y')))
                return self.send(b,'application/octet-stream' if a.kind==1 else ['','','image/png','image/jpeg','image/webp','image/avif'][a.kind],200 if b else 204)
            if not name:name=MODE+'.html'
            if name not in (MODE+'.html',MODE+'.js','common.js','style.css','map.js','route.js'):return self.send(b'','text/plain',404)
            return self.send((HOME/'ui'/name).read_bytes(),{'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript'}[Path(name).suffix])
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:self.send(enc({'error':str(e) or type(e).__name__}),'application/json',400)
def main():
    global host
    if '--dialog' in sys.argv:
        import tkinter as tk
        from tkinter import filedialog
        r=tk.Tk();r.withdraw();r.attributes('-topmost',True)
        if sys.argv[-1]=='tracks':
            path=json.dumps(filedialog.askopenfilenames(parent=r,filetypes=[('Location files','*.fit *.gpx *.tcx *.json *.kml *.kmz')]))
        else:path=filedialog.askdirectory(parent=r,mustexist=True,title='Select folder') if sys.argv[-1]=='folder' else filedialog.askopenfilename(parent=r,filetypes=[('Track workspace','*.fmtrack')] if sys.argv[-1]=='workspace' else [('PMTiles','*.pmtiles')],initialdir=str(APP_DIR/'maps') if sys.argv[-1]=='file' else None)
        if sys.stdout is None:
            import msvcrt,ctypes
            get=ctypes.windll.kernel32.GetStdHandle;get.restype=ctypes.c_void_p
            with os.fdopen(msvcrt.open_osfhandle(get(-11),os.O_BINARY|os.O_WRONLY),'wb') as stream:stream.write(path.encode('utf8'))
        else:sys.stdout.buffer.write(path.encode('utf8'))
        return
    os.chdir(Path.home())
    class Server(http.server.ThreadingHTTPServer):request_queue_size=80
    server=Server(('127.0.0.1',0),Handler)
    host='127.0.0.1:'+str(server.server_port);url='http://'+host+'/'+key+'/'
    if '--test' in sys.argv:print(url,flush=True)
    else:
        edge=next((Path(os.environ[k])/'Microsoft/Edge/Application/msedge.exe' for k in ('ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA') if k in os.environ and (Path(os.environ[k])/'Microsoft/Edge/Application/msedge.exe').is_file()),None)
        if edge:subprocess.Popen([str(edge),'--app='+url,'--no-first-run','--disable-session-crashed-bubble'])
        else:webbrowser.open(url)
    server.timeout=.15
    with server:
        while True:
            server.handle_request()
            with lock:
                now=time.monotonic()
                if deadline and now>=deadline and not clients:
                    cancel.set()
                    if not job.get('busy') or MODE=='maps':break
                if not clients and not job.get('busy') and now-last_contact>60:break
    if MODE=='maps' and cancel.is_set() and job.get('busy'):
        os._exit(0)
if __name__=='__main__':main()
