"""Prospective disposable Windows-hosted fixture, no actual runner-root access."""
import json,os,sys,tempfile
from pathlib import Path
import e26_diag as diag
from core import p2_windows_store35 as old
from core import p2_windows_filesystem35 as fs

STAGES=frozenset(["FIXTURE_ENVIRONMENT","NATIVE_INIT","TEMP_PATH","PARENT_HOLD","PARENT_METADATA","FRESH_DIRECTORY","API_BIND","FRESH_HOLD","FRESH_METADATA","ACL_FIRST","REOPEN_HOLD","ACL_REOPEN","REOPEN_RELEASE","ACL_HELD_FINAL","HELD_RELEASE","PARENT_RELEASE"])
class FixtureStop(Exception):pass

def main():
    stage="FIXTURE_ENVIRONMENT"
    try:
        stage='FIXTURE_ENVIRONMENT'
        expected={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"pull_request",
                  "GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
                  "RUNNER_ENVIRONMENT":"github-hosted","RUNNER_OS":"Windows","RUNNER_ARCH":"X64"}
        diag.req(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
                 and sys.flags.no_site and all(os.environ.get(k)==v for k,v in expected.items()))
        # No path input, no user data or host files; object created exclusively on disposable CI.
        stage='NATIVE_INIT'
        api=old.Native()
        stage='TEMP_PATH'
        temp=Path(fs.acl.strict_path(os.environ.get("RUNNER_TEMP")))
        stage='PARENT_HOLD'
        with api.hold(temp,"PATH") as parent:
            stage='PARENT_METADATA'
            parent_meta=fs.metadata(api.metadata(parent),directory=True,volume=None)
            # Exactly one empty synthetic directory. No ACL change or cleanup on ambiguous result;
            # hosted CI disposes the VM. Never invoke this on a persistent self-hosted runner.
            stage='FRESH_DIRECTORY'
            leaf=Path(tempfile.mkdtemp(prefix="e26-acl-coherent-fixture-",dir=temp))
            diag.req(leaf.parent==temp)
            stage='API_BIND'
            binds=diag.binder(api)
            stage='FRESH_HOLD'
            with api.hold(leaf,"PATH") as h:
                stage='FRESH_METADATA'
                ident=fs.metadata(api.metadata(h),directory=True,volume=parent_meta[0])
                stage='ACL_FIRST'
                first=diag.coherent_acl(api,h,binds)
                stage='REOPEN_HOLD'
                with api.hold(leaf,"PATH") as again:
                    stage='ACL_REOPEN'
                    diag.req(fs.metadata(api.metadata(again),directory=True,volume=parent_meta[0])==ident
                             and diag.coherent_acl(api,again,binds)==first)
                    stage='REOPEN_RELEASE'
                stage='ACL_HELD_FINAL'
                diag.req(diag.coherent_acl(api,h,binds)==first and
                         fs.metadata(api.metadata(parent),directory=True,volume=parent_meta[0])==parent_meta)
                stage='HELD_RELEASE'
            stage='PARENT_RELEASE'
        print("E26_DISPOSABLE_COHERENT_DACL_FIXTURE_OK",flush=True)
    except BaseException:
        # Fixed internal stage, never exception payload.
        raise FixtureStop(stage if stage in STAGES else "FIXTURE_ENVIRONMENT") from None
if __name__=="__main__":
    try:main()
    except FixtureStop as e:
        stage=e.args[0] if len(e.args)==1 and type(e.args[0]) is str and e.args[0] in STAGES else "FIXTURE_ENVIRONMENT"
        print("E26_DISPOSABLE_COHERENT_DACL_FIXTURE_STOP stage="+stage,flush=True)
        raise SystemExit(2)
