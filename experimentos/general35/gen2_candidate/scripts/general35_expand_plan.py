"""Inactive GENERAl LAB proposal for seven additional real executors.

No CLI, installer, DB action, grant, key creation or generation rotation.
Trusted owner must independently approve pins, protected state and transition.
"""
import copy
import re
import secrets
from time import monotonic
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from core.colony_registry import ColonyRegistry
from core.colony_postgres_broker import Authenticator, Binding, Broker
from scripts import general35_pair_review as rev

ROLES = ('forrageiras', 'engenharia', 'ciencias', 'operacoes', 'governanca', 'vigia', 'conselho')
ACCOUNTS = dict(zip(ROLES, ('general35f','general35e','general35c','general35o','general35v','general35n','general35k'), strict=True))
ALL = tuple(rev.ACCOUNTS) + ROLES
DOMAIN = 'general35-expand-v1'

def next_plan(old_pins, old_users, new_pins, new_users, *, old_pin, new_bundle, epoch, prior_epochs, inventory):
    old = rev.plan(old_pins, old_users)
    rev.require(rev.digest([rev.DOMAIN, old]) == old_pin)
    rev.require(type(prior_epochs) is frozenset and rev.EPOCH in prior_epochs and all(type(x) is str and re.fullmatch('[a-f0-9]{64}',x) for x in prior_epochs))
    rev.require(type(new_bundle) is str and re.fullmatch('[a-f0-9]{64}',new_bundle) and new_bundle != rev.BUNDLE)
    rev.require(type(epoch) is str and re.fullmatch('[a-f0-9]{64}',epoch) and epoch not in prior_epochs)
    rev.require(set(new_pins) == set(new_users) == set(ROLES))
    users = {**old_users, **new_users}
    rev.require(all(len(a)==2 and all(type(i) is int and i>0 for i in a) for a in users.values()))
    rev.require(len({a[0] for a in users.values()}) == len({a[1] for a in users.values()}) == 9)
    agents = copy.deepcopy(old['manifest']['agents']); principals = copy.deepcopy(old['principals'])
    for role in ROLES:
        item = new_pins[role]; rev.require(set(item)=={'actor','public'})
        actor,pub=item['actor'],item['public']; uid,gid=new_users[role]
        rev.require(type(actor) is str and re.fullmatch('new35-[0-9a-f]{32}',actor) and UUID(hex=actor[6:]).version==4 and type(pub) is str and re.fullmatch('[0-9a-f]{64}',pub) and pub!='0'*64 and actor not in principals)
        principals[actor]=['general35_'+role,pub]
        agents.append(dict(agent_id=actor,role=role,status='BOUND',runtime_binding=rev.digest([rev.AUDIENCE,new_bundle,ACCOUNTS[role],uid,gid,role,actor,pub]),memory_ref=rev.digest(['new-space',rev.AUDIENCE,epoch,role,actor]),capabilities=['broker35']))
    rev.require(len(principals)==len({p[1] for p in principals.values()})==9)
    manifest={'version':'wsl-lab-nine-v2','agents':sorted(agents,key=lambda a:a['agent_id'])}
    reg=ColonyRegistry(manifest,inventory_path=inventory)
    auth=Authenticator({a:bytes.fromhex(p[1]) for a,p in principals.items()},audience=rev.AUDIENCE,epoch=epoch,generation=2,manifest_digest=reg.digest)
    broker=Broker(None,auth,reg,{e.agent_id:Binding(e.agent_id,'general35_'+e.role,e.runtime_binding) for e in reg.list_agents()})
    return dict(manifest=manifest,principals=principals,seal=broker.seal,generation=2,epoch=epoch,audience=rev.AUDIENCE,old_seal=old['seal'],new_bundle=new_bundle)

def verify_possession(old_pins,old_users,new_pins,new_users,proposal,expected,invoke,read_again,**approved):
    """Nine possession proofs, not DB admission. Require pin/plan/readback consistency."""
    original=next_plan(old_pins,old_users,new_pins,new_users,**approved)
    rev.require(original==proposal and rev.digest([DOMAIN,proposal])==expected)
    pins={**old_pins,**new_pins}; users={**old_users,**new_users}
    deadline=monotonic()+90; proofs=[]; nonces=set()
    keys={r:Ed25519PublicKey.from_public_bytes(bytes.fromhex(pins[r]['public'])) for r in ALL}
    for role in ALL:
        nonce=secrets.token_hex(32); rev.require(nonce not in nonces); nonces.add(nonce)
        frame=rev.canonical(dict(domain=DOMAIN,audience=rev.AUDIENCE,epoch=proposal['epoch'],generation=2,role=role,actor=pins[role]['actor'],public=pins[role]['public'],uid=users[role][0],gid=users[role][1],commitment=expected,nonce=nonce))
        sig=invoke(role,users[role],frame)
        rev.require(type(sig) is bytes and len(sig)==64 and monotonic()<deadline)
        keys[role].verify(sig,frame)
        for peer in ALL:
            if peer==role: continue
            try: keys[peer].verify(sig,frame)
            except InvalidSignature: continue
            raise PermissionError('cross_signature')
        proofs.append(rev.digest([frame.decode('ascii'),sig.hex()]))
    fresh=read_again()
    rev.require(fresh==(pins,users) and len(set(proofs))==9 and monotonic()<deadline)
    rerender=next_plan({k:fresh[0][k] for k in rev.ACCOUNTS},{k:fresh[1][k] for k in rev.ACCOUNTS},{k:fresh[0][k] for k in ROLES},{k:fresh[1][k] for k in ROLES},**approved)
    rev.require(rerender==proposal)
    return rev.digest(proofs)
