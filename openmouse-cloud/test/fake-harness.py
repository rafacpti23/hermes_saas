#!/usr/bin/env python3
"""Fake do harness do OpenMausBot, só para o teste do orquestrador.

Serve GET /api/health com {"app":"openmausbot"} — o mesmo que o
harness real responde. NÃO é o OpenMausBot de verdade.
Uso: python3 fake-harness.py <porta>
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

PORT = int(sys.argv[1])


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/health":
            body = json.dumps({"app": "openmausbot", "status": "ok"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", PORT), H).serve_forever()
