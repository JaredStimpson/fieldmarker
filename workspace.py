import datetime, json, gzip, math, sqlite3, uuid, shutil, os, re, stat, functools, hashlib, io, zipfile, threading
from pathlib import Path
import media,atlas
HOME=Path(__file__).resolve().parent
def reparse(p):
    st=p.lstat()
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st,'st_file_attributes',0)&1024)
def folder(p):
    if not p or not str(p).strip():raise ValueError('Choose a folder first.')
    p=Path(p).expanduser().resolve(strict=True)
    if not p.is_dir():raise ValueError('Expected an existing folder')
    return p
def separate(src,out):
    if src is not None and (src==out or src in out.parents or out in src.parents or os.path.samefile(src,out)):
        raise ValueError('Choose separate photo and output folders. Neither can be inside the other.')
def fresh(parent,prefix):
    if reparse(parent) or parent.resolve(strict=True)!=parent:raise ValueError('Output folder changed. Choose it again.')
    name=datetime.datetime.now().strftime('%Y-%m-%d %H%M%S')+' '+uuid.uuid4().hex[:8]
    p=parent/(prefix+' '+name);p.mkdir();return p
def write(p,data):
    with p.open('xb') as f:
        f.write(data);f.flush();os.fsync(f.fileno())
def stamp(p):
    if reparse(p) or not p.is_file():raise ValueError('File is missing or is a link.')
    s=p.stat();return [s.st_size,s.st_mtime_ns,s.st_ino]
def adjacent(p):
    candidates=[p.with_name(p.name+'.xmp'),p.with_suffix('.xmp')]
    for x in candidates+[a.with_suffix('.XMP') for a in candidates]:
        if x.exists() and x!=p:return x
def xmp(p):
    side=adjacent(p)
    if side:
        if side.resolve()!=side:raise ValueError('Linked sidecar')
        if stamp(side)[0]>24000000:raise ValueError('Oversized sidecar')
        return side.read_bytes()
    return b''
