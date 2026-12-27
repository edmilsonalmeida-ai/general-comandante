"""Fixed new recovery area under same verified NTFS parent.
No original store mutation or reopening for effects.
"""
from contextlib import contextmanager,ExitStack
import os,sqlite3,sys
from core import p2_windows_store35 as nt,p2_retention_storage35 as prior
from core.ring9_runtime import require

AREA='GENERAL-P2-35-RETENTION-CARRY'
FILENAME='retention-carry.sqlite'
class Storage:
    def __init__(self,base,lease,original):
        require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
                and type(base) is nt.Store and callable(lease) and callable(original)
                and base.active and base.directory.name==nt.AREA and base.retained is not None
                and base.retained[1:]==(prior.B_ANCHOR,prior.C_ADMISSION)
                and base.retained_names()=={nt.ADMISSION})
        self.base,self.lease,self.original=base,lease,original
        self.d1=base.verify(nt.JOURNAL);self.directory=base.directory.parent/AREA
        require(len(str(self.directory/(FILENAME+'-journal')))<248)
        self.api=base.api;self.stack=ExitStack();self.active=True
        self.created=False;self.sibling=None;self.identity=None;self._base()
    def close(self):
        self.active=False
        if self.sibling is not None:self.sibling.active=False
        self.stack.close()
    def _base(self):
        require(self.active and self.lease() is True and self.original() is True and self.base.active
                and self.base.verify(nt.JOURNAL,self.d1)==self.d1 and self.base.retained_names()=={nt.ADMISSION})
    def allocate(self):
        self._base();require(not self.created and self.sibling is None);self.created=True
        self.api.create_directory(self.directory,self.base.sid)
        handle=self.stack.enter_context(self.api.hold(self.directory,'DIRECTORY_ACL'))
        entry=nt._directory(self.api,handle,self.base.sid,self.base.volume,private=True)
        refs=self.base.refs[:-1]+[(self.directory,entry,{'private':True})]
        require(len({x[1][0] for x in refs})==len(refs) and entry[0]!=self.base.refs[-1][1][0]
                and nt.acl._effective_directory_access(self.directory,self.base.sid) is True)
        self.sibling=nt.Store(self.api,self.base.sid,self.directory,refs,self.base.token,self.base.integrity)
        self.sibling.runtime=self.base.runtime;self.sibling.check();self._base()
        require(not set(os.listdir(self.directory)))
        for suffix in ('','-journal','-wal','-shm'):self.api.absent(self.directory/(FILENAME+suffix),'TARGET_PRESENT')
        fid=self.api.create_database(self.directory/FILENAME,self.base.sid,self.base.volume)
        require(self.sibling.file(self.directory/FILENAME,'database')==fid)
        self.identity=(fid,tuple(ref[1][0] for ref in self.sibling.refs));self.verify(self.identity)
        return self.identity
    def verify(self,ident,*,rollback=False):
        self._base()
        require(self.created and self.sibling is not None and self.identity==ident and type(rollback) is bool)
        self.sibling.check();names={FILENAME}
        if rollback:names.add(FILENAME+'-journal')
        require(set(os.listdir(self.directory))==names)
        fid=self.sibling.file(self.directory/FILENAME,'database')
        require(ident==(fid,tuple(ref[1][0] for ref in self.sibling.refs)))
        if rollback:require(self.sibling.file(self.directory/(FILENAME+'-journal'),'rollback')!=fid)
        self._base();return ident
    @contextmanager
    def connection(self,ident,*,readonly):
        require(type(readonly) is bool);self.verify(ident)
        uri=(self.directory/FILENAME).as_uri()+('?mode=ro' if readonly else '?mode=rw')
        db=sqlite3.connect(uri,uri=True,isolation_level=None,timeout=5)
        try:
            self.verify(ident);nt.settings(db,readonly=readonly);require(nt._runtime(db)==self.base.runtime)
            if readonly:
                db.execute('PRAGMA query_only=ON');require(db.execute('PRAGMA query_only').fetchone()==(1,))
            yield db
        finally:db.close()
    def prepare_write(self,db,ident):
        self._base();require(db.in_transaction and nt._runtime(db)==self.base.runtime)
        db.execute('PRAGMA user_version=37');self.verify(ident,rollback=True)
@contextmanager
def recovery_storage(base,lease,original):
    store=Storage(base,lease,original)
    try:yield store
    finally:store.close()
