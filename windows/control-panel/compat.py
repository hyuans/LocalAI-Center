"""Optional loopback aliases for clients using the macOS port layout."""
import json
import threading
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class Relay(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def route(self):
        port=self.server.server_port
        if self.headers.get('Host') not in (f'localhost:{port}',f'127.0.0.1:{port}'):
            return self.send_error(403)
        if self.headers.get('Origin') not in (None,f'http://127.0.0.1:{port}',f'http://localhost:{port}'):
            return self.send_error(403)
        if port==8098:
            self.send_response(302)
            self.send_header('Location','http://127.0.0.1:8765/monitor')
            self.end_headers()
            return
        if (self.command,self.path) not in [('GET','/v1/models'),('POST','/v1/chat/completions')]:
            return self.send_error(404)
        self.connection.settimeout(30)
        started=False
        upstream=None
        center=HTTPConnection('127.0.0.1',8765,timeout=5)
        try:
            body=None
            if self.command=='POST':
                size=int(self.headers.get('Content-Length','0'))
                if not 0<size<=32*1024*1024 or self.headers.get('Transfer-Encoding'):
                    return self.send_error(413)
                body=self.rfile.read(size)
            center.request('GET','/api/status')
            state=json.load(center.getresponse())
            target=next((m['port'] for m in state['models'] if m['id']==state['active']),None)
            if state['busy'] or state['phase']!='running' or target not in (8003,8080,8091):
                return self.send_error(503)
            upstream=HTTPConnection('127.0.0.1',target,timeout=360)
            upstream.request(self.command,self.path,body,{'Content-Type':'application/json'})
            res=upstream.getresponse()
            self.send_response(res.status)
            self.send_header('Content-Type',res.getheader('Content-Type','application/json'))
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            started=True
            while chunk:=res.read1(65536):
                self.wfile.write(chunk)
        except (OSError,ValueError,KeyError):
            if not started:self.send_error(502)
        finally:
            center.close()
            if upstream:upstream.close()
    do_POST=do_GET=route

if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',8097),Relay) as api, ThreadingHTTPServer(('127.0.0.1',8098),Relay) as monitor:
        threading.Thread(target=monitor.serve_forever,daemon=True).start()
        api.serve_forever()
