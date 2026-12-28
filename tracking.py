from workspace import *
from datetime import datetime as DT,timezone
from zoneinfo import ZoneInfo,available_timezones
import struct

def zones():return sorted(available_timezones())
def parse(v):
    return v if isinstance(v,DT) else DT.fromisoformat(str(v).strip().replace('Z','+00:00'))
def epoch(v):
    if isinstance(v,(int,float)) or str(v).isdigit():
        x=float(v)
        return x/1000 if x>1e11 else x
    t=parse(v)
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()

def times(s,d):
    zone=ZoneInfo(d['zone']);result={}
    for r in s.assets:
        if not r['editable']:continue
        try:
            i=r['id'];override=d.get('dates',{}).get(str(i))
            dt=parse(override or r['m']['date'])
            if not dt.tzinfo or d['force']:dt=dt.replace(tzinfo=zone)
            dt=DT.fromtimestamp(dt.timestamp()+float(d['offsets'].get(str(i),0)),dt.tzinfo)
            day=dt.replace(hour=0,minute=0,second=0,microsecond=0)
            before=day-datetime.timedelta(days=1)
            after=day+datetime.timedelta(days=2)
            result[i]=[dt.timestamp(),dt.isoformat(),before.timestamp(),after.timestamp(),str(before.date()),str((day+datetime.timedelta(days=1)).date())]
        except (TypeError,ValueError,KeyError,OverflowError,OSError):pass
    return result

def jsonrows(p):
    keys=('semanticSegments','locations','rawSignals','timelineObjects')
    if p.stat().st_size<=32000000:
        doc=json.loads(p.read_bytes())
        if isinstance(doc,list):yield from doc
        else:
            for k in keys:yield from doc.get(k,[])
        return
    import ijson
    from ijson.common import ObjectBuilder
    with p.open('rb') as f:
        entries={'item'}|{k+'.item' for k in keys}
        events=ijson.parse(f,use_float=True)
        for k,e,v in events:
            if e!='start_map' or k not in entries:continue
            b=ObjectBuilder();b.event(e,v)
            for key,event,value in events:
                b.event(event,value)
                if key==k and event=='end_map':break
            yield b.value

def coord(row):
    if 'latitudeE7' in row:return float(row['longitudeE7'])/1e7,float(row['latitudeE7'])/1e7
    s=row.get('point') or row.get('LatLng') or row.get('latLng')
    lat,lon,*_=re.findall(r'[-+]?\d+(?:\.\d+)?',str(s))
    return float(lon),float(lat)

def google(p,add):
    for r in jsonrows(p):
        if not isinstance(r,dict):continue
        pos=r.get('position',r)
        if isinstance(pos,dict) and any(k in pos for k in ('latitudeE7','LatLng','latLng')):
            try:add(pos.get('timestamp') or pos.get('timestampMs') or r.get('timestamp'),*coord(pos),pos.get('altitudeMeters',pos.get('altitude')),0)
            except (ValueError,KeyError,TypeError):pass
        segment=r.get('activitySegment',r)
        for v in segment.get('timelinePath',[]) or segment.get('simplifiedRawPath',{}).get('points',[]):
            try:
                t=v.get('time') or v.get('timestamp') or v.get('timestampMs')
                minute=t is None
                if minute:t=epoch(segment['startTime'])+60*float(v['durationMinutesOffsetFromStartTime'])
                add(t,*coord(v),None,1,minute)
            except (ValueError,KeyError,TypeError):continue

def fit(p,add):
    import fitdecode
    seg=0
    with fitdecode.FitReader(str(p)) as reader:
        for m in reader:
            if not isinstance(m,fitdecode.FitDataMessage) or m.name not in ('record','event'):continue
            f={v.name:v.value for v in m.fields}
            if m.name=='event':
                if f.get('event')=='timer' and str(f.get('event_type')).startswith('stop'):seg+=1
            elif f.get('position_long') is not None and f.get('position_lat') is not None:
                add(f.get('timestamp'),f['position_long']*180/2**31,f['position_lat']*180/2**31,f.get('enhanced_altitude',f.get('altitude')),seg)

def xmltrack(p,add):
    from defusedxml import ElementTree as ET
    if p.suffix.lower()=='.kmz':
        with zipfile.ZipFile(p) as z:
            entry=next((x for x in z.infolist() if x.filename.lower().endswith('.kml')),None)
            if not entry or entry.file_size>80000000:raise ValueError('Missing or oversized KML')
            root=ET.fromstring(z.read(entry))
    else:root=ET.parse(p).getroot()
    for el in root.iter():el.tag=el.tag.split('}')[-1]
    seg=0
    for el in root.iter():
        if el.tag in ('trkseg','Track','rte'):seg+=1
        if el.tag in ('trkpt','rtept'):add(el.findtext('time'),el.get('lon'),el.get('lat'),el.findtext('ele'),seg)
        if el.tag=='Trackpoint':add(el.findtext('Time'),el.findtext('Position/LongitudeDegrees'),el.findtext('Position/LatitudeDegrees'),el.findtext('AltitudeMeters'),seg)
        if el.tag=='Track':
            for a,b in zip(el.findall('when'),el.findall('coord')):
                xyz=b.text.split();add(a.text,xyz[0],xyz[1],xyz[2] if len(xyz)>2 else None,seg)

