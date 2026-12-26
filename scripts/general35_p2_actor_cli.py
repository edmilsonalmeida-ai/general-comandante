"""Inactive private-pipe P2 actor CLI, directly invoked as existing WSL account.
No installation/provisioning/dispatch. Protected host owns cycle admission.
"""
import hashlib, re, signal, sys, types
from pathlib import Path
from uuid import UUID

PIN='b3ec6c29f2f48ff58a024ebb9e3dda84afd489c0d97ef7ebbc381f22e88767c8'
MODULES=(
 ('core.ring9_runtime','core/ring9_runtime.py','76f13c90fb45bb450ed0aa48365d8506024c867dfd74ca18a618297d88867c35'),
 ('core.p2_solver35','core/p2_solver35.py','a22da9ecce8eae9769d06244b3016c7cfc59b7f0900334c1e8862df601c91c70'),
 ('core.p2_delivery_actor35','core/p2_delivery_actor35.py','3a19acc48b7ebea6c75c031fed35e00948bc350e4cc2ae91b1cdc2e63a015a83'),
 ('core.p2_channel_actor35','core/p2_channel_actor35.py','758e979d1a7d0e2fd2d5a691523ac5cdbff383adfd8af50fc87f39d55ca43f5a'),
)

def require(ok):
    if not ok:raise PermissionError('P2_ACTOR_STOP')

def main(mode,role,app,sid=None,config_pin=None):
    require(sys.flags.isolated and sys.flags.dont_write_bytecode and mode in ('p2-inventory','p2-cycle1'))
    if mode=='p2-inventory':require(sid is None and config_pin is None)
    else:require(str(UUID(sid))==sid and re.fullmatch('[a-f0-9]{64}',config_pin))
    signal.alarm(110)
    root=Path(app);require(root.is_absolute() and root.resolve(strict=True)==root)
    path=root/'scripts/general35_ring9_actor_cli.py'
    require(path.resolve()==path and path.is_file())
    raw=path.read_bytes();require(hashlib.sha256(raw).hexdigest()==PIN)
    old=types.ModuleType('p2_existing_actor_cli');old.__file__=str(path)
    exec(compile(raw,str(path),'exec'),old.__dict__)
    uid,gid=old.validate_user(role)
    # Existing protected operator-approved signer, only in owning process.
    actor,signer=old.local_signer(role)
    for name,relative,pin in MODULES:
        module=old.approved_module(root,name,relative,pin)
    ident={'role':role,'actor':actor,'public':signer.public_key().public_bytes_raw().hex(),
           'uid':uid,'gid':gid,'pid':old.os.getpid()}
    # Read-only exact P2 source visibility and local signer possession.
    # Never enter the protocol or sign a broker operation in this mode.
    if mode=='p2-inventory':old.emit(ident);return
    config=old.read_frame();require(old.digest(config)==config_pin)
    module.scope(config,role,actor,sid)
    old.emit(ident)
    module.serve(config,role,actor,sid,signer,sys.stdin.buffer.readline,
                 lambda raw:(sys.stdout.buffer.write(raw),sys.stdout.buffer.flush()))

if __name__=='__main__':
    try:main(*sys.argv[1:])
    except BaseException:sys.exit('P2_ACTOR_STOP')
