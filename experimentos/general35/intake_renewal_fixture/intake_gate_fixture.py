"""Inactive metadata gate for a new GENERAL35 operator proof intake.
No live endpoint, DB connection, decryption, approval or enrollment.
Intake serial is distinct from broker generation (first enrollment stays 1).
"""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import re
import sqlite3

TTL=600
def digest(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def check(ok):
    if not ok: raise PermissionError("intake_denied")
def hexn(x,n):
    return type(x) is str and re.fullmatch("[a-f0-9]{"+str(n)+"}",x) is not None
def integer(x):
    return type(x) is int and x>0

@dataclass(frozen=True)
class Prior:
    intake_serial:int
    destination:str
    challenge:str
    recipient_sha:str
    run:int
    commit:str
    evidence_sha:str
    expired_at:int

@dataclass(frozen=True)
class Plan:
    intake_serial:int
    destination:str
    broker_generation:int
    nonce:str
    recipient_sha:str
    run:int
    commit:str
    approved_at:int
    expires_at:int
    prior_sha:str
    commitment:str

    @property
    def challenge(self):
        # Existing v1 signed/encrypted CONFIG already binds "challenge".
        # This candidate binds the new destination/serial/nonce without changing
        # the historical v1 packet. Deployment must use this exact derived value.
        # run/commit/time are pinned after official dispatch/review and are
        # independently bound by the existing transfer CONFIG; including them
        # here would create a circular commit and unavailable pre-dispatch run.
        intent={k:v for k,v in asdict(self).items() if k not in {"run","commit","approved_at","expires_at"}}
        return digest(["GENERAL35-intake-intent-v2",intent])

@dataclass(frozen=True)
class Observation:
    # Must come from independently authenticated operator official readback,
    # never packet/job input. This structure is not proof of that provenance.
    destination:str
    run:int
    commit:str
    attempt:int
    event:str
    branch:str
    verify_success:bool
    relay_success:bool
    deposited_at:int
    packet_sha:str
    size:int

def validate(prior,plan,obs,now):
    check(type(prior) is Prior and type(plan) is Plan and type(obs) is Observation and integer(now))
    check(integer(prior.intake_serial) and integer(prior.run) and integer(prior.expired_at)
          and prior.destination==("general35_intake" if prior.intake_serial==1 else "general35_intake_v"+str(prior.intake_serial))
          and hexn(prior.challenge,64) and hexn(prior.recipient_sha,64)
          and hexn(prior.commit,40) and hexn(prior.evidence_sha,64))
    check(integer(plan.intake_serial) and plan.intake_serial==prior.intake_serial+1
          and plan.destination=="general35_intake_v"+str(plan.intake_serial)
          and plan.destination!=prior.destination
          and type(plan.broker_generation) is int and plan.broker_generation==1
          and integer(plan.run) and plan.run!=prior.run
          and hexn(plan.commit,40) and plan.commit!=prior.commit
          and hexn(plan.nonce,64) and hexn(plan.recipient_sha,64)
          and plan.recipient_sha!=prior.recipient_sha and plan.challenge!=prior.challenge
          and plan.prior_sha==prior.evidence_sha and hexn(plan.commitment,64))
    check(integer(plan.approved_at) and integer(plan.expires_at)
          and prior.expired_at<=plan.approved_at
          and plan.approved_at<=now<plan.expires_at<=plan.approved_at+TTL)
    check(obs.destination==plan.destination and type(obs.run) is int and obs.run==plan.run
          and obs.commit==plan.commit and type(obs.attempt) is int and obs.attempt==1
          and obs.event=="workflow_dispatch" and obs.branch=="refs/heads/main"
          and obs.verify_success is True and obs.relay_success is True
          and integer(obs.deposited_at)
          and plan.approved_at<=obs.deposited_at<=now
          and now-obs.deposited_at<TTL and hexn(obs.packet_sha,64)
          and type(obs.size) is int and obs.size==1436)
    return plan.challenge

class Journal:
    """Operator-private metadata-only SQLite; no auto retry or enrollment.
    Existing record must be administratively seeded/read back outside candidate.
    """
    def __init__(self,connection,*,clock):
        check(type(connection) is sqlite3.Connection and connection.isolation_level is None and not connection.in_transaction)
        check(callable(clock))
        self.db=connection
        self.clock=clock
        self.db.execute("""CREATE TABLE IF NOT EXISTS intake_gate_fixture(
          serial INTEGER PRIMARY KEY, destination TEXT UNIQUE NOT NULL,
          challenge TEXT UNIQUE NOT NULL, recipient_sha TEXT UNIQUE NOT NULL,
          run INTEGER UNIQUE NOT NULL, commit_sha TEXT NOT NULL,
          evidence_sha TEXT UNIQUE NOT NULL, not_after INTEGER NOT NULL,
          plan_sha TEXT, state TEXT NOT NULL CHECK(state IN ('EXPIRED','CHECKING')),
          CHECK(state<>'CHECKING' OR plan_sha IS NOT NULL))""")
    def begin(self,prior,plan,obs,now):
        challenge=validate(prior,plan,obs,now)
        check(not self.db.in_transaction)
        opened=False
        try:
            self.db.execute("BEGIN IMMEDIATE")
            opened=True
            locked_now=self.clock()
            check(integer(locked_now) and locked_now>=now)
            validate(prior,plan,obs,locked_now)
            last=self.db.execute("SELECT serial,destination,challenge,recipient_sha,run,commit_sha,evidence_sha,not_after,state FROM intake_gate_fixture ORDER BY serial DESC LIMIT 1").fetchone()
            check(last==(prior.intake_serial,prior.destination,prior.challenge,prior.recipient_sha,prior.run,prior.commit,prior.evidence_sha,prior.expired_at,"EXPIRED"))
            self.db.execute("INSERT INTO intake_gate_fixture VALUES(?,?,?,?,?,?,?,?,?,'CHECKING')",
               (plan.intake_serial,plan.destination,challenge,plan.recipient_sha,plan.run,plan.commit,obs.packet_sha,plan.expires_at,digest(asdict(plan))))
            final_now=self.clock()
            check(integer(final_now) and final_now>=locked_now)
            validate(prior,plan,obs,final_now)
            self.db.commit()
        except Exception:
            if opened: self.db.rollback()
            raise PermissionError("intake_denied_or_uncertain") from None
        # No acceptance flag. CHECKING blocks replay even after lost response.
        return {"state":"CHECKING","identity_bound":False,"enrollment_permitted":False}
