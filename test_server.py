import unittest, threading, http.client, json
from http.server import HTTPServer
from server import Handler
from engine import Engine
class BrowserTests(unittest.TestCase):
    def test_http(self):
        Handler.agent=Engine(1)
        s=HTTPServer(('127.0.0.1',0),Handler)
        t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
        c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=3)
        try:
            c.request('GET','/'); r=c.getresponse(); self.assertEqual(r.status,200); self.assertIn(b'Enterprise Agentic AI',r.read())
            c.request('GET','/../agent.py'); r=c.getresponse(); self.assertEqual(r.status,404); r.read()
            body=json.dumps({'message':'refund'})
            c.request('POST','/chat',body,{'Content-Type':'application/json'}); r=c.getresponse(); self.assertEqual(r.status,403); r.read()
            h={'Content-Type':'application/json','Origin':'http://127.0.0.1:8768','Host':'127.0.0.1:8768'}
            c.request('POST','/chat',body,h); r=c.getresponse(); self.assertEqual(r.status,200); self.assertFalse(json.loads(r.read())['executed'])
            c.request('POST','/chat',body,h); r=c.getresponse(); self.assertEqual(r.status,429); r.read()
        finally: c.close(); s.shutdown(); s.server_close(); t.join()