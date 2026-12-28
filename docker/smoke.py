"""Run via build.sh inside an isolated container with empty scratch mounts."""
import atlas
import io
import struct
import base64
import json
import threading
import tempfile
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from PIL import Image
import mounts
from server import Server

with tempfile.TemporaryDirectory() as tmp, Server(('127.0.0.1',0),'local-check') as http:
    # No real user files are touched even when this script is run manually.
    mounts.PHOTOS, mounts.TRACKS, mounts.MAPS, mounts.OUTPUT, mounts.SAVES, mounts.CACHE = [
        Path(tmp)/name for name in ('photos','tracks','maps','metadataOut','saves','cache')]
    for root in (mounts.PHOTOS,mounts.TRACKS,mounts.MAPS,mounts.OUTPUT,mounts.SAVES,mounts.CACHE):root.mkdir()
    mounts.kinds=mounts.picker_roots()
    threading.Thread(target=http.serve_forever,daemon=True).start()
    base='http://127.0.0.1:'+str(http.server_port)
    headers={'Authorization':'Basic '+base64.b64encode(b'fieldmark:local-check').decode(),
             'Origin':base,'Content-Type':'application/json'}
    def request(path,body=None):
        with urlopen(Request(base+path,body,headers),timeout=10) as r:return r.read()
    def api(op,endpoint='/api',**data):
        def post(d):return json.loads(request(endpoint,json.dumps(d).encode()))
        result=post(dict(op=op,**data))
        if isinstance(result,dict) and result.get('task'):
            for _ in range(200):
                job=post({'op':'poll','ticket':result['ticket']})
                if not job['busy']:
                    assert 'error' not in job,job
                    return job['result']
                time.sleep(.025)
            raise TimeoutError(op)
        return result
    def upload(kind,name,data):
        req=Request(base+'/upload?kind='+kind+'&name='+name,data,{**headers,'Content-Type':'application/octet-stream'})
        with urlopen(req,timeout=10) as r:return json.loads(r.read())
    def denied(func,*args,**kw):
        try:func(*args,**kw)
        except HTTPError as exc:assert exc.code==400
        else:raise AssertionError('Unexpected access')
    try:
        urlopen(base+'/',timeout=5)
        raise AssertionError('Missing login challenge')
    except HTTPError as exc:assert exc.code==401
    assert b'Fieldmark' in request('/') and b'Downloader' in request('/downloader/')
    assert json.loads(request('/downloader/api',b'{"op":"default"}'))==str(mounts.MAPS)
    assert api('browse',kind='src')['path']==str(mounts.PHOTOS)
    assert api('defaultOutput')==str(mounts.OUTPUT)
    try:
        api('browse',kind='src',path='/etc')
        raise AssertionError('Unexpected path access')
    except HTTPError as exc:assert exc.code==400
    photo=mounts.PHOTOS/'sample.jpg'
    Image.new('RGB',(64,48),'red').save(photo)
    before=photo.read_bytes()
    info=api('open',src=str(mounts.PHOTOS),out=str(mounts.OUTPUT),recursive=False)
    uid=info['uid']
    assert request('/preview?uid='+uid+'&i=0')
    project=dict(offsets={},manual={},meta={},selection=[0],current=0)
    path=api('save',uid=uid,auto=True,project=project)
    assert Path(path)==mounts.SAVES/'photos.fmtrack'
    project['workspaceName']='Beach day'
    path=api('save',uid=uid,auto=False,project=project)
    assert Path(path)==mounts.SAVES/'Beach day.fmtrack'
    assert api('save',uid=uid,auto=True,project=project)==path
    assert (mounts.CACHE/'recovery'/'Beach day.fmtrack').exists()
    resumed=api('resume',path=path)
    assert resumed['project']['selection']==[0]
    uid=resumed['uid']
    gps=mounts.TRACKS/'sample.gpx'
    body=b'<gpx><trk><trkseg><trkpt lat="34" lon="-119"><time>2026-01-01T12:00:00Z</time></trkpt></trkseg></trk></gpx>'
    assert not upload('tracks',gps.name,body)['skipped']
    assert upload('tracks',gps.name,b'duplicate')['skipped'] and gps.read_bytes()==body
    denied(upload,'tracks','..%2Fbad.gpx',body)
    denied(upload,'src','x.jpg',body)
    denied(api,'manage',area='photos')
    denied(api,'remove',area='output',path=str(mounts.OUTPUT),stamp=mounts.identity(mounts.OUTPUT))
    link=mounts.TRACKS/'link'
    link.symlink_to(mounts.PHOTOS)
    denied(api,'remove',area='tracks',path=str(link/photo.name),stamp=mounts.identity(photo))
    recordings=api('tracks',uid=uid,paths=[str(gps)])
    assert recordings['tracks'] and recordings['tracks'][0]['pts'],recordings['errors']
    result=api('export',uid=uid,mode='jpeg',zone='UTC',force=False,offsets={},dates={},
               items=[dict(id=0,patch=dict(lat=34,lon=-119))])
    assert result['sidecars']==result['photos']==1 and not result['errors'],result
    assert Path(result['path']).name.endswith(' - Beach day')
    denied(api,'remove',area='tracks',path=str(gps),stamp=mounts.identity(gps))
    assert list(mounts.PHOTOS.iterdir())==[photo] and photo.read_bytes()==before
    # Re-open an already processed directory. Re-export twice with zero edits.
    prior=Path(result['path'])
    sidecar=prior/'sample.jpg.xmp'
    original=sidecar.read_bytes()
    import shutil
    shutil.copyfile(sidecar,photo.with_suffix('.xmp'))
    again=api('open',src=str(mounts.PHOTOS),out=str(mounts.OUTPUT),recursive=False)
    uid=again['uid']
    assert again['items'][0]['side'] and again['items'][0]['m']['lat']==34
    destinations=set()
    for mode in ('xmp','jpeg','jpeg'):
        run=api('export',uid=uid,mode=mode,zone='UTC',force=False,offsets={},dates={},items=[dict(id=0,patch={})])
        assert run['completed']==[0] and not run['errors'],run
        target=Path(run['path'])
        assert target not in destinations
        destinations.add(target)
        assert (target/'sample.jpg.xmp').read_bytes()==original
        if mode=='jpeg':assert (target/'sample.jpg').read_bytes()==before
    assert photo.with_suffix('.xmp').read_bytes()==original and sidecar.read_bytes()==original
    # A tiny PMTiles v3 raster takes the same path as a local satellite archive.
    png=io.BytesIO()
    Image.new('RGB',(32,32),'green').save(png,'PNG')
    pixels=png.getvalue()
    index=atlas.pack([(0,1,len(pixels),0)])
    header=bytearray(127)
    header[:8]=b'PMTiles\x03'
    offset=len(header)+len(index)
    struct.pack_into('<11Q',header,8,127,len(index),offset,0,offset,0,offset,len(pixels),1,1,1)
    header[96:102]=bytes([1,2,1,2,0,0])
    struct.pack_into('<4i',header,102,-1800000000,-850000000,1800000000,850000000)
    archive=mounts.MAPS/'source.pmtiles'
    assert not upload('file',archive.name,header+index+pixels)['skipped']
    endpoint='/downloader/api'
    estimate=api('estimate',endpoint,source=str(archive),satellite=True,low=0,high=15,
                 rings=[[[-120,33],[-119,33],[-119,34],[-120,34]]])
    assert estimate['tiles']==1
    extracted=api('download',endpoint,name='Sample',out=str(mounts.MAPS))
    assert extracted in api('maps',path=str(mounts.MAPS))
    assert api('load',path=extracted)['type']==2
    assert request('/tile?z=0&x=0&y=0')==pixels
    import app
    assert not app.job
    assert api('clear',uid=uid)
    assert app.state is app.archive is app.overlay is None
    assert app.preview.cache_info().currsize==0 and Path(path).exists()
    assert api('remove',area='tracks',path=str(gps),stamp=mounts.identity(gps))
    assert not gps.exists()
    folder=Path(result['path'])
    assert api('remove',area='output',path=str(folder),stamp=mounts.identity(folder))
    assert not folder.exists() and photo.read_bytes()==before
    http.shutdown()
    print('Passed login, picker, preview, workspace recovery, GPS import, export and offline map checks.')
