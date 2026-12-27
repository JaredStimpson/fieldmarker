"""Read JPEG/NEF metadata without a RAW decoder. Only emit in-memory XML and previews."""
import io, os, struct, math, re, datetime
from xml.dom import minidom as dom
from pathlib import Path
try:
    from PIL import Image, ImageOps
except ImportError:
    Image=None
NS=dict(x='adobe:ns:meta/',rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#',
        dc='http://purl.org/dc/elements/1.1/',exif='http://ns.adobe.com/exif/1.0/',
        xmp='http://ns.adobe.com/xap/1.0/',photoshop='http://ns.adobe.com/photoshop/1.0/',
        tiff='http://ns.adobe.com/tiff/1.0/',digiKam='http://www.digikam.org/ns/1.0/',
        lr='http://ns.adobe.com/lightroom/1.0/')
FIELDS={'description':['dc:description','tiff:ImageDescription'],'rating':['xmp:Rating'],
        'date':['exif:DateTimeOriginal','photoshop:DateCreated','exif:SubSecDateTimeOriginal','xmp:CreateDate','exif:DateTimeDigitized'],
        'tags':['digiKam:TagsList','lr:HierarchicalSubject','dc:subject'],
        'lat':['exif:GPSLatitude'],'lon':['exif:GPSLongitude'],'alt':['exif:GPSAltitude']}
def coord(value):
    s=str(value).strip().upper()
    v=[float(x) for x in re.findall(r'[-+]?\d+(?:\.\d+)?',s)]
    if not v or len(v)>3:raise ValueError('Invalid GPS')
    return round((-1 if s.endswith(('W','S')) or v[0]<0 else 1)*sum(abs(a)/60**i for i,a in enumerate(v)),8)
def gps(v,k):
    m=round(abs(v)*60000000)
    return f'{m//60000000},{m%60000000/1000000:.6f}'+('NS' if k=='lat' else 'EW')[v<0]
def xml(data):
    if data:
        if len(data)>24000000 or b'<!DOCTYPE' in data.upper().replace(b'\x00',b''):raise ValueError('Unsupported XMP document')
        return dom.parseString(data.rstrip(b'\x00') if data[:2] not in (b'\xff\xfe',b'\xfe\xff') else data)
    return dom.parseString(f'<x:xmpmeta xmlns:x="{NS["x"]}"><rdf:RDF xmlns:rdf="{NS["rdf"]}"><rdf:Description rdf:about=""/></rdf:RDF></x:xmpmeta>')
def parts(doc):
    for d in doc.getElementsByTagNameNS(NS['rdf'],'Description'):
        if d.parentNode.localName=='RDF':yield d
def matching(d,q):
    p,n=q.split(':')
    a=d.getAttributeNodeNS(NS[p],n)
    if a:yield a
    for e in d.childNodes:
        if e.namespaceURI==NS[p] and e.localName==n:yield e
def content(e):
    if e.nodeType in (e.TEXT_NODE,e.CDATA_SECTION_NODE):return e.data
    return ''.join(content(a) for a in e.childNodes).strip()
def vals(doc,q):
    for d in parts(doc):
        for e in matching(d,q):
            if e.nodeType==e.ATTRIBUTE_NODE:return [e.value]
            items=e.getElementsByTagNameNS(NS['rdf'],'li')
            if items:return [content(it) for it in items]
            return [content(e)]
    return []
def readxml(data):
    doc=xml(data);out={}
    if not list(parts(doc)):raise ValueError('No XMP description')
    for k,qs in FIELDS.items():
        for q in qs:
            vs=vals(doc,q)
            if not vs:continue
            v=vs[0]
            try:
                if k=='tags':v=', '.join(x.replace('|','/') for x in vs)
                if k in ('lat','lon'):v=coord(v)
                if k=='alt':
                    a,_,b=v.partition('/');v=float(a)/float(b or 1)*(-1 if vals(doc,'exif:GPSAltitudeRef')==['1'] else 1)
                if k=='rating':v=int(v)
                out[k]=v
            except (ValueError,ZeroDivisionError):pass
            break
    return out
