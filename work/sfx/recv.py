# Tiny receiver: the test page POSTs raw float32 sample data, this writes 16-bit WAVs into work/sfx/wav/.
# Run: python -I recv.py  (listens on 127.0.0.1:8799)
import os, sys, struct, wave, json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'wav')
os.makedirs(OUT, exist_ok=True)


class H(BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()

    def do_POST(self):
        q = parse_qs(urlparse(self.path).query)
        n = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(n)
        if q.get('json'):
            name = os.path.basename(q['json'][0])
            with open(os.path.join(OUT, name + '.json'), 'wb') as f:
                f.write(body)
        else:
            name = os.path.basename(q['name'][0])
            sr = int(q['sr'][0])
            cnt = len(body) // 4
            vals = struct.unpack('<%df' % cnt, body[:cnt * 4])
            pcm = b''.join(struct.pack('<h', max(-32767, min(32767, int(round(v * 32767))))) for v in vals)
            with wave.open(os.path.join(OUT, name + '.wav'), 'wb') as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm)
        self.send_response(200); self._cors(); self.end_headers(); self.wfile.write(b'ok')

    def log_message(self, *a):
        pass


HTTPServer(('127.0.0.1', 8799), H).serve_forever()
