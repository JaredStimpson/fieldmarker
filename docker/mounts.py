"""Only show and accept paths inside the corresponding bind mount."""
import os
from pathlib import Path
from urllib.parse import urlsplit

PHOTOS=Path('/photos')
OUTPUT=Path('/metadataOut')
MAPS=Path('/maps')
TRACKS=Path('/tracks')
def picker_roots():
    return {
        'src':(PHOTOS,()), 'out':(OUTPUT,()), 'output':(MAPS,()),
        'file':(MAPS,('.pmtiles',)), 'workspace':(OUTPUT,('.fmtrack',)),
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
            if entry.is_dir(follow_symlinks=False):dirs.append(entry.name)
            elif suffixes and entry.name.lower().endswith(suffixes) and entry.is_file(follow_symlinks=False):
                files.append(entry.name)
    return dict(path=str(path),parent=str(path.parent) if path!=root else None,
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
    if op=='browse':return browse(d)
    if op=='defaultOutput':return str(OUTPUT)
    if op=='default':return str(MAPS)
    if op=='open':directories(d)
    if op=='resume':d['path']=checked(d['path'],'workspace')
    if op=='maps':d['path']=checked(d['path'],'output')
    if op=='load':d['path']=checked(d['path'],'file')
    if op=='tracks':d['paths']=[checked(p,'tracks') for p in d['paths']]
    if op in ('mapcities','download'):d['out']=checked(d['out'],'output')
    if op=='estimate':
        d['source']=source(d['source'])
        if d.get('labelSource'):d['labelSource']=source(d['labelSource'])
    return engine.action(d)
