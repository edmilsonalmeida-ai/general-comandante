"""LAB loopback HTTP transport. Remote access requires a separately approved
authenticated encrypted tunnel. Never expose this server on a public interface.
The remote caller can submit/status only; local operator approves the digest.
"""
import hashlib
import hmac
import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from general_executor.shared_request import validate

MAX_BODY = 4096
TTL = 60
ID = re.compile(r"GENERAL-LOCAL-L4-[0-9]{3}")

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")

def sign(key, envelope):
    if not isinstance(key, bytes) or len(key) < 32:
        raise ValueError("invalid key")
    return hmac.new(key, b"GENERAL-LAB-TRANSPORT-v1\0" + canonical(envelope), hashlib.sha256).hexdigest()

def dispatch(box, key, envelope, signature, now=None):
    now = int(time.time()) if now is None else now
    if type(envelope) is not dict or set(envelope) != {"version", "action", "expires", "payload"}:
        raise ValueError("invalid envelope")
    if type(signature) is not str or not re.fullmatch(r"[0-9a-f]{64}", signature):
        raise PermissionError("authentication rejected")
    if not hmac.compare_digest(sign(key, envelope), signature):
        raise PermissionError("authentication rejected")
    if type(envelope["version"]) is not int or envelope["version"] != 1:
        raise ValueError("invalid version")
    expires = envelope["expires"]
    if type(expires) is not int or not now <= expires <= now + TTL:
        raise PermissionError("expired or excessive validity")
    action, payload = envelope["action"], envelope["payload"]
    if action == "submit":
        digest = validate(payload)
        return {"state": box.submit(payload), "request_sha256": digest}
    if action == "status":
        if type(payload) is not str or not ID.fullmatch(payload):
            raise ValueError("invalid id")
        return {"status": box.status(payload)}
    raise ValueError("operation not allowed")

def make_server(box, key, port=0):
    sign(key, {})
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)
        def log_message(self, *args):
            pass
        def send_json(self, status, value):
            body = canonical(value)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def do_POST(self):
            if self.path != "/v1/mission":
                self.send_json(404, {"error": "not_found"})
                return
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not lengths[0].isdigit() or self.headers.get("Transfer-Encoding"):
                self.send_json(400, {"error": "invalid_length"})
                return
            length = int(lengths[0])
            if not 0 < length <= MAX_BODY:
                self.send_json(413, {"error": "invalid_size"})
                return
            try:
                raw = self.rfile.read(length)
                if len(raw) != length:
                    raise ValueError("incomplete body")
                envelope = json.loads(raw.decode("utf-8"))
                if raw != canonical(envelope):
                    raise ValueError("noncanonical body")
                signatures = self.headers.get_all("X-General-Signature", [])
                if len(signatures) != 1:
                    raise PermissionError("authentication rejected")
                result = dispatch(box, key, envelope, signatures[0])
            except PermissionError:
                self.send_json(403, {"error": "authentication_rejected"})
                return
            except (ValueError, UnicodeError, RecursionError):
                self.send_json(400, {"error": "invalid_request"})
                return
            except Exception:
                self.send_json(503, {"error": "unavailable"})
                return
            self.send_json(200, result)
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)

def main():
    import argparse
    from general_executor.local_mailbox import Mailbox
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("database")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()
    # Provision separately via the dedicated host account; never put in git or CLI.
    key = bytes.fromhex(os.environ["GENERAL_LAB_TRANSPORT_KEY_HEX"])
    with make_server(Mailbox(args.database), key, args.port) as server:
        server.serve_forever()

if __name__ == "__main__":
    main()