def patched(data,edits):
    doc=xml(data); ds=list(parts(doc))
    if not ds:raise ValueError('Cannot safely merge this XMP')
    root=ds[0].parentNode
    new=doc.createElementNS(NS['rdf'],'rdf:Description')
    for k,v in NS.items():new.setAttribute('xmlns:'+k,v)
    new.setAttributeNS(NS['rdf'],'rdf:about','')
    def add(parent,name,txt=None):
        e=doc.createElementNS(NS[name.split(':')[0]],name);parent.appendChild(e)
        if txt is not None:e.appendChild(doc.createTextNode(str(txt)))
        return e
    for k,v in edits.items():
        qs=FIELDS[k]+(['exif:GPSAltitudeRef'] if k=='alt' else [])
        for q in qs:
            existed=False
            for d in ds:
                for old in list(matching(d,q)):
                    existed=True
                    if old.nodeType==old.ATTRIBUTE_NODE:d.removeAttributeNode(old)
                    else:d.removeChild(old)
            if v in (None,''):continue
            if q in ('exif:SubSecDateTimeOriginal','exif:DateTimeDigitized','xmp:CreateDate') and not existed:continue
            if k=='tags':
                items=add(add(new,q),'rdf:Bag')
                for t in v.split(','):add(items,'rdf:li',t.strip().replace('/','|') if q.startswith('lr:') else t.strip())
            elif q=='dc:description':
                item=add(add(add(new,q),'rdf:Alt'),'rdf:li',v)
                item.setAttribute('xml:lang','x-default')
            elif k in ('lat','lon'):add(new,q,gps(v,k))
            elif k=='alt':add(new,q,str(int(v<0)) if q.endswith('Ref') else f'{round(abs(v)*1000)}/1000')
            else:add(new,q,v)
    root.appendChild(new)
    out=doc.toxml(encoding='utf-8')
    check=readxml(out)
    for k,v in edits.items():
        if v in (None,''):
            if k in check:raise ValueError('Could not clear '+k)
        elif k in ('lat','lon','alt'):
            if abs(check[k]-v)>.001:raise ValueError('GPS verification failed')
        elif check.get(k)!=v:raise ValueError('XMP verification failed for '+k)
    return out