def enc(v):return json.dumps(v,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
@functools.lru_cache(1)
def world():
    with gzip.open(HOME/'world.gz') as f:return json.load(f)
class Places:
    def __init__(self):
        self.grid={};self.cities={};self.count=0
        for country,state,polys in world():
            for poly in polys:
                if not poly or not poly[0]:continue
                xs,ys=zip(*poly[0])
                for x in range(math.floor(min(xs)),math.floor(max(xs))+1):
                    for y in range(math.floor(min(ys)),math.floor(max(ys))+1):
                        self.grid.setdefault((x,y),[]).append((country,state,poly))
    def search(self,q):
        q=q.strip().casefold()
        if not q:return []
        return sorted(([n,a,b] for v in self.cities.values() for n,a,b in v if n.casefold().startswith(q)), key=lambda e:len(e[0]))[:25]
    def add(self,name,lat,lon):
        self.cities.setdefault((math.floor(lon),math.floor(lat)),[]).append((name,lat,lon));self.count+=1
    def load(self,path):
        with zipfile.ZipFile(path) as f:
            target=next(v for v in f.infolist() if v.filename.startswith('cities') and v.filename.endswith('.txt'))
            if target.file_size>300000000:raise ValueError('Unexpected city dataset')
            cities=[]
            for line in f.open(target):
                parts=line.decode('utf8').split('\t');cities.append((parts[1],float(parts[4]),float(parts[5])))
            self.cities={};self.count=0
            for name,lat,lon in cities:self.add(name,lat,lon)
        self.locate.cache_clear()
    @functools.lru_cache(50000)
    def locate(self,lat,lon):
        if lat is None or lon is None:return ['','','']
        ix,iy=math.floor(lon),math.floor(lat)
        c=s=t=''
        for country,state,poly in self.grid.get((ix,iy),[]):
            if atlas.inside(lon,lat,poly[0]) and not any(atlas.inside(lon,lat,r) for r in poly[1:]):
                c,s=country,state
                if s:break
        dist=(35/111)**2;scale=math.cos(math.radians(lat))**2
        for x in range(ix-2,ix+3):
            for y in range(iy-1,iy+2):
                for name,a,b in self.cities.get((x,y),[]):
                    d=(lat-a)**2+(lon-b)**2*scale
                    if d<dist:t=name;dist=d
        return [c,s,t]
def verify(p,root,old):
    if p.resolve(strict=True)!=p or root not in p.parents or stamp(p)!=old:raise ValueError('Photo changed or moved. Reopen the source.')
def clean(ch):
    out={}
    for k,v in ch.items():
        if k not in media.FIELDS:raise ValueError('Unknown metadata field')
        if v is None or v=='':out[k]=None;continue
        if k in ['lat','lon','alt','rating']:
            v=float(v)
            if not math.isfinite(v) or abs(v)>{'lat':90,'lon':180,'alt':100000,'rating':5}[k]:raise ValueError('Invalid '+k)
            if k=='rating':
                if v<0 or not v.is_integer():raise ValueError('Rating must be 0–5')
                v=int(v)
        else:
            v=str(v).strip()
            if len(v)>30000:raise ValueError('Text too long')
            if k=='tags':v=', '.join(dict.fromkeys(t.strip().replace('|','/') for t in v.split(',') if t.strip()))
            if k=='date':datetime.datetime.fromisoformat(v.replace('Z','+00:00'))
        out[k]=v or None if isinstance(v,str) else v
    if ('lat' in out)!=('lon' in out) or (out.get('lat') is None)!=(out.get('lon') is None):raise ValueError('Set or clear both coordinates.')
    return out
class Session:
    def __init__(self,src,out,recursive=False,places=None):
        self.src=folder(src);self.out=folder(out);separate(self.src,self.out)
        self.recursive=recursive;self.places=places or Places()
        self.db=sqlite3.connect(':memory:',check_same_thread=False)
        self.db.execute('pragma temp_store=memory')
        self.db.execute('create table changes(id integer primary key, delta text)')
        self.assets=[];self.ref={};self.undo=[];self.redo=[];self.rec=None;self.seq=0
        self.uid=uuid.uuid4().hex;self.last=None
        for f in self.out.glob('Fieldmark Cities */cities500.zip'):
            if f.resolve()==f and not reparse(f):
                try:self.places.load(f);break
                except Exception:pass
    def scan(self,progress=lambda *a:None):
        for base,dirs,files in os.walk(self.src,followlinks=False):
            dirs[:]=sorted(d for d in dirs if not reparse(Path(base)/d)) if self.recursive else []
            for name in sorted(files,key=str.casefold):
                p=Path(base)/name
                if reparse(p) or not p.is_file() or p.resolve()!=p:continue
                rel=str(p.relative_to(self.src));ext=p.suffix[1:].lower()
                row=dict(id=len(self.assets),file=rel,name=name,ext=ext,editable=ext in ('jpg','jpeg','nef','tif','tiff','dng','png','webp','arw','cr2','heic','avif'),m={},pre=[],issue='',side=False)
                try:
                    row['stat']=stamp(p);row['hash']=''
                    if row['editable']:
                        try:
                            m,packet,pre=media.embedded(p);row.update(m=m,pre=pre)
                            if packet:m.update(media.readxml(packet))
                        except Exception:row['issue']='Limited embedded metadata'
                        data=xmp(p);row['hash']=hashlib.sha256(data).hexdigest()
                        if data:row['m'].update(media.readxml(data));row['side']=True
                        enc(row)
                except Exception as e:
                    row.update(editable=False,issue='Read only · '+str(e),m={})
                row['mtime']=row.get('stat',[0,0])[1]/1e9;self.assets.append(row);self.ref[rel]=row['id']
                if len(self.assets)%50==0:progress('Indexing photographs',len(self.assets),0)
    def delta(self,i):
        r=self.db.execute('select delta from changes where id=?',(i,)).fetchone()
        return json.loads(r[0]) if r else {}
    def view(self,row,d):
        m={**row['m'],**d}
        return dict(m=m,dirty=bool(d),place=self.places.locate(m.get('lat'),m.get('lon')))
    def listing(self):
        d={i:json.loads(c) for i,c in self.db.execute('select * from changes')}
        return [{**{k:r[k] for k in ('id','name','file','ext','issue','editable','side','mtime')},**self.view(r,d.get(r['id'],{}))} for r in self.assets]
    def record(self,changes):
        # Immutable deltas. A truncated last record never invalidates a previous edit.
        separate(self.src,self.out.resolve(strict=True))
        if not self.rec:
            self.rec=fresh(self.out,'Fieldmark Recovery')
            write(self.rec/'session.json',enc(dict(source=str(self.src),recursive=self.recursive)))
        if self.rec.resolve(strict=True)!=self.rec:raise ValueError('Recovery location changed')
        self.seq+=1;batch=[]
        for i,d in changes.items():
            r=self.assets[i];batch.append([r['file'],r['stat'],r['hash'],{**r.get('exported',{}),**d}])
        write(self.rec/f'{self.seq:08}.json.gz',gzip.compress(enc(batch),compresslevel=2))
    def set(self,changes,log=True):
        if log:self.record(changes)
        with self.db:
            for i,d in changes.items():
                if d:self.db.execute('insert or replace into changes values (?,?)',(i,json.dumps(d)))
                else:self.db.execute('delete from changes where id=?',(i,))
        return {i:self.view(self.assets[i],d) for i,d in changes.items()}
    def edit(self,ids,patch):
        patch=clean(patch)
        if not patch or not ids:raise ValueError('Select photos and change a field.')
        old={};new={}
        for i in ids:
            if not 0<=i<len(self.assets) or not self.assets[i]['editable']:raise ValueError('Selection contains a read-only item')
            r=self.assets[i];old[i]=self.delta(i);new[i]={**old[i],**patch}
            both=new[i]
            new[i]={k:v for k,v in both.items() if v!=r['m'].get(k)}
            if 'lat' in new[i] or 'lon' in new[i]:
                new[i].update(lat=both['lat'],lon=both['lon'])
        result=self.set(new);self.undo.append((old,new));self.redo.clear()
        self.undo=self.undo[-60:];return result
    def history(self,redo):
        a,b=(self.redo,self.undo) if redo else (self.undo,self.redo)
        if not a:raise ValueError('No more history')
        result=self.set(a[-1][int(redo)]);b.append(a.pop());return result
    def recoveries(self):
        res=[]
        for p in sorted(self.out.glob('Fieldmark Recovery *'),reverse=True):
            try:
                h=p/'session.json'
                if h.resolve()!=h or p==self.rec:continue
                data=json.loads(h.read_bytes())
                if data==dict(source=str(self.src),recursive=self.recursive) and any(p.glob('*.json.gz')):
                    res.append([p.name,any(p.glob('Processed *.json'))])
            except Exception:pass
        return res
    def recover(self,name):
        if name not in [x[0] for x in self.recoveries()] or self.count():raise ValueError('Reopen the same source and output before restoring.')
        changes={};skipped=set();bad=0
        for p in sorted((self.out/name).glob('*.json.gz')):
            try:
                if p.resolve()!=p:raise ValueError('Linked snapshot')
                data=json.loads(gzip.decompress(p.read_bytes()))
                for rel,st,h,d in data:
                    i=self.ref.get(rel)
                    if i is None or not self.assets[i]['editable'] or self.assets[i]['stat']!=st or self.assets[i]['hash']!=h:
                        skipped.add(rel);continue
                    changes[i]=clean(d)
            except Exception:bad+=1
        if changes:self.set(changes)
        return [len(skipped),bad]
    def count(self):return self.db.execute('select count(*) from changes').fetchone()[0]
    def summary(self):
        rows=[(self.assets[i],json.loads(c)) for i,c in self.db.execute('select * from changes')]
        return dict(total=len(rows),gps=sum('lat' in d for r,d in rows),dates=sum('date' in d for r,d in rows),merge=sum(r['side'] for r,d in rows),bytes=sum(r['stat'][0] for r,d in rows))
    def process(self,copies=False,progress=lambda *a:None):
        if not self.count():raise ValueError('No pending edits')
        separate(self.src,self.out.resolve(strict=True))
        if copies and shutil.disk_usage(self.out).free<self.summary()['bytes']:
            raise ValueError('Not enough available space for photo copies. Choose XMP only or a larger destination.')
        dest=fresh(self.out,'Immich' if copies else 'Sidecars')
        failures=[];ok=[];total=self.count()
        for i,c in list(self.db.execute('select * from changes')):
            r=self.assets[i];p=self.src/r['file'];dst=dest/r['file']
            try:
                progress('Processing',len(ok)+len(failures),total)
                verify(p,self.src,r['stat'])
                data=xmp(p)
                if hashlib.sha256(data).hexdigest()!=r['hash']:raise ValueError('Adjacent XMP changed. Reopen source.')
                if not data:data=media.embedded(p)[1]
                result=media.patched(data,{**r.get('exported',{}),**json.loads(c)})
                dst.parent.mkdir(parents=True,exist_ok=True)
                if dst.parent.resolve()!=dst.parent or dest not in dst.parents:raise ValueError('Unsafe destination')
                side=dst.with_name(dst.name+'.xmp')
                write(side,result)
                if side.read_bytes()!=result:raise ValueError('Readback mismatch')
                if copies:
                    with p.open('rb') as src,dst.open('xb') as target:
                        shutil.copyfileobj(src,target,1024*1024);target.flush();os.fsync(target.fileno())
                    verify(p,self.src,r['stat'])
                    if dst.stat().st_size!=r['stat'][0]:raise ValueError('Incomplete media copy')
                ok.append(i)
            except Exception as e:failures.append([r['file'],str(e)])
        report=dict(folder=str(dest),written=len(ok),errors=failures,ids=ok)
        write(dest/'Fieldmark-report.json',enc(dict(report,files=[self.assets[i]['file'] for i in ok])))
        # Preserve applied values in memory and prior recovery history on disk.
        if ok:
            if self.rec.resolve()!=self.rec:raise ValueError('Recovery directory changed')
            write(self.rec/('Processed '+uuid.uuid4().hex+'.json'),enc(dict(folder=str(dest),count=len(ok),seq=self.seq)))
            for i in ok:
                d=self.delta(i)
                self.assets[i].setdefault('exported',{}).update(d)
                self.assets[i]['m'].update(d)
            self.set({i:{} for i in ok},False);self.undo.clear();self.redo.clear()
        self.last=dest
        return report
