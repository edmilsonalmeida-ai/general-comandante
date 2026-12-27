"""Fixed private D2 sibling storage; C and D1 stay in original bound area.

One-shot new directory and new file only, existing ACL/token unchanged.
No cleanup/delete/recreate, no alternate path, no network or database calls.
Use existing verified Win32 storage adapter, same NTFS, same runtime.
Requires live protected operator, independent native fixture and approval.
"""
from contextlib import contextmanager,ExitStack
import os,sqlite3,sys
from core import p2_windows_store35 as nt
from core.ring9_runtime import require

AREA='GENERAL-P2-35-RETENTION-D2'
FILENAME='retention-d2.sqlite'
B_ANCHOR='54dc9b81417f7cca65d590f061b3a89878075bd3d8acc956f8d5b6cc231ace4a'
C_ADMISSION='d1758d57f3d681e4ea53064ad35b1945a66c90e25056803dbf4d83614b426e2e'

class Storage:
    def __init__(self,base,lease):
        require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode)
        require(type(base) is nt.Store and callable(lease) and lease() is True
                and base.active and base.directory.name==nt.AREA
                and base.retained is not None and base.retained[1:]==(B_ANCHOR,C_ADMISSION)
                and base.retained_names()=={nt.ADMISSION})
        self.base,self.lease=base,lease
        self.d1=base.verify(nt.JOURNAL)
        self.directory=base.directory.parent/AREA
        require(len(str(self.directory/(FILENAME+'-journal')))<248)
        self.api=base.api;self.stack=ExitStack();self.active=True
        self.created=False;self.sibling=None;self.identity=None
    def close(self):
        self.active=False
        if self.sibling is not None:self.sibling.active=False
        self.stack.close()
    def _base(self):
        require(self.active and self.lease() is True and self.base.active
                and self.base.verify(nt.JOURNAL,self.d1)==self.d1
                and self.base.retained_names()=={nt.ADMISSION})
    def allocate(self):
        """Only after independently verified D1 audit and fresh lease."""
        self._base();require(not self.created and self.sibling is None)
        self.created=True
        # Exact fixed sibling under already pinned immediate NTFS parent.
        # Existing directory => refuse, no cleanup or repeat.
        self.api.create_directory(self.directory,self.base.sid)
        handle=self.stack.enter_context(self.api.hold(self.directory,'DIRECTORY_ACL'))
        entry=nt._directory(self.api,handle,self.base.sid,self.base.volume,private=True)
        refs=self.base.refs[:-1]+[(self.directory,entry,{'private':True})]
        require(len({x[1][0] for x in refs})==len(refs)
                and entry[0]!=self.base.refs[-1][1][0])
        require(nt.acl._effective_directory_access(self.directory,self.base.sid) is True)
        self.sibling=nt.Store(self.api,self.base.sid,self.directory,refs,self.base.token,self.base.integrity)
        self.sibling.runtime=self.base.runtime
        self.sibling.check();self._base()
        require(set(os.listdir(self.directory))==set())
        for suffix in ('','-journal','-wal','-shm'):
            self.api.absent(self.directory/(FILENAME+suffix),'TARGET_PRESENT')
        fid=self.api.create_database(self.directory/FILENAME,self.base.sid,self.base.volume)
        require(self.sibling.file(self.directory/FILENAME,'database')==fid)
        self.identity=(fid,tuple(ref[1][0] for ref in self.sibling.refs))
        self.verify(self.identity)
        return self.identity
    def verify(self,ident,*,rollback=False):
        self._base()
        require(self.created and self.sibling is not None and self.identity==ident
                and type(rollback) is bool)
        self.sibling.check()
        names={FILENAME}
        if rollback:names.add(FILENAME+'-journal')
        require(set(os.listdir(self.directory))==names)
        fid=self.sibling.file(self.directory/FILENAME,'database')
        require(ident==(fid,tuple(ref[1][0] for ref in self.sibling.refs)))
        if rollback:require(self.sibling.file(self.directory/(FILENAME+'-journal'),'rollback')!=fid)
        self._base()
        return ident
    @contextmanager
    def connection(self,ident,*,readonly):
        require(type(readonly) is bool)
        self.verify(ident)
        uri=(self.directory/FILENAME).as_uri()+('?mode=ro' if readonly else '?mode=rw')
        db=sqlite3.connect(uri,uri=True,isolation_level=None,timeout=5)
        try:
            self.verify(ident)
            nt.settings(db,readonly=readonly)
            require(nt._runtime(db)==self.base.runtime)
            if readonly:
                db.execute('PRAGMA query_only=ON')
                require(db.execute('PRAGMA query_only').fetchone()==(1,))
            yield db
        finally:db.close()
    def prepare_write(self,db,ident):
        require(self.lease() is True and db.in_transaction and nt._runtime(db)==self.base.runtime)
        db.execute('PRAGMA user_version=36')
        self.verify(ident,rollback=True)

@contextmanager
def retention_storage(base,lease):
    storage=Storage(base,lease)
    try:yield storage
    finally:storage.close()
