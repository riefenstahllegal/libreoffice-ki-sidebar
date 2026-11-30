import json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
LOG = open(os.environ.get("FAKE_LOG", "/tmp/fake_requests.jsonl"), "a")
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        b=json.dumps({"data":[{"id":"fake-1"},{"id":"fake-2"}]}).encode()
        self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        LOG.write(json.dumps(body, ensure_ascii=False)+"\n"); LOG.flush()
        last = body["messages"][-1]["content"]
        if "Korrigiere" in last or "Formuliere" in last:
            answer = "Der Mieter zahlt die Miete **monatlich im Voraus**.\nZweiter Absatz."
        elif "Formel" in last:
            answer = "=SUM(A1:A3)"
        elif "Bereinige" in last:
            answer = "Name\tBetrag\nMüller\t10\nSchmidt\t20"
        else:
            answer = "## Zusammenfassung\nDer Text regelt die **Mietzahlung**.\n- Punkt eins\n- Punkt zwei"
        self.send_response(200); self.send_header("Content-Type","text/event-stream"); self.end_headers()
        for i in range(0, len(answer), 6):
            chunk={"choices":[{"delta":{"content":answer[i:i+6]}}]}
            self.wfile.write(("data: %s\n\n" % json.dumps(chunk)).encode()); self.wfile.flush(); time.sleep(0.05)
        self.wfile.write(b"data: [DONE]\n\n")
ThreadingHTTPServer(("127.0.0.1",8765),H).serve_forever()
