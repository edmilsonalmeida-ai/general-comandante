"""Native new protected sibling store only. Never touch GEN2 or its data."""
from contextlib import ExitStack,contextmanager
from pathlib import Path
import os,sqlite3,sys
from core import p2_windows_store35 as old
from core import p2_windows_acl35 as acl
NAME='pilot8.sqlite3'
AREA='GENERAL-L4-PILOT8'
RUNTIME=("3.45.1","5ec1620c08962aa105a2b63ebde608c1b2c6cae09f43ef6efa795355916ea9f8",
         "d3e9fe67e399e64cea48a19c34a74d698f046e31ef2cafeaee5427e293bd9ec1")
need=old.need
class PilotStore(old.Store):
    def inventory(self,name,rollback):
        need(name==NAME,'PATH')
        expected={NAME}
        if rollback:expected.add(NAME+'-journal')
        need(set(os.listdir(self.directory))==expected,'DIRECTORY_CONTENTS')
    def allocate_once(self):
        self.check();need(not os.listdir(self.directory),'DIRECTORY_CONTENTS')
        for suffix in ('','-journal','-wal','-shm'):
            self.api.absent(self.directory/(NAME+suffix),'TARGET_PRESENT')
        path=self.directory/NAME
        fid=self.api.create_database(path,self.sid,self.volume)
        need(self.file(path,'database')==fid,'FILE_CHANGE')
        self.check();return self.verify(NAME)
class ParentScope:
    def __init__(self,api,sid,local,refs,volume,token,integrity):
        self.api,self.sid,self.local,self.refs,self.volume,self.token,self.integrity=api,sid,local,refs,volume,token,integrity
        self.active=True
    def check(self):
        need(self.active and self.api.token()==self.token and self.api.process_integrity()==self.integrity,'TOKEN_CHANGED')
        need(self.api.local()==self.local,'PROFILE')
        for path,expected,options in self.refs:
            with self.api.hold(path,'PATH') as h:
                need(old._directory(self.api,h,self.sid,self.volume,**options)==expected,'DIRECTORY_CHANGE')
@contextmanager
def parent_scope():
    need(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site,'PLATFORM')
    need(old._BOUND.get() is None,'PATH')
    api=old.Native();token=api.token();sid=old.owner(token);integrity=api.process_integrity();local=api.local()
    refs=[];volume=None
    with ExitStack() as stack:
        for path in list(reversed(local.parents))+[local]:
            opts={'root':path==Path(local.anchor),'local':path==local}
            h=stack.enter_context(api.hold(path,'PATH'))
            entry=old._directory(api,h,sid,volume,**opts);volume=entry[0][0];refs.append((path,entry,opts))
        need(len(set(r[1][0] for r in refs))==len(refs),'DIRECTORY_CHANGE')
        scope=ParentScope(api,sid,local,refs,volume,token,integrity)
        try:
            scope.check();yield scope;scope.check()
        finally:scope.active=False

@contextmanager
def pilot_storage(*,create):
    need(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site and type(create) is bool,'PLATFORM')
    need(old._BOUND.get() is None,'PATH')
    api=old.Native();token=api.token();sid=old.owner(token);integrity=api.process_integrity()
    local=api.local();leaf=local/AREA
    need(len(str(leaf/(NAME+'-journal')))<248,'PATH')
    refs=[];volume=None
    with ExitStack() as stack:
        for path in list(reversed(local.parents))+[local]:
            options={'root':path==Path(local.anchor),'local':path==local}
            h=stack.enter_context(api.hold(path,'PATH'))
            entry=old._directory(api,h,sid,volume,**options)
            volume=entry[0][0];refs.append((path,entry,options))
        if create:api.create_directory(leaf,sid)
        h=stack.enter_context(api.hold(leaf,'DIRECTORY_ACL'))
        entry=old._directory(api,h,sid,volume,private=True)
        refs.append((leaf,entry,{'private':True}))
        need(len(set(r[1][0] for r in refs))==len(refs),'DIRECTORY_CHANGE')
        need(acl._effective_directory_access(leaf,sid) is True,'DIRECTORY_ACL')
        store=PilotStore(api,sid,leaf,refs,token,integrity)
        try:
            store.check();yield store;store.check()
        finally:store.active=False
@contextmanager
def pilot_connection(store,ident,*,readonly):
    store.verify(NAME,ident)
    uri=(store.directory/NAME).as_uri()+('?mode=ro' if readonly else '?mode=rw')
    db=sqlite3.connect(uri,uri=True,isolation_level=None,timeout=2)
    try:
        old.settings(db,readonly=readonly)
        if readonly:db.execute('PRAGMA query_only=ON')
        runtime=old._runtime(db)
        need(runtime[:3]==RUNTIME,'SQLITE_SETTINGS')
        store.runtime=runtime
        store.verify(NAME,ident)
        yield db
    finally:db.close();store.verify(NAME,ident)
@contextmanager
def pilot_tx(store,db,ident):
    store.verify(NAME,ident)
    need(old._runtime(db)==store.runtime,'SQLITE_SETTINGS')
    db.execute('BEGIN IMMEDIATE')
    try:
        db.execute('PRAGMA user_version=26')
        store.verify(NAME,ident,rollback=True)
        yield
        store.verify(NAME,ident,rollback=True)
        db.commit()
        store.verify(NAME,ident)
    except BaseException:
        if db.in_transaction:db.rollback()
        raise
