"""Only show and accept paths inside the corresponding bind mount."""
import os
import json
import re
import shutil
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

PHOTOS=Path('/photos')
OUTPUT=Path('/metadataOut')
MAPS=Path('/maps')
TRACKS=Path('/tracks')
SAVES=Path('/saves')
CACHE=Path('/cache')
storage_lock=threading.RLock()
uploading=set()
def picker_roots():
    return {
        'src':(PHOTOS,()), 'out':(OUTPUT,()), 'output':(MAPS,()),
        'file':(MAPS,('.pmtiles',)), 'workspace':(SAVES,('.fmtrack',)), 'legacy':(OUTPUT,('.fmtrack',)),
        'recovery':(CACHE,('.fmtrack',)),
        'tracks':(TRACKS,('.fit','.gpx','.tcx','.json','.kml','.kmz'))
    }

kinds=picker_roots()

def checked(value,kind,folder=False):
    root,suffixes=kinds[kind]
    p=Path(value)
    if not p.is_relative_to(root) or p.resolve(strict=True)!=p:
        raise ValueError(f'Select a path within {root}. Links are excluded.')
    if folder or not suffixes:
        if not p.is_dir():raise ValueError('Choose a folder.')
    elif not p.is_file() or p.suffix.lower() not in suffixes:
        raise ValueError('Choose a supported file.')
    return str(p)

def browse(d):
    kind=d['kind']
    root,suffixes=kinds[kind]
    path=Path(checked(d.get('path') or root,kind,True))
    dirs=[];files=[]
    with os.scandir(path) as entries:
        for entry in entries:
            if entry.name.startswith('.fieldmark-'):continue
            if entry.is_dir(follow_symlinks=False):dirs.append(entry.name)
            elif suffixes and entry.name.lower().endswith(suffixes) and entry.is_file(follow_symlinks=False):
                files.append(entry.name)
    return dict(path=str(path),root=str(root),parent=str(path.parent) if path!=root else None,
                dirs=sorted(dirs,key=str.casefold),files=sorted(files,key=str.casefold),folder=not suffixes)

def directories(d):
    if not d.get('src'):raise ValueError('Choose a photo folder.')
    for k in ('src','out'):d[k]=checked(d[k],k)

def source(value):
    if value in ('streets','terrain','planetarble'):return value
    if value.startswith('https://'):
        u=urlsplit(value)
        hosts=[v.strip().lower() for v in os.getenv('ARCHIVE_HOSTS','').split(',') if v.strip()]
        if u.hostname not in hosts or u.username or u.password or u.port not in (443,None):
            raise ValueError('Use a file in /maps or configure its HTTPS host in ARCHIVE_HOSTS.')
        return value
    return checked(value,'file')

def dispatch(engine,d):
    op=d['op']
    if op=='uploadCheck':
        dest=upload_path(d['kind'],d['name'])
        if dest.is_symlink() or dest.is_dir():raise ValueError('Name is already in use.')
        return dict(path=str(dest),skipped=True) if dest.exists() else None
    if op=='browse':return browse(d)
    if op=='manage':return manage(d)
    if op=='mapcities':d['out']=str(CACHE)
    if op=='clear':
        if engine.MODE!='photos' or engine.job.get('busy'):raise ValueError('Wait for the operation to finish.')
        if engine.state and d.get('uid')!=engine.state.uid:raise ValueError('Another workspace is open. Refresh this tab.')
        engine.release()
        return True
    if op=='defaultOutput':return str(OUTPUT)
    if op=='default':return str(MAPS)
    if op=='open':directories(d)
    if op=='resume':
        kind=next((k for k in ('workspace','legacy','recovery') if Path(d['path']).is_relative_to(kinds[k][0])),'workspace')
        d['path']=checked(d['path'],kind)
    if op=='maps':d['path']=checked(d['path'],'output')
    if op=='load':d['path']=checked(d['path'],'file')
    if op=='tracks':d['paths']=[checked(p,'tracks') for p in d['paths']]
    if op=='download':d['out']=checked(d['out'],'output')
    if op=='estimate':
        d['source']=source(d['source'])
        if d.get('labelSource'):d['labelSource']=source(d['labelSource'])
    return engine.action(d)

def identity(path):
    st=path.lstat()
    return f'{st.st_dev}:{st.st_ino}:{st.st_mtime_ns}:{st.st_size}'

def writable():
    return {'maps':MAPS,'tracks':TRACKS,'saves':SAVES,'output':OUTPUT,'cache':CACHE}

def child(root,value):
    path=Path(value)
    if not path.is_relative_to(root) or path.resolve(strict=True)!=path:
        raise ValueError('Choose an item under the selected mount. Links are excluded.')
    return path

