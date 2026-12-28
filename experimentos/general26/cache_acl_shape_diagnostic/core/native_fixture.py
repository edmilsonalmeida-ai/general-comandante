"""Prospective disposable Windows-hosted fixture, no actual runner-root access."""
import json,os,sys,tempfile
from pathlib import Path
import e26_diag as diag
from core import p2_windows_store35 as old
from core import p2_windows_filesystem35 as fs

def main():
    expected={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"pull_request",
              "GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
              "RUNNER_ENVIRONMENT":"github-hosted","RUNNER_OS":"Windows","RUNNER_ARCH":"X64"}
    diag.req(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode
             and sys.flags.no_site and all(os.environ.get(k)==v for k,v in expected.items()))
    # No path input, no user data or host files; object created exclusively on disposable CI.
    api=old.Native()
    temp=Path(fs.acl.strict_path(os.environ.get("RUNNER_TEMP")))
    with api.hold(temp,"PATH") as parent:
        parent_meta=fs.metadata(api.metadata(parent),directory=True,volume=None)
        # Exactly one empty synthetic directory. No ACL change or cleanup on ambiguous result;
        # hosted CI disposes the VM. Never invoke this on a persistent self-hosted runner.
        leaf=Path(tempfile.mkdtemp(prefix="e26-acl-coherent-fixture-",dir=temp))
        diag.req(leaf.parent==temp)
        binds=diag.binder(api)
        with api.hold(leaf,"PATH") as h:
            ident=fs.metadata(api.metadata(h),directory=True,volume=parent_meta[0])
            first=diag.coherent_acl(api,h,binds)
            with api.hold(leaf,"PATH") as again:
                diag.req(fs.metadata(api.metadata(again),directory=True,volume=parent_meta[0])==ident
                         and diag.coherent_acl(api,again,binds)==first)
            diag.req(diag.coherent_acl(api,h,binds)==first and
                     fs.metadata(api.metadata(parent),directory=True,volume=parent_meta[0])==parent_meta)
    print("E26_DISPOSABLE_COHERENT_DACL_FIXTURE_OK",flush=True)
if __name__=="__main__":
    try:main()
    except BaseException:
        print("E26_DISPOSABLE_COHERENT_DACL_FIXTURE_STOP",flush=True)
        raise SystemExit(2)
