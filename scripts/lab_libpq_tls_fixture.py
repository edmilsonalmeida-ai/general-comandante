"""Loopback-only synthetic PostgreSQL startup fixture, no real DB or credentials.
Run explicitly: python scripts/lab_libpq_tls_fixture.py
This demonstrates native libpq TLS evidence; not host or agent authentication.
"""
import ctypes as C, ctypes.util, socket, ssl, struct, subprocess, tempfile, threading
from pathlib import Path
pq=C.CDLL(ctypes.util.find_library('pq'))
def fn(n,args,ret):
 f=getattr(pq,n); f.argtypes=args; f.restype=ret; return f
connect=fn('PQconnectdb',[C.c_char_p],C.c_void_p)
status=fn('PQstatus',[C.c_void_p],C.c_int)
ssl_in_use=fn('PQsslInUse',[C.c_void_p],C.c_int)
ssl_attr=fn('PQsslAttribute',[C.c_void_p,C.c_char_p],C.c_char_p)
finish=fn('PQfinish',[C.c_void_p],None)
def readn(s,n):
 data=b''
 while len(data)<n:
  part=s.recv(n-len(data))
  if not part: raise EOFError()
  data+=part
 return data
def pkt(kind,data): return kind+struct.pack('!I',len(data)+4)+data
def attempt(cert,key,hostname,mode,tls):
 listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(5)
 port=listener.getsockname()[1]
 def server():
  try:
   with listener:
    s,_=listener.accept()
    with s:
     s.settimeout(5)
     n=struct.unpack('!I',readn(s,4))[0];msg=readn(s,n-4)
     if n==8 and msg==struct.pack('!I',80877103):
      s.sendall(b'S' if tls else b'N')
      if tls:
       context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.minimum_version=ssl.TLSVersion.TLSv1_2;context.load_cert_chain(cert,key)
       s=context.wrap_socket(s,server_side=True)
      n=struct.unpack('!I',readn(s,4))[0];readn(s,n-4)
     s.sendall(pkt(b'R',struct.pack('!I',0))+pkt(b'S',b'server_version\x0016.0\x00')+pkt(b'S',b'client_encoding\x00UTF8\x00')+pkt(b'K',struct.pack('!II',1,2))+pkt(b'Z',b'I'))
     try:s.recv(64)
     except OSError:pass
     s.close()
  except (OSError,EOFError):pass
 t=threading.Thread(target=server,daemon=True);t.start()
 c=connect(f'host={hostname} hostaddr=127.0.0.1 port={port} user=synthetic dbname=synthetic sslmode={mode} sslrootcert={cert} gssencmode=disable connect_timeout=3'.encode())
 try:
  ok=status(c)==0; use=bool(ssl_in_use(c)); proto=ssl_attr(c,b'protocol'); cipher=ssl_attr(c,b'cipher'); return ok,use,proto,cipher
 finally:finish(c);t.join(6)
if __name__=='__main__':
 with tempfile.TemporaryDirectory() as d:
  cert=str(Path(d)/'cert.pem');key=str(Path(d)/'key.pem')
  subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-keyout',key,'-out',cert,'-subj','/CN=lab.local','-addext','subjectAltName=DNS:lab.local'],check=True,capture_output=True)
  valid=attempt(cert,key,'lab.local','verify-full',True)
  wrong=attempt(cert,key,'wrong.local','verify-full',True)
  plain=attempt(cert,key,'lab.local','disable',False)
  print('valid_tls=',bool(valid[0] and valid[1] and valid[2] in (b'TLSv1.2',b'TLSv1.3') and valid[3]))
  print('wrong_hostname_rejected=',not wrong[0])
  print('plaintext_detected=',bool(plain[0] and not plain[1]))
  assert valid[0] and valid[1] and valid[2] in (b'TLSv1.2',b'TLSv1.3') and valid[3]
  assert not wrong[0]
  assert plain[0] and not plain[1]