def manage(d):
    root=writable()[d['area']]
    path=child(root,d.get('path') or root)
    if not path.is_dir():raise ValueError('Choose a directory.')
    items=[]
    for p in path.iterdir():
        if p.is_symlink() or p.name.startswith('.fieldmark-'):continue
        if p.is_file() or p.is_dir():
            items.append(dict(name=p.name,folder=p.is_dir(),stamp=identity(p),size=p.stat().st_size))
    return dict(path=str(path),parent=str(path.parent) if path!=root else None,
                items=sorted(items,key=lambda p:(not p['folder'],p['name'].casefold())))

def remove(d,editor,downloader):
    root=writable()[d['area']]
    with storage_lock:
        path=child(root,d['path'])
        if path==root or path.name.startswith('.fieldmark-') or identity(path)!=d['stamp']:
            raise ValueError('Item changed or protected. Refresh the list.')
        if uploading or any(m.job.get('busy') for m in (editor,downloader)):
            raise ValueError('Wait for active transfers and jobs to finish.')
        protected=[]
        if editor.state:
            protected.extend([editor.state.out,getattr(editor.state,'save_path',None)])
            protected.extend(getattr(editor.state,'recordings',[]))
        for layer in (editor.archive,editor.overlay):
            if layer:protected.append(Path(layer.path))
        if downloader.planned:
            protected.extend(Path(x[0].path) for x in downloader.planned if not x[0].remote)
        if any(p and p.is_relative_to(path) for p in protected):
            raise ValueError('This item is in use. Clear the workspace or change the map estimate first.')
        if path.is_dir():shutil.rmtree(path)
        elif path.is_file():path.unlink()
        else:raise ValueError('Unsupported item.')
    return True

def upload_path(kind,name):
    if kind not in ('tracks','file'):raise ValueError('Choose a track or map.')
    root,suffixes=kinds[kind]
    if not name or name.startswith('.') or Path(name).name!=name or '\\' in name or Path(name).suffix.lower() not in suffixes:
        raise ValueError('Unsupported filename or format.')
    return root/name

def upload(kind,name,length,stream):
    dest=upload_path(kind,name)
    root=dest.parent
    result={'path':str(dest),'skipped':True}
    with storage_lock:
        if dest.is_symlink() or dest.is_dir():raise ValueError('Name is already in use.')
        if dest.exists():return result
        if dest in uploading:raise ValueError('That upload is still running.')
        if length<=0 or length>shutil.disk_usage(root).free:raise ValueError('Empty file or insufficient space.')
        uploading.add(dest)
    try:
        with tempfile.NamedTemporaryFile(dir=root,prefix='.fieldmark-') as f:
            left=length
            while left:
                block=stream.read(min(1024*1024,left))
                if not block:raise ValueError('Upload interrupted')
                left-=len(block)
                f.write(block)
            f.flush()
            os.fsync(f.fileno())
            try:os.link(f.name,dest)
            except FileExistsError:return result
            result['skipped']=False
            return result
    finally:
        with storage_lock:uploading.discard(dest)

def title(value):
    return re.sub(r'[^\w .()\-]+','_',str(value))[:110].strip(' .') or 'Workspace'

def save(s,d):
    pr=d['project']
    label=title(pr.get('workspaceName') or s.src.name)
    old=getattr(s,'save_path',None)
    dest=SAVES/(label+'.fmtrack')
    s.recordings=[Path(t['path']) for t in pr.get('tracks',[])]
    doc=dict(version='track1',src=str(s.src),out=str(s.out),recursive=s.recursive,project=pr,
             files={str(r['id']):[r['file'],r['stat'],r['hash']] for r in s.assets if r['editable']})
    with storage_lock:
        if old!=dest:
            i=2
            while os.path.lexists(dest):
                dest=SAVES/f'{label} ({i}).fmtrack'
                i+=1
        elif old.is_symlink() or identity(old)!=s.saved_stat:
            raise ValueError('Saved workspace changed. Enter a different name to save a copy.')
        pr['workspaceName']=dest.stem
        data=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
        fd,tmp=tempfile.mkstemp(dir=SAVES,prefix='.fieldmark-')
        try:
            with os.fdopen(fd,'wb') as f:
                f.write(data);f.flush();os.fsync(f.fileno())
            if dest==old:
                recovery=CACHE/'recovery'
                recovery.mkdir(exist_ok=True)
                child(CACHE,recovery)
                with tempfile.NamedTemporaryFile(dir=recovery,prefix='.fieldmark-',delete=False) as backup:
                    with old.open('rb') as prev:shutil.copyfileobj(prev,backup)
                os.replace(backup.name,recovery/dest.name)
                os.replace(tmp,dest)
            else:os.link(tmp,dest)
        finally:Path(tmp).unlink(missing_ok=True)
        s.save_path=dest
        s.saved_stat=identity(dest)
        return str(dest)

def export_folder(s):
    name=getattr(s,'save_path',s.src).stem
    base=datetime.now().strftime('%Y-%m-%d %H-%M-%S')+' - '+title(name)
    i=1
    while True:
        folder=s.out/(base if i==1 else f'{base} ({i})')
        try:folder.mkdir();return folder
        except FileExistsError:i+=1
