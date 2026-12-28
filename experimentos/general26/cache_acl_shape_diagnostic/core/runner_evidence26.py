"""Local read-only evidence for the current process, never operator authority."""
import os
from pathlib import Path
import subprocess

from eligibility26 import ALLOWED, valid_sid

TASK_RESULTS = ("UNVERIFIED", "AMBIGUOUS", "ACTION_UNVERIFIED", "PRINCIPAL_UNVERIFIED",
                "VISIBLE_ACTION_PRINCIPAL_MATCH")
# Fixed local COM read. Do not enumerate definitions, read task XML, variables or
# unrelated actions. Only inspect a unique running GENERAL task at the root.
TASK_QUERY = r"""
$ErrorActionPreference='Stop'
$WarningPreference='SilentlyContinue'
$ProgressPreference='SilentlyContinue'
try {
  $id=[Security.Principal.WindowsIdentity]::GetCurrent()
  if ($id.User.Value -cne [Console]::ReadLine()) {throw 'identity'}
  $s=New-Object -ComObject 'Schedule.Service'
  $s.Connect()
  $running=@($s.GetRunningTasks(0) | Where-Object { $_.Path -match '\A\\GENERAL[-_ ][A-Za-z0-9 _-]{1,100}\z' })
  if ($running.Count -eq 0) {exit 1}
  if ($running.Count -ne 1) {[Console]::Write('AMBIGUOUS');exit 0}
  $r=$running[0]
  $t=$s.GetFolder('\').GetTask($r.Name)
  if ($r.State -ne 4 -or $t.Path -ine $r.Path -or $t.State -ne 4 -or !$t.Enabled) {exit 1}
  $def=$t.Definition
  if ($def.Actions.Count -ne 1) {exit 1}
  $a=$def.Actions.Item(1)
  if ($a.Type -ne 0) {exit 1}
  $direct=($a.Path -ieq 'C:\actions-runner-general\run.cmd' -and !$a.Arguments)
  $cmd=($a.Path -ieq [IO.Path]::Combine([Environment]::SystemDirectory,'cmd.exe') -and
     $a.Arguments -match '\A/d +/c +(?:"C:\\actions-runner-general\\run\.cmd"|C:\\actions-runner-general\\run\.cmd)\z')
  if (!($direct -or $cmd)) {[Console]::Write('ACTION_UNVERIFIED');exit 0}
  if ($def.Principal.GroupId -or !$def.Principal.UserId -or
      ($def.Principal.UserId -ine $id.Name -and $def.Principal.UserId -cne $id.User.Value)) {
    [Console]::Write('PRINCIPAL_UNVERIFIED');exit 0
  }
  [Console]::Write('VISIBLE_ACTION_PRINCIPAL_MATCH')
} catch {exit 1}
"""


def require(ok):
    if not ok:
        raise PermissionError("RUNNER_OBSERVATION_REFUSED")


def task_scope(api, sid):
    """Even a match does not establish the parent chain or host identity."""
    try:
        c, w = api.c, api.w
        require(valid_sid(sid))
        system_dir = c.WinDLL("kernel32.dll", winmode=0x800).GetSystemDirectoryW
        system_dir.argtypes = (w.LPWSTR, w.UINT)
        system_dir.restype = w.UINT
        buf = c.create_unicode_buffer(32768)
        require(0 < system_dir(buf, len(buf)) < len(buf))
        system = Path(buf.value)
        ps = system / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        require(ps.is_file() and ps.resolve(strict=True) == ps)
        env = {k: str(system.parent) for k in ("SYSTEMROOT", "WINDIR")}
        env.update(PATH=str(system), PSModulePath=str(ps.parent / "Modules"))
        proc = subprocess.run([str(ps), "-NoLogo", "-NoProfile", "-NonInteractive",
                               "-Command", TASK_QUERY], cwd=system, env=env,
                              input=(sid + "\r\n").encode("ascii"), capture_output=True,
                              timeout=12, check=False)
        if not proc.returncode and not proc.stderr and len(proc.stdout) <= 40:
            answer = proc.stdout.decode("ascii")
            if answer in TASK_RESULTS:
                return answer
    except Exception:
        pass
    return "UNVERIFIED"