def load(d,progress):
    tracks=[];errors=[]
    for path in d['paths']:
        p=Path(path);ext=p.suffix.lower();data={}
        progress('Reading '+p.name)
        def add(t,x,y,z,seg,minute=False):
            try:
                t=epoch(t);x=float(x);y=float(y);z=None if z is None else float(z)
                if not (-180<=x<=180 and -90<=y<=90 and math.isfinite(t)):return
                if ext=='.json' and d.get('range') and not d['range'][0]<=t<=d['range'][1]:return
                if z is not None and not abs(z)<100000:z=None
                point=[t,x,y,z,seg,minute]
                if t not in data or seg<data[t][0][4]:data[t]=[point]
                elif minute and data[t][0][5]:data[t].append(point)
            except (ValueError,TypeError,OverflowError):pass
        try:
            if ext=='.json':google(p,add)
            elif ext=='.fit':fit(p,add)
            elif ext in ('.gpx','.tcx','.kml','.kmz'):xmltrack(p,add)
            else:raise ValueError('Unsupported file')
            if not data:raise ValueError('No timed locations in range. Check dates or use a recorded activity.')
            keys=sorted(data);pts=[]
            for i,t in enumerate(keys):
                group=data[t]
                width=min(60,keys[i+1]-t) if i+1<len(keys) else 0
                for j,q in enumerate(group):
                    if j and not width:break
                    q[0]+=j*width/len(group)
                    pts.append(q)
            tracks.append(dict(path=path,name=p.name,google=ext=='.json',pts=pts,stamp=stamp(p),minutes=sum(q[5] for q in pts),shared=sum(len(a)>1 for a in data.values())))
        except Exception as e:errors.append(p.name+' · '+str(e))
    return dict(tracks=tracks,errors=errors)

def check(s):
    separate(s.src,s.out.resolve(strict=True))
    if s.out.resolve()!=s.out or reparse(s.out):raise ValueError('Output moved')
def save(s,d):
    check(s)
    doc=dict(version='track1',src=str(s.src),out=str(s.out),recursive=s.recursive,project=d['project'],
             files={str(r['id']):[r['file'],r['stat'],r['hash']] for r in s.assets if r['editable']})
    dest=s.out
    if d.get('auto'):
        if not hasattr(s,'journal'):s.journal=fresh(dest,'Track recovery')
        dest=s.journal
        if dest.resolve()!=dest:raise ValueError('Recovery directory moved')
    p=dest/('Track '+DT.now().strftime('%Y%m%d-%H%M%S-%f')+'.fmtrack')
    write(p,enc(doc));return str(p)
def restore(s,doc):
    pr=doc['project'];mapping={}
    for old,(file,st,h) in doc['files'].items():
        if file in s.ref:
            r=s.assets[s.ref[file]]
            if r['editable'] and r['stat']==st and r['hash']==h:mapping[old]=r['id']
    pr.setdefault('dates',{})
    pr.setdefault('fixed',{})
    pr.setdefault('exported',{})
    pr['selection']=[mapping[str(i)] for i in pr.get('selection',[]) if str(i) in mapping]
    for key in ('offsets','manual','meta','dates','fixed','exported'):
        pr[key]={mapping[i]:v for i,v in pr[key].items() if i in mapping}
    pr['current']=mapping.get(str(pr.get('current')))
    pr['changed']=len(doc['files'])-len(mapping)
    return pr


