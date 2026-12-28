"""Fieldmark's persistent, single-user HTTP entry point."""
import base64
import importlib.util
import os
import secrets
import signal
import threading
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import app
import mounts

# The existing desktop tools own their state at module scope. Give each
# interface its own jobs, cancellation event, lock and active files.
spec = importlib.util.spec_from_file_location('downloader', app.__file__)
downloader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(downloader)
downloader.MODE = 'maps'
STATIC = {'common.js','photos.js','maps.js','style.css','map.js','route.js'}
MIME = {'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css'}
TILES = ['','application/octet-stream','image/png','image/jpeg','image/webp','image/avif']


class Handler(app.Handler):
    timeout = 30

    def handleit(self, post):
        try:
            url = urlsplit(self.path)
            if not post and url.path == '/healthz':
                return self.send(b'ok','text/plain')
            token = self.headers.get('Authorization','').encode('latin1')
            if not secrets.compare_digest(token, self.server.authorization):
                self.send_response(401)
                self.send_header('WWW-Authenticate','Basic realm="Fieldmark", charset="UTF-8"')
                self.end_headers()
                return
            if url.path == '/downloader':
                self.send_response(302)
                self.send_header('Location','/downloader/')
                self.end_headers()
                return
            maps = url.path.startswith('/downloader/')
            engine = downloader if maps else app
            name = url.path.removeprefix('/downloader/' if maps else '/')
            q = parse_qs(url.query)
            if post:
                upload = name=='upload' and self.headers.get_content_type()=='application/octet-stream'
                if not upload and (name != 'api' or self.headers.get_content_type() != 'application/json'):
                    return self.send(b'Forbidden','text/plain',403)
                origin = urlsplit(self.headers.get('Origin',''))
                if origin.scheme not in ('http','https') or origin.netloc != self.headers.get('Host'):
                    return self.send(b'Forbidden','text/plain',403)
                size = int(self.headers['Content-Length'])
                if upload:
                    return self.send(app.enc(mounts.upload(q['kind'][0],q['name'][0],size,self.rfile)))
                if not 0 < size <= 16000000:raise ValueError('Invalid request size')
                d = app.json.loads(self.rfile.read(size))
                if d.get('op')=='remove':
                    with app.lock,downloader.lock:
                        return self.send(app.enc(mounts.remove(d,app,downloader)))
                with engine.lock:
                    result = mounts.dispatch(engine,d)
                return self.send(app.enc(result))
            if not maps and name == 'preview':
                return self.send(*app.preview(q['uid'][0],int(q['i'][0]),q.get('big')==['1']))
            if not maps and name == 'tile':
                layer = app.overlay if 'labels' in q else app.archive
                if not layer:return self.send(b'','text/plain',204)
                data = layer.tile(*(int(q[k][0]) for k in ('z','x','y')))
                return self.send(data,TILES[layer.kind],200 if data else 204)
            if name and name not in STATIC:return self.send(b'Not found','text/plain',404)
            p = app.HOME/'ui'/(name or engine.MODE+'.html')
            self.send(p.read_bytes(),MIME[p.suffix])
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception as exc:
            self.send(app.enc({'error':str(exc) or type(exc).__name__}),'application/json',400)


class Server(ThreadingHTTPServer):
    request_queue_size = 80

    def __init__(self,address,password):
        if not password:raise SystemExit('Set FIELDMARK_PASSWORD before starting Fieldmark.')
        self.authorization = b'Basic '+base64.b64encode(('fieldmark:'+password).encode())
        super().__init__(address,Handler)


if __name__ == '__main__':
    for root in (mounts.PHOTOS,*mounts.writable().values()):
        mode = os.R_OK | os.X_OK
        if root!=mounts.PHOTOS:mode |= os.W_OK
        if not root.is_dir() or not os.access(root,mode):
            raise SystemExit(f'Check mount and permissions for {root} (uid {os.getuid()}, gid {os.getgid()})')
    with Server(('0.0.0.0',8080),os.environ.pop('FIELDMARK_PASSWORD','')) as server:
        def stop(*args):
            downloader.cancel.set()
            threading.Thread(target=server.shutdown,daemon=True).start()
        signal.signal(signal.SIGTERM,stop)
        signal.signal(signal.SIGINT,stop)
        print('Fieldmark listening on port 8080',flush=True)
        server.serve_forever()