def token_groups(api, token):
    """Private group snapshot. Never log names, SIDs, flags or hashes."""
    c, w = api.c, api.w

    class Entry(c.Structure):
        _fields_ = [("sid", c.c_void_p), ("attrs", w.DWORD)]

    class Header(c.Structure):
        _fields_ = [("count", w.DWORD), ("items", Entry * 1)]

    size = w.DWORD()
    require(not api.info(token, 2, None, 0, c.byref(size))
            and c.get_last_error() == 122 and c.sizeof(Header) <= size.value <= 262144)
    raw = c.create_string_buffer(size.value)
    require(api.info(token, 2, raw, len(raw), c.byref(size))
            and c.sizeof(Header) <= size.value <= len(raw))
    base = c.addressof(raw)
    offset = Header.items.offset
    count = Header.from_buffer(raw).count
    end = offset + count * c.sizeof(Entry)
    require(0 < count <= 4096 and end <= size.value)
    groups = []
    for g in (Entry * count).from_buffer(raw, offset):
        p = g.sid
        require(p and base + end <= p <= base + size.value - 8)
        n = c.c_ubyte.from_address(p + 1).value
        require(n <= 15 and p + 8 + 4 * n <= base + size.value and api.sid_valid(p))
        groups.append((api.sid(p), int(g.attrs)))
    return tuple(groups)


def token_rights(api, sd, aces):
    """AccessCheck on the very same descriptor as the ACE snapshot.

    Results only for this process token and root DACL. No inference about
    human operators, services, child objects, mandatory integrity or repair.
    """
    c, w = api.c, api.w
    adv = c.WinDLL("advapi32.dll", winmode=0x800, use_last_error=True)
    dup = adv.DuplicateToken
    dup.argtypes = (w.HANDLE, c.c_int, c.POINTER(w.HANDLE))
    dup.restype = w.BOOL

    class Mapping(c.Structure):
        _fields_ = [(k, w.DWORD) for k in ("read", "write", "execute", "all")]

    check = adv.AccessCheck
    check.argtypes = (c.c_void_p, w.HANDLE, w.DWORD, c.POINTER(Mapping), c.c_void_p,
                      c.POINTER(w.DWORD), c.POINTER(w.DWORD), c.POINTER(w.BOOL))
    check.restype = w.BOOL
    mapping = Mapping(0x120089, 0x120116, 0x1200a0, 0x1f01ff)
    primary, imp = w.HANDLE(), w.HANDLE()
    api.no_impersonation()
    try:
        require(api.process_token(api.process(), 0x000a, c.byref(primary)))
        require(dup(primary, 2, c.byref(imp)))
        groups = token_groups(api, imp)
        enabled = {sid for sid, attrs in groups if attrs & 4 and not attrs & 16}
        priv = c.create_string_buffer(16384)
        size, granted, allowed = w.DWORD(len(priv)), w.DWORD(), w.BOOL()
        require(check(sd, imp, 0x02000000, c.byref(mapping), priv, c.byref(size),
                      c.byref(granted), c.byref(allowed)) and allowed.value == 1)
        # ACL read + traverse, add-file + add-folder, WRITE_DAC. No actual write.
        rights = granted.value
        exposure = any(a["kind"] == "allow" and not a["flags"] & 8
                       and a["sid"] in enabled and a["sid"] not in {"S-1-5-32-544", "S-1-5-18"}
                       and a["mask"] & ~ALLOWED for a in aces)
        summary = dict(groups_checked=True, enabled_group_excess=exposure,
                       root_read_traverse=rights & 0x200a1 == 0x200a1,
                       root_create_both=rights & 6 == 6, root_write_dac=bool(rights & 0x40000))
        return groups, rights, summary
    finally:
        if imp:
            api.close(imp)
        if primary:
            api.close(primary)