def tiff(f,base,limit):
    def read(i,n):
        if i<0 or n>24000000 or i+n>limit:raise ValueError('Out of range TIFF offset')
        f.seek(i+base);v=f.read(n)
        if len(v)!=n:raise ValueError('Short TIFF')
        return v
    endian={b'II':'<',b'MM':'>'}[read(0,2)]
    def num(t,data):return struct.unpack(endian+t,data)[0]
    done=set();main={};gpsd={};previews=[];packet=b''
    def visit(i,kind='main'):
        nonlocal packet
        if not i or i in done or len(done)>30:return
        done.add(i);n=num('H',read(i,2))
        if n>4096:return
        fields={}
        for j in range(n):
            a=read(i+2+j*12,12);tag,t,count=struct.unpack(endian+'HHI',a[:8])
            if tag not in (1,2,3,4,5,6,271,272,274,306,330,513,514,700,33434,33437,34665,34853,34855,36867,37521,36881,37386,42036):continue
            try:
                if t not in (1,2,3,4,5,7) or count>24000000:continue
                size={1:1,2:1,3:2,4:4,5:8,7:1}[t];length=size*count
                a=a[8:8+length] if length<=4 else read(num('I',a[8:]),length)
                if tag==700:packet=a;continue
                if t==2:v=a.rstrip(b'\0').decode('utf8','replace').strip()
                elif count>64:continue
                elif t==5:v=[b/c for b,c in struct.iter_unpack(endian+'II',a)]
                else:v=list(struct.unpack(endian+str(count)+{1:'B',3:'H',4:'I',7:'B'}[t],a))
                fields[tag]=v[0] if isinstance(v,list) and len(v)==1 else v
            except (ValueError,ZeroDivisionError,struct.error):continue
        if kind=='gps':gpsd.update(fields);return
        if kind in ('main','exif'):main.update(fields)
        if 513 in fields and 514 in fields:
            off,size=fields[513],fields[514]
            if isinstance(off,int) and isinstance(size,int) and off+size<=limit and size<=110000000:previews.append((size,base+off))
        for k,label in [(34665,'exif'),(34853,'gps'),(330,'sub')]:
            ptr=fields.get(k,[])
            for s in ptr if isinstance(ptr,list) else [ptr]:
                if isinstance(s,int):visit(s,label)
        visit(num('I',read(i+2+n*12,4)),'sub')
    visit(num('I',read(4,4)))
    m={}
    for k,tag in [('camera',272),('lens',42036),('iso',34855),('orientation',274),('aperture',33437),('focal',37386),('shutter',33434)]:
        if tag in main:m[k]=main[tag]
    date=main.get(36867,main.get(306,''))
    if isinstance(date,str) and len(date)>=19:
        m['date']=date[:10].replace(':','-')+'T'+date[11:19]+(('.'+str(main[37521])) if str(main.get(37521,'')).isdigit() else '')+str(main.get(36881,''))
    if 2 in gpsd and 4 in gpsd:
        for k,id in [('lat',2),('lon',4)]:
            v=gpsd[id];m[k]=round(sum(x/60**a for a,x in enumerate(v))*(-1 if gpsd.get(id-1) in ['S','W'] else 1),8)
    if 6 in gpsd:m['alt']=gpsd[6]*(-1 if gpsd.get(5)==1 else 1)
    return m,packet,sorted(previews,reverse=True)
def embedded(path):
    m={};packet=b'';pre=[]
    with path.open('rb') as f:
        size=os.fstat(f.fileno()).st_size;sig=f.read(2)
        if sig in (b'II',b'MM'):return tiff(f,0,size)
        if sig!=b'\xff\xd8':return m,packet,pre
        for _ in range(256):
            code=f.read(2)
            if len(code)<2 or code[0]!=255 or code[1] in (218,217):break
            n=int.from_bytes(f.read(2),'big')-2
            if n<0:break
            pos=f.tell()
            if code[1]==225:
                data=f.read(n)
                if data.startswith(b'Exif\0\0'):m,_,pre=tiff(f,pos+6,n-6)
                if data.startswith(b'http://ns.adobe.com/xap/1.0/\x00'):packet=data.split(b'\x00',1)[1]
            f.seek(pos+n)
    return m,packet,pre
def preview(path,pre,large,orient):
    raw=path.suffix.lower() in ('.nef','.arw','.cr2','.dng','.nrw','.orf','.raf')
    if raw:
        if not pre:raise ValueError('No embedded JPEG preview')
        with path.open('rb') as f:
            n,i=pre[0] if large else next((p for p in reversed(pre) if p[0]>50000),pre[0])
            f.seek(i);source=io.BytesIO(f.read(n))
    else:source=path
    if Image:
        with Image.open(source) as im:
            s=1800 if large else 340
            im.draft('RGB',(s,s));im.thumbnail((s,s))
            if raw and orient in (3,6,8):im=im.rotate({3:180,6:270,8:90}[orient],expand=True)
            else:im=ImageOps.exif_transpose(im)
            out=io.BytesIO();im.convert('RGB').save(out,'JPEG',quality=88)
            return out.getvalue(),'image/jpeg'
    if raw:return source.getvalue(),'image/jpeg'
    if not large and pre:
        with path.open('rb') as f:
            n,i=pre[-1];f.seek(i);thumb=f.read(n)
            if thumb.startswith(b'\xff\xd8'):return thumb,'image/jpeg'
    ext=path.suffix.lower()
    if ext not in ('.jpg','.jpeg','.png','.webp','.gif','.avif'):raise ValueError('No preview')
    return path.read_bytes(),'image/'+ext[1:].replace('jpg','jpeg')
