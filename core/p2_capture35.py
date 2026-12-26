"""Private, one-shot P2 capture adapter (inactive, never a model tool).

Reuses the unchanged Broker's authenticated prepare, role/SQL setup, validate,
commit/rollback/close. Trusted host must enforce the GEN2 lease and prospectively
admit the exact scoped request; this adapter itself is not an admission ledger.
Never log the parameter, raw result, signatures, or exception internals. Never
retry after any exception: commit could have happened before a close/ACK loss.
"""
import json
from hashlib import sha256
from core.colony_postgres_broker import Broker,SETUP,DISPATCH,canonical

MAX_RAW=1048576
def require(ok):
    if not ok:raise PermissionError('P2_CAPTURE_REFUSED_RECONCILE_ONLY')

class _State:
    def __init__(self, connect, parameter):
        self.connect=connect; self.parameter=canonical(parameter).decode('ascii')
        self.connection=None; self.opened=False; self.cursor_opened=False
        self.entered=False; self.cursor_closed=False; self.started=False
        self.index=0; self.fetched=False; self.raw=None
        self.failed=False; self.committed=False; self.closed=False
    def borrow(self):
        require(not self.opened)
        self.opened=True
        self.connection=self.connect()
        return _Connection(self)

class _Connection:
    def __init__(self,state): self.s=state
    @property
    def autocommit(self):return self.s.connection.autocommit
    @autocommit.setter
    def autocommit(self,value):
        require(value is False and not self.s.started)
        self.s.connection.autocommit=value
        self.s.started=True
    def cursor(self):
        require(self.s.started and not self.s.cursor_opened)
        self.s.cursor_opened=True
        return _Cursor(self.s,self.s.connection.cursor())
    def commit(self):
        s=self.s
        require(s.cursor_closed and s.fetched and not s.failed and not s.committed and s.raw is not None)
        s.connection.commit()
        s.committed=True
    def rollback(self):
        s=self.s
        s.failed=True; s.raw=None
        return s.connection.rollback()
    def close(self):
        s=self.s
        require(not s.closed)
        s.connection.close()
        s.closed=True

class _Cursor:
    def __init__(self,s,manager):
        self.s=s; self.manager=manager; self.inner=None
    def __enter__(self):
        require(not self.s.entered)
        self.s.entered=True; self.inner=self.manager.__enter__()
        return self
    def __exit__(self,typ,val,tb):
        if typ is not None:self.s.failed=True
        try:self.manager.__exit__(typ,val,tb)
        finally:self.s.cursor_closed=True
        # Never suppress an underlying validation/transport exception.
        return False
    def execute(self,sql,params=None):
        s=self.s
        require(s.entered and not s.cursor_closed and s.index<=len(SETUP))
        if s.index<len(SETUP):
            require(sql==SETUP[s.index] and params is None)
            result=self.inner.execute(sql)
        else:
            require(sql==DISPATCH and type(params) is tuple and params==(s.parameter,))
            result=self.inner.execute(sql,params)
        s.index+=1
        return result
    def fetchone(self):
        s=self.s
        require(s.index==len(SETUP)+1 and not s.fetched and not s.cursor_closed)
        s.fetched=True
        row=self.inner.fetchone()
        require(type(row) in (list,tuple) and len(row)==1 and type(row[0]) is dict
                and row[0].keys()=={'result_text','receipt'})
        raw=row[0]['result_text']
        require(type(raw) is str and len(raw)<=MAX_RAW and len(raw.encode('utf-8'))<=MAX_RAW)
        s.raw=raw
        return row  # exact row, no transformations before Broker.validate_result

def capture_once(broker,request,admit):
    """Trusted host-only: verified request, exact prospective admit, normal Broker.
    admit must be operator-controlled/fenced and return literally True. It sees a
    private defensive copy, never the parameter actually dispatched. No callback
    from actor input. A successful return contains private raw bytes in str form.
    Failure never returns partial capture or retries. Reconcile DB read-only.
    """
    state=None
    try:
        require(type(broker) is Broker and callable(admit) and broker.auth.generation==2)
        parameter=broker.prepare(request)
        require(parameter['generation']==2)
        require(admit(json.loads(canonical(parameter))) is True)
        state=_State(broker.connect,parameter)
        wrapped=Broker(state.borrow,broker.auth,broker.registry,broker.bindings)
        require(wrapped.seal==broker.seal==parameter['seal'])
        # The normal Broker transaction only receives the already-authenticated
        # parameter; no custom SQL, validation or DB role logic is substituted.
        result=wrapped._execute(parameter)
        require(state.committed and state.closed and not state.failed and state.raw is not None
                and type(result) is dict and result.keys()=={'receipt','data'})
        raw=state.raw
        require(sha256(raw.encode('utf-8')).hexdigest()==result['receipt']['result_sha256']
                and canonical(json.loads(raw))==canonical(result['data'])
                and result['receipt']['request_sha256']==parameter['request_sha256'])
        return {'parameter':parameter,'result':{**result,'result_text':raw}}
    except Exception:
        # No upstream exception body may escape (could contain private SQL data).
        raise PermissionError('P2_CAPTURE_STOP_RECONCILE_ONLY') from None
    finally:
        if state is not None:state.raw=None
