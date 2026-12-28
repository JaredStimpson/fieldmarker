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
    mounts.PHOTOS, mounts.TRACKS, mounts.MAPS, mounts.OUTPUT = [
        Path(tmp)/name for name in ('photos','tracks','maps','metadataOut')]
    for root in (mounts.PHOTOS,mounts.TRACKS,mounts.MAPS,mounts.OUTPUT):root.mkdir()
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
                job=post({'op':'poll'})
                if not job['busy']:
                    assert 'error' not in job,job
                    return job['result']
                time.sleep(.025)
            raise TimeoutError(op)
        return result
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
    resumed=api('resume',path=path)
    assert resumed['project']['selection']==[0]
    uid=resumed['uid']
    gps=mounts.TRACKS/'sample.gpx'
    gps.write_text('<gpx><trk><trkseg><trkpt lat="34" lon="-119"><time>2026-01-01T12:00:00Z</time></trkpt></trkseg></trk></gpx>')
    recordings=api('tracks',uid=uid,paths=[str(gps)])
    assert recordings['tracks'] and recordings['tracks'][0]['pts'],recordings['errors']
    result=api('export',uid=uid,mode='jpeg',zone='UTC',force=False,offsets={},dates={},
               items=[dict(id=0,patch=dict(lat=34,lon=-119))])
    assert result['sidecars']==result['photos']==1 and not result['errors'],result
    assert list(mounts.PHOTOS.iterdir())==[photo] and photo.read_bytes()==before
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
    archive.write_bytes(header+index+pixels)
    endpoint='/downloader/api'
    estimate=api('estimate',endpoint,source=str(archive),satellite=True,low=0,high=15,
                 rings=[[[-120,33],[-119,33],[-119,34],[-120,34]]])
    assert estimate['tiles']==1
    extracted=api('download',endpoint,name='Sample',out=str(mounts.MAPS))
    assert extracted in api('maps',path=str(mounts.MAPS))
    assert api('load',path=extracted)['type']==2
    assert request('/tile?z=0&x=0&y=0')==pixels
    http.shutdown()
    print('Passed login, picker, preview, workspace recovery, GPS import, export and offline map checks.')
