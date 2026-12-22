"""LAB adapter. Trusted host verifier and fresh DB connection required.
No enrollment, credentials, network listener or automatic activation.
DB-API PostgreSQL connection; caller never supplies a SQL role.
"""
from dataclasses import dataclass
from uuid import UUID
import re
import json

@dataclass(frozen=True)
class Binding:
    agent_id: str
    role: str
    runtime_binding: str

class Broker:
    def __init__(self, connect, verify, registry, bindings):
        self.connect, self.verify, self.registry = connect, verify, registry
        self.bindings = dict(bindings)
        roles = [b.role for b in self.bindings.values()]
        if len(set(roles)) != len(roles):
            raise ValueError("Shared database role")
        for key, b in self.bindings.items():
            if key != b.agent_id or not re.fullmatch(r"general35_[a-z0-9_]{1,40}", b.role):
                raise ValueError("Invalid private binding")

    def read_memory(self, credential, agent_id, session_id):
        return self._read(credential, agent_id, session_id, "memory")

    def read_messages(self, credential, agent_id, session_id):
        return self._read(credential, agent_id, session_id, "message")

    def send(self, credential, agent_id, session_id, recipient, message_id, payload, *, reply_to=None):
        if recipient == agent_id or recipient not in self.bindings:
            raise PermissionError('Unknown recipient')
        peer = self.registry.get(recipient)
        if peer.status != 'BOUND' or peer.runtime_binding != self.bindings[recipient].runtime_binding:
            raise PermissionError('Inactive recipient')
        message_id = str(UUID(str(message_id)))
        reply_to = str(UUID(str(reply_to))) if reply_to is not None else None
        body = json.dumps(payload, sort_keys=True, allow_nan=False)
        if len(body.encode()) > 65536:
            raise ValueError('Message too large')
        return self._read(credential, agent_id, session_id, 'send', (recipient, message_id, body, reply_to))

    def acknowledge(self, credential, agent_id, session_id, message_id):
        return self._read(credential, agent_id, session_id, 'ack', (None, str(UUID(str(message_id)))))

    def _read(self, credential, agent_id, session_id, kind, args=None):
        session_id = str(UUID(str(session_id)))
        b = self.bindings.get(agent_id)
        if b is None:
            raise PermissionError("Unbound agent")
        entry = self.registry.get(agent_id)
        if entry.status != "BOUND" or entry.runtime_binding != b.runtime_binding:
            raise PermissionError("Inactive binding")
        if self.verify(credential, agent_id=agent_id, session_id=session_id,
                       runtime_binding=b.runtime_binding,
                       manifest_digest=self.registry.digest, action=kind if kind in ("send","ack") else "read_"+kind, recipient=args[0] if args else None, message_id=args[1] if args else None, reply_to=args[3] if kind == 'send' else None) is not True:
            raise PermissionError("Host verification failed")
        conn = self.connect()
        try:
            conn.autocommit = False
            with conn.cursor() as cur:
                cur.execute('SET LOCAL ROLE "' + b.role + '"')
                cur.execute("SELECT current_user, rolsuper, rolbypassrls FROM pg_roles WHERE rolname=current_user")
                if tuple(cur.fetchone() or ()) != (b.role, False, False):
                    raise PermissionError("Unsafe effective role")
                cur.execute("SELECT 1 FROM general_colony35.identity WHERE agent_id=%s AND authority='postgres-role' AND principal=current_user::text", (agent_id,))
                if cur.fetchone() is None:
                    raise PermissionError("Database binding mismatch")
                cur.execute("SELECT 1 FROM general_colony35.session WHERE agent_id=%s AND session_id=%s AND closed_at IS NULL", (agent_id, session_id))
                if cur.fetchone() is None:
                    raise PermissionError("Inactive session")
                if kind == "send":
                    recipient, message_id, body, reply_to = args
                    cur.execute("SELECT general_colony35.send_message(%s,%s,%s,%s,%s::jsonb,%s)", (agent_id, session_id, recipient, message_id, body, reply_to))
                    receipt = cur.fetchone()
                    if receipt is None or str(receipt[0]) != message_id:
                        raise RuntimeError("Missing message receipt")
                    conn.commit()
                    return message_id
                if kind == "ack":
                    cur.execute("SELECT general_colony35.ack_message(%s,%s,%s)", (agent_id, session_id, args[1]))
                    receipt = cur.fetchone()
                    if receipt is None or str(receipt[0]) != args[1]:
                        raise RuntimeError("Missing acknowledgement")
                    conn.commit()
                    return args[1]
                if kind == "memory":
                    cur.execute("SELECT memory_key,version,payload FROM general_colony35.memory WHERE agent_id=%s ORDER BY memory_key,version", (agent_id,))
                else:
                    cur.execute("SELECT message_id,sender,recipient,payload,reply_to FROM general_colony35.message WHERE sender=%s OR recipient=%s ORDER BY created_at,message_id", (agent_id,agent_id))
                return cur.fetchall()
        finally:
            try:
                conn.rollback()
            finally:
                conn.close()
