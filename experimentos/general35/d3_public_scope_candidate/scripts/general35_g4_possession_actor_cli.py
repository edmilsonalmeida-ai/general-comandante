"""G4 fixed-domain possession challenge, no broker/session/GET access.
Inactive until an exact protected Windows launcher is reviewed and approved.
"""
import hashlib,pathlib,re,signal,sys,types
ACTOR_PIN='b3ec6c29f2f48ff58a024ebb9e3dda84afd489c0d97ef7ebbc381f22e88767c8'
POSSESSION_PIN='902d9f005e211e62876801ffd64e170a92e3f76a738c90917a94c3f3618c608c'
ROLES=('forrageiras','engenharia','ciencias','operacoes','governanca','vigia','conselho')
def need(ok):
    if not ok:raise PermissionError('G4_POSSESSION_ACTOR_STOP')
def load(root,name,relative,pin):
    target=root/relative
    need(target.resolve(strict=True)==target and target.is_file())
    raw=target.read_bytes()
    need(0<len(raw)<131072 and hashlib.sha256(raw).hexdigest()==pin)
    module=types.ModuleType(name);module.__file__=str(target);sys.modules[name]=module
    exec(compile(raw,str(target),'exec'),module.__dict__)
    return module
def main():
    need(sys.platform=='linux' and sys.flags.isolated and sys.flags.dont_write_bytecode and len(sys.argv)==4)
    root=pathlib.Path(sys.argv[1]);role=sys.argv[2];scope_pin=sys.argv[3]
    need(root.is_absolute() and root.resolve(strict=True)==root and role in ROLES and re.fullmatch('[0-9a-f]{64}',scope_pin))
    need(pathlib.Path(__file__).resolve(strict=True)==root/'scripts/general35_g4_possession_actor_cli.py')
    signal.alarm(90)
    cli=load(root,'general35_fixed_actor_cli','scripts/general35_ring9_actor_cli.py',ACTOR_PIN)
    p=load(root,'general35_g4_possession_contract','core/d3_possession_review35.py',POSSESSION_PIN)
    expected=cli.read_frame()
    need(p.sha(expected)==scope_pin and p.check_scope(expected,role)==p.pack(expected))
    p.prove(role,expected,actor_cli=cli)
    # One handshake only, no additional request or command accepted.
if __name__=='__main__':
    try:main()
    except BaseException:sys.exit('G4_POSSESSION_ACTOR_STOP')
