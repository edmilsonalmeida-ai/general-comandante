"""Inactive reviewer-only actor candidate. Trusted GEN2 launcher required."""
import hashlib,pathlib,re,signal,sys,types,os
ROLES=('vigia','conselho')
ACTOR_PIN='b3ec6c29f2f48ff58a024ebb9e3dda84afd489c0d97ef7ebbc381f22e88767c8'
MODULES=(('core.micelio_ledger', 'core/micelio_ledger.py', '38055f9b11a51877d671263a34fec5c8712d087433cb26602d773af5b3e52554'), ('core.learning_journal35', 'core/learning_journal35.py', '76d44eb2cd05c5bb5ce04324e3956c56dc6acebd49ca192636858e79f3f98af1'), ('core.learning_authority35', 'core/learning_authority35.py', '52c987569cc2b00ace7dbfe2c297ec778c196c0571bc6f15f121073013d92a0f'), ('core.colony_registry', 'core/colony_registry.py', 'be4c54a9fdc9709985d8f2b7a5b846034cd48e866997d3ee0aca9f02c2f5a8a7'), ('core.colony_postgres_broker', 'core/colony_postgres_broker.py', 'fe0c0606b2c21707079825684c7c58557ddd8005392ced4fdcc0ab44dc5e5234'), ('core.ring9_runtime', 'core/ring9_runtime.py', '76f13c90fb45bb450ed0aa48365d8506024c867dfd74ca18a618297d88867c35'), ('general_executor.public_get44', 'general_executor/public_get44.py', 'c08da90c39af0642770c900e88c605f17ff7375ae514a2858580ec22d5a37eec'), ('general_executor.connectors_ibge44', 'general_executor/connectors_ibge44.py', '26fe5c852a14561850cf031599c7106c97571a655b4c81e8a55d6aeb013155f6'), ('core.d3_public_scope35', 'core/d3_public_scope35.py', '3b542240fdbc8c499730fa0270d636e6c62f9498c2e79475180b42d2720c8842'), ('core.d3_public_actor35', 'core/d3_public_actor35.py', 'efb72ba194cfb684dbec8027af006c6e00e6df0f8023066d5df3206fe60868b2'), ('core.p3_public_review35','core/p3_public_review35.py','eab5fe621f163ad260b20f230dc7944dadc88994109fa3154da71dce501943ed'), ('core.p3_receipt_review35','core/p3_receipt_review35.py','ebeb5a6107dd85b330d6646ea839db05fbee411658ee57c275484f51d1e1eb26'), ('core.p3_review_actor35','core/p3_review_actor35.py','836a512a1ece844e229420de65be2376d73abba3fa0443cc450a6e8d0a166dbb'))
def need(ok):
    if not ok:raise PermissionError('P3_REVIEW_ACTOR_STOP')
def load(root,name,rel,pin):
    p=root/rel;need(p.resolve(strict=True)==p and p.is_file())
    b=p.read_bytes();need(0<len(b)<131072 and hashlib.sha256(b).hexdigest()==pin)
    m=types.ModuleType(name);m.__file__=str(p);m.__package__=name.rpartition('.')[0]
    sys.modules[name]=m;exec(compile(b,str(p),'exec'),m.__dict__)
    if m.__package__:setattr(sys.modules[m.__package__],name.rpartition('.')[2],m)
    return m
def main():
    need(sys.platform=='linux' and sys.flags.isolated and sys.flags.dont_write_bytecode and len(sys.argv)==4 and len(MODULES)==13)
    root=pathlib.Path(sys.argv[1]);binding_pin=sys.argv[2];role=sys.argv[3];need(role in ROLES)
    need(root.is_absolute() and root.resolve(strict=True)==root and re.fullmatch('[a-f0-9]{64}',binding_pin))
    need(pathlib.Path(__file__).resolve(strict=True)==root/'scripts/general35_p3_review_actor_cli.py');signal.alarm(1300)
    cli=load(root,'general35_fixed_actor_cli','scripts/general35_ring9_actor_cli.py',ACTOR_PIN)
    uid,gid=cli.validate_user(role);aid,signer=cli.local_signer(role)
    for name,rel,pin in MODULES:load(root,name,rel,pin)
    from core import p3_review_actor35 as actor,p3_public_review35 as review
    packet=cli.read_frame();need(type(packet) is dict and set(packet)=={'plan','bundle','plan_id','code_pin'} and cli.digest(packet)==binding_pin)
    plan=packet['plan'];public=signer.public_key().public_bytes_raw().hex()
    need(actor.validate(plan)==packet['plan_id'] and plan['code']==packet['code_pin']
        and plan['role']==role and plan['actor']==aid and plan['public']==public
        and review.digest(packet['bundle'])==plan['evidence'])
    cli.emit({'role':role,'actor':aid,'public':public,'uid':uid,'gid':gid,'pid':os.getpid()})
    b=actor.Binding(role,aid,public,packet['plan_id'],packet['code_pin'])
    actor.serve(plan,packet['bundle'],b,signer,sys.stdin.buffer.readline,lambda raw:(sys.stdout.buffer.write(raw),sys.stdout.buffer.flush()))
if __name__=='__main__':
    try:main()
    except BaseException:sys.exit('P3_REVIEW_ACTOR_STOP')
