from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
from engine import Engine

class Handler(BaseHTTPRequestHandler):
    agent = Engine()
    def reply(self, status, body, kind):
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        files = {'/': ('index.html','text/html; charset=utf-8'), '/app.js': ('app.js','text/javascript'), '/style.css': ('style.css','text/css')}
        if self.path not in files:
            return self.reply(404,b'Not found','text/plain')
        name, kind = files[self.path]
        self.reply(200,Path(__file__).with_name(name).read_bytes(),kind)
    def do_POST(self):
        if self.path != '/chat' or self.headers.get('Origin') != 'http://127.0.0.1:8768' or self.headers.get('Host') != '127.0.0.1:8768':
            return self.reply(403,b'Forbidden','text/plain')
        try:
            n = int(self.headers.get('Content-Length','0'))
            if not 0 < n <= 8192 or self.headers.get_content_type() != 'application/json':
                raise ValueError()
            data = json.loads(self.rfile.read(n))
            result = self.agent.respond(data['message'])
            status = 200
        except (ValueError, KeyError, TypeError):
            result, status = {'error':'Invalid input'},400
        except RuntimeError:
            result, status = {'error':'Demo request limit reached'},429
        self.reply(status,json.dumps(result).encode(),'application/json')

if __name__ == '__main__':
    print('Enterprise Agentic AI local demo: http://127.0.0.1:8768',flush=True)
    HTTPServer(('127.0.0.1',8768),Handler).serve_forever()