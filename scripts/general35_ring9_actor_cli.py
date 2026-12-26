"""Operator-owned LAB endpoint, launched directly as an existing non-root WSL user.

Uses the previously reviewed actor's own signing interface in that actor process.
Only public inventory and signed broker frames cross its private pipes. No key
creation/export, filesystem permission change, root launch or network access.
"""
import grp, hashlib, json, os, pwd, re, signal, stat, sys, types
from pathlib import Path
from uuid import UUID

ACCOUNTS=dict(zip(('general','micelio','forrageiras','engenharia','ciencias','operacoes','governanca','vigia','conselho'),
                  ('general35g','general35m','general35f','general35e','general35c','general35o','general35v','general35n','general35k'),strict=True))
PAIR=Path('/var/lib/general35-pair'); EXPANSION=Path('/var/lib/general35-expansion')
PAIR_BUNDLE='346746b1216e63ba629cc68dba0e987bf4bcea961587aa678ca33d579a28c637'
EXPANSION_PIN='fdf1a5c53c59e1d430bb14f9fbf24f9390708e3f6d85697e167f173de3f85c53'
LIMIT=16384

def require(ok):
    if not ok:raise PermissionError('GEN2_ACTOR_STOP')

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode('ascii')

def digest(value):return hashlib.sha256(canonical(value)).hexdigest()

def home(role):return (PAIR if role in ('general','micelio') else EXPANSION)/role

def validate_user(role):
    require(role in ACCOUNTS and sys.platform=='linux' and 'microsoft' in os.uname().release.lower() and os.geteuid()==os.getuid()>0 and os.getegid()==os.getgid()>0)
    account=ACCOUNTS[role]; uid,gid=os.getuid(),os.getgid(); p=pwd.getpwuid(uid); g=grp.getgrgid(gid)
    require(p.pw_name==account==g.gr_name and p.pw_gid==gid and p.pw_shell=='/usr/sbin/nologin' and p.pw_dir==str(home(role)) and
            set(os.getgroups())<= {gid} and set(os.getgrouplist(account,gid))=={gid} and not (set(g.gr_mem)-{account}))
    for fixed in (Path("/"),Path("/var"),Path("/var/lib"),PAIR,PAIR/"source",EXPANSION,EXPANSION/"source"):
        m=fixed.lstat();require(stat.S_ISDIR(m.st_mode) and m.st_uid==m.st_gid==0 and not m.st_mode&0o022)
    require(Path.cwd()==home(role))
    s=home(role).lstat();require(stat.S_ISDIR(s.st_mode) and (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(uid,gid,0o700))
    require(all(not os.access(home(peer),os.X_OK) for peer in ACCOUNTS if peer!=role))
    return uid,gid

def public_file(path,pin=None):
    s=path.lstat();require(stat.S_ISREG(s.st_mode) and s.st_uid==s.st_gid==0 and stat.S_IMODE(s.st_mode)==0o444 and s.st_nlink==1 and 0<s.st_size<65536)
    raw=path.read_bytes()
    if pin is not None:require(hashlib.sha256(raw).hexdigest()==pin)
    return raw

def fixed_pair_source():
    app=PAIR/'source';s=app.lstat();require(stat.S_ISDIR(s.st_mode) and (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(0,0,0o755))
    files={}
    for p in app.rglob('*'):
        s=p.lstat()
        if stat.S_ISDIR(s.st_mode):require((s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))==(0,0,0o755))
        else:files[p.relative_to(app).as_posix()]=public_file(p).decode('utf-8')
    require(len(files)==26 and digest(files)==PAIR_BUNDLE)
    # The actor imports only modules from the existing verified root-owned public bundle.
    for name in ('core','general_executor'):
        pkg=types.ModuleType(name);pkg.__path__=[str(app/name)];sys.modules[name]=pkg
    return app

def approved_module(app,name,path,pin):
    # Public code only. Bind exact bytes before execution; no key data in this loader.
    require(re.fullmatch('[a-f0-9]{64}',pin) is not None)
    target=app/path;require(target.resolve()==target and target.is_file())
    raw=target.read_bytes();require(0<len(raw)<131072 and hashlib.sha256(raw).hexdigest()==pin)
    mod=types.ModuleType(name);mod.__file__=str(target);sys.modules[name]=mod
    exec(compile(raw,str(target),'exec'),mod.__dict__)
    return mod

def local_signer(role):
    # Use the existing actor's own protected signer interface. Never serialize it.
    app=fixed_pair_source()
    if role in ('general','micelio'):
        from general_executor.worker35 import _directory,_key
        fd=_directory('.');key_function=_key
    else:
        src=EXPANSION/'source'/'expansion_worker35.py';raw=public_file(src,EXPANSION_PIN)
        mod=types.ModuleType('general35_expansion_signer');mod.__file__=str(src)
        exec(compile(raw,str(src),'exec'),mod.__dict__)
        fd=os.open('.',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW);key_function=mod.key
    try:return key_function(fd,role,create=False)
    finally:os.close(fd)

def read_frame():
    raw=sys.stdin.buffer.readline(LIMIT+1);require(0<len(raw)<=LIMIT and raw.endswith(b'\n'))
    def unique(pairs):
        result=dict(pairs);require(len(result)==len(pairs));return result
    value=json.loads(raw,object_pairs_hook=unique);require(canonical(value)+b'\n'==raw);return value

def emit(value):
    raw=canonical(value)+b'\n';require(len(raw)<=LIMIT);sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()

def main(mode,role,app=None,runtime_pin=None,actor_pin=None,phase=None,sid=None,config_pin=None):
    require(sys.flags.isolated and sys.flags.dont_write_bytecode and mode in ('inventory','session'))
    signal.alarm(110)
    uid,gid=validate_user(role);actor,signer=local_signer(role)
    public=signer.public_key().public_bytes_raw().hex()
    identity={'role':role,'actor':actor,'public':public,'uid':uid,'gid':gid,'pid':os.getpid()}
    if mode=='inventory':
        require(app is None);emit(identity);return
    require(type(phase) is str and phase in ('1','2','3') and str(UUID(sid))==sid and re.fullmatch('[a-f0-9]{64}',config_pin))
    root=Path(app).resolve(strict=True)
    runtime=approved_module(root,'core.ring9_runtime','core/ring9_runtime.py',runtime_pin)
    endpoint=approved_module(root,'core.ring9_actor_session','core/ring9_actor_session.py',actor_pin)
    config=read_frame();require(type(config) is dict and config.keys()=={'seal','actors'} and digest(config)==config_pin)
    ring=runtime.Ring(config['seal'],config['actors']);require(ring.member(role)==actor)
    emit(identity)
    endpoint.serve(ring,role,int(phase),sid,signer,sys.stdin.buffer.readline,lambda raw:(sys.stdout.buffer.write(raw),sys.stdout.buffer.flush()))

if __name__=='__main__':
    try: main(*sys.argv[1:])
    except BaseException:sys.exit('GEN2_ACTOR_STOP')
