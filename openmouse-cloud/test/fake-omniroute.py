#!/usr/bin/env python3
"""Fake do OmniRoute, só para o teste do orquestrador.

Imita o subconjunto da API de gerenciamento que o orquestrador usa
(mesmos paths do cliente do Hermes SaaS, que fala com o gateway de verdade
em ai.ramelseg.com.br):

  GET  /api/keys                  -> 200 {"keys": [...]}
  POST /api/keys                  -> 201 {"id": "or-key-N", "key": "sk-or-fake-..."}
  DELETE /api/keys/{id}           -> 200 {}
  GET  /api/usage/analytics?keyId= -> 200 {"keyId": ..., "tokens_in": 0, ...}
  GET  /api/usage/quota?keyId=    -> 200 {"keyId": ..., ...}
  GET  /v1/models                 -> 200 {"data": [{"id": "auto"}]}

Exige Authorization: Bearer <OMNIROUTE_MANAGE_KEY> nas rotas /api/* (a
chave esperada vem da env FAKE_OR_MANAGE_KEY, padrão "demo-manage-key").
Em /v1/models aceita qualquer Bearer não vazio.

Toda requisição é registrada (uma linha JSON por chamada) no arquivo
apontado por FAKE_OR_LOG (padrão /tmp/fake-omniroute.log), para o teste
conferir que a sub-key foi criada na criação da instância e revogada na
remoção. NÃO é o OmniRoute de verdade.

Uso: python3 fake-omniroute.py <porta>
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(sys.argv[1])
MANAGE_KEY = os.environ.get("FAKE_OR_MANAGE_KEY", "demo-manage-key")
LOG = os.environ.get("FAKE_OR_LOG", "/tmp/fake-omniroute.log")

counter = {"n": 0}
keys = {}  # id -> {"id","name","body"}


def log_call(method, path, body, auth_ok):
    try:
        with open(LOG, "a") as f:
            f.write(json.dumps({
                "method": method, "path": path, "body": body,
                "auth_ok": auth_ok,
            }) + "\n")
    except OSError:
        pass


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _auth_ok(self):
        return self.headers.get("Authorization") == "Bearer " + MANAGE_KEY

    def _read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw) if raw else {}
        except ValueError:
            return {"_raw": raw.decode("utf-8", "replace")}

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/keys":
            ok = self._auth_ok()
            log_call("GET", u.path, {}, ok)
            if not ok:
                return self._send(401, {"error": "unauthorized"})
            return self._send(200, {"keys": [
                {"id": k, "name": v["name"]} for k, v in keys.items()
            ]})
        if u.path == "/api/usage/analytics":
            ok = self._auth_ok()
            q = parse_qs(u.query)
            log_call("GET", u.path, {"keyId": q.get("keyId", [""])[0]}, ok)
            if not ok:
                return self._send(401, {"error": "unauthorized"})
            return self._send(200, {
                "keyId": q.get("keyId", [""])[0],
                "tokens_in": 0, "tokens_out": 0, "cost_usd": 0,
            })
        if u.path == "/api/usage/quota":
            ok = self._auth_ok()
            q = parse_qs(u.query)
            log_call("GET", u.path, {"keyId": q.get("keyId", [""])[0]}, ok)
            if not ok:
                return self._send(401, {"error": "unauthorized"})
            return self._send(200, {
                "keyId": q.get("keyId", [""])[0], "quotaLimit": 15,
                "used_usd": 0,
            })
        if u.path == "/v1/models":
            auth = self.headers.get("Authorization") or ""
            ok = auth.startswith("Bearer ") and len(auth) > 7
            log_call("GET", u.path, {}, ok)
            if not ok:
                return self._send(401, {"error": "unauthorized"})
            return self._send(200, {"data": [{"id": "auto"}]})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/api/keys":
            body = self._read_body()
            ok = self._auth_ok()
            log_call("POST", u.path, body, ok)
            if not ok:
                return self._send(401, {"error": "unauthorized"})
            counter["n"] += 1
            kid = "or-key-%d" % counter["n"]
            keys[kid] = {"id": kid, "name": body.get("name", ""), "body": body}
            return self._send(201, {
                "id": kid, "name": body.get("name", ""),
                "key": "sk-or-fake-%s" % body.get("name", "tenant"),
            })
        self._send(404, {"error": "not found"})

    def do_DELETE(self):
        u = urlparse(self.path)
        if u.path.startswith("/api/keys/"):
            kid = u.path.rsplit("/", 1)[-1]
            ok = self._auth_ok()
            log_call("DELETE", u.path, {}, ok)
            if not ok:
                return self._send(401, {"error": "unauthorized"})
            keys.pop(kid, None)
            return self._send(200, {})
        self._send(404, {"error": "not found"})

    def log_message(self, *args):
        pass


HTTPServer(("127.0.0.1", PORT), H).serve_forever()
