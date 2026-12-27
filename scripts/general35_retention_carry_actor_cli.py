"""D2 carry private WSL actor CLI. Existing non-root identities; no new grants.
Only pinned public modules and own installed signer. No network or key export.
"""
import hashlib,re,signal,sys,types
from pathlib import Path
from uuid import UUID

PIN='b3ec6c29f2f48ff58a024ebb9e3dda84afd489c0d97ef7ebbc381f22e88767c8'
MODULES=(
 ('core.ring9_runtime','core/ring9_runtime.py','76f13c90fb45bb450ed0aa48365d8506024c867dfd74ca18a618297d88867c35'),
 ('core.p2_solver35','core/p2_solver35.py','a22da9ecce8eae9769d06244b3016c7cfc59b7f0900334c1e8862df601c91c70'),
 ('core.p2_retention_actor35','core/p2_retention_actor35.py','c5f53417bf4e374e6d2cf5e27d9839da1833a94082281008c13fc529af0a699d'),
 ('core.p2_retention_rows35','core/p2_retention_rows35.py','bdb7767c0f3841da55e78ee494f5fc81e26fd99d1e51a94f7488b70ddcd9557c'),
 ('core.p2_retention_carry_actor35','core/p2_retention_carry_actor35.py','298cb67c295f878f56b8424a4e01559a18d1efc9213eb1cc3a68a319b66e3275'),
)
def require(ok):
    if not ok:raise PermissionError('D2_ACTOR_STOP')
def main(mode,role,app,sid=None,config_pin=None):
    require(sys.flags.isolated and sys.flags.dont_write_bytecode and mode in ('d2-inventory','d2-carry-retention'))
    if mode=='d2-inventory':require(sid is None and config_pin is None)
    else:require(str(UUID(sid))==sid and re.fullmatch('[a-f0-9]{64}',config_pin))
    signal.alarm(175)
    root=Path(app);require(root.is_absolute() and root.resolve(strict=True)==root)
    path=root/'scripts/general35_ring9_actor_cli.py'
    require(path.resolve()==path and path.is_file())
    raw=path.read_bytes();require(hashlib.sha256(raw).hexdigest()==PIN)
    old=types.ModuleType('d2_existing_actor_cli');old.__file__=str(path)
    exec(compile(raw,str(path),'exec'),old.__dict__)
    uid,gid=old.validate_user(role);actor,signer=old.local_signer(role)
    for name,relative,pin in MODULES:
        module=old.approved_module(root,name,relative,pin)
    ident={'role':role,'actor':actor,'public':signer.public_key().public_bytes_raw().hex(),
           'uid':uid,'gid':gid,'pid':old.os.getpid()}
    if mode=='d2-inventory':old.emit(ident);return
    config=old.read_frame();require(old.digest(config)==config_pin)
    module.scope(config,role,actor,sid)
    old.emit(ident)
    module.serve(config,role,actor,sid,signer,sys.stdin.buffer.readline,
                 lambda raw:(sys.stdout.buffer.write(raw),sys.stdout.buffer.flush()))
if __name__=='__main__':
    try:main(*sys.argv[1:])
    except BaseException:sys.exit('D2_ACTOR_STOP')