def retime(raw,iso):
    # Keep TIFF payload offsets (including MakerNotes) stable. Append replacement directories.
    a=bytearray(raw or b'II*\0\0\0\0\0')
    fmt={b'II':'<',b'MM':'>'}[bytes(a[:2])]
    def val(t,i):return struct.unpack_from(fmt+t,a,i)[0]
    def pack(t,*v):return struct.pack(fmt+t,*v)
    if val('H',2)!=42:raise ValueError('Invalid EXIF')
    def directory(i):
        if not i:return {},0
        n=val('H',i);j=i+2
        if n>4096:raise ValueError('Invalid directory')
        return {val('H',k):a[k:k+12] for k in range(j,j+n*12,12)},val('I',j+12*n)
    def append(b):
        if len(a)%2:a.append(0)
        start=len(a);a.extend(b);return start
    def emit(entries,tail):
        return append(pack('H',len(entries))+b''.join(entries[k] for k in sorted(entries))+pack('I',tail))
    main,tail=directory(val('I',4))
    sub,xtail=directory(struct.unpack_from(fmt+'I',main[34665],8)[0] if 34665 in main else 0)
    dt=parse(iso);date=dt.strftime('%Y:%m:%d %H:%M:%S')
    def field(out,tag,string):
        b=string.encode('ascii')+b'\0'
        out[tag]=pack('HHI',tag,2,len(b))+(b.ljust(4,b'\0') if len(b)<=4 else pack('I',append(b)))
    for key in (36867,36868):field(sub,key,date)
    for key in (36881,36882):field(sub,key,iso[-6:])
    for key in (37521,37522):
        if dt.microsecond or key in sub:field(sub,key,f'{dt.microsecond:06}')
    main[34665]=pack('HHII',34665,4,1,emit(sub,xtail))
    a[4:8]=pack('I',emit(main,tail))
    return bytes(a)

def jpeg(p,iso):
    raw=p.read_bytes()
    if raw[:2]!=b'\xff\xd8':raise ValueError('Invalid JPEG')
    def segment(data):
        if len(data)>65533:raise ValueError('APP1 metadata too large for safe export')
        return b'\xff\xe1'+struct.pack('>H',len(data)+2)+data
    pos=2;chunks=[];seen=False
    while raw[pos:pos+2]!=b'\xff\xda':
        if pos+4>len(raw) or raw[pos]!=255:raise ValueError('Invalid JPEG header')
        end=pos+2+int.from_bytes(raw[pos+2:pos+4],'big')
        if end<=pos+3 or end>len(raw):raise ValueError('Invalid segment')
        data=raw[pos+4:end];part=raw[pos:end]
        if part[1]==225 and data.startswith(b'Exif\0\0'):
            if seen:raise ValueError('Multiple EXIF blocks')
            part=segment(data[:6]+retime(data[6:],iso));seen=True
        elif part[1]==225 and data.startswith(b'http://ns.adobe.com/xap/1.0/\0'):
            header,packet=data.split(b'\0',1)
            if b'DateTimeOriginal' in packet or b'DateCreated' in packet or b'CreateDate' in packet:
                part=segment(header+b'\0'+media.patched(packet,{'date':iso}))
        chunks.append(part);pos=end
    if not seen:chunks.insert(0,segment(b'Exif\0\0'+retime(None,iso)))
    return b'\xff\xd8'+b''.join(chunks)+raw[pos:]

def export(s,d,progress,destination=None):
    check(s);mode=d['mode'];clock=times(s,d);items=d['items']
    dest=destination(s) if destination else fresh(s.out,'Fieldmark Track');s.last=dest
    result=dict(path=str(dest),photos=0,sidecars=0,errors=[],completed=[])
    for n,item in enumerate(items):
        r=s.assets[item['id']];rel=r['file'];i=r['id']
        progress('Exporting '+r['name'],n,len(items))
        try:
            if not r['editable']:raise ValueError('Read only')
            src=s.src/rel;verify(src,s.src,r['stat']);data=xmp(src)
            if hashlib.sha256(data).hexdigest()!=r['hash']:raise ValueError('Sidecar changed')
            changes=clean(item['patch']);image=None
            timed=bool(d.get('dates',{}).get(str(i)) or d['offsets'].get(str(i)))
            if timed and i not in clock:raise ValueError('Missing capture time')
            if mode=='jpeg':
                if r['ext'] not in ('jpg','jpeg'):raise ValueError('JPEG only')
                if timed:
                    image=jpeg(src,clock[i][1]);changes['date']=None
                else:image=src.read_bytes()
            elif timed:changes['date']=clock[i][1]
            # A full export also includes files without any workspace edits.
            # Preserve source XMP verbatim when possible, including vendor fields.
            if not data:
                _,data,_=media.embedded(src)
                if not data:
                    original=r['m']
                    base={k:original[k] for k in ('description','tags','rating') if original.get(k) is not None}
                    if original.get('lat') is not None and original.get('lon') is not None:
                        base.update({k:original[k] for k in ('lat','lon','alt') if original.get(k) is not None})
                    changes={**clean(base),**changes}
            packet=data if data and not changes else media.patched(data,changes)
            check(s);out=dest/rel
            if dest.resolve()!=dest or out.resolve()!=out:raise ValueError('Output path changed')
            out.parent.mkdir(exist_ok=True,parents=True)
            if image is not None:
                write(out,image);result['photos']+=1
            write(out.with_name(out.name+'.xmp'),packet);result['sidecars']+=1
            result['completed'].append(i)
        except Exception as e:result['errors'].append(rel+' · '+str(e))
    write(dest/'Export report.json',enc(result))
    return result
