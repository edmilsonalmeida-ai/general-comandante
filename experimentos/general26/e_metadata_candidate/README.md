# GENERAL #26 — historical DeepSeek credential file metadata only

Objective: record temporal evidence from the existing authorized Windows profile
for the already documented fixed DPAPI credential file. File metadata does not
authenticate the key or identify the provider account, project or receipt. Do not
open the file, read/copy its encrypted bytes, decrypt, reveal or hash the key,
derive a masked suffix, call any provider or read arbitrary file content.

The Windows-only probe uses repeated lstat on the exact local C: profile chain,
rejects reparse points, aliases, hardlinks, changed metadata and unavailable IDs.
It emits only UTC creation and modification times, two historical time
comparisons, public run/commit identity and explicit negative authority flags.
Python 3.11 on Windows uses st_ctime_ns for birth; >=3.12 uses st_birthtime_ns.
File dates are mutable and may reflect replacement/copy/rewrap, not key issuance.
Historical canary evidenced by 9 Dec 21:01:22Z; balance response 19 Dec 15:31:45Z.
Official docs: https://docs.python.org/3.12/library/os.html
No claim of account attribution or paid reconciliation.

Inactive workflow example has one manually dispatched LAB-only step, same
GENERAL concurrency and existing Windows runner; no checkout, credentials,
provider network or database. Future activation requires reviewed exact bytes,
true CI green, protected native environment and one authorized dispatch.
Never rerun a stopped execution blindly. No new spending, no production.

Independent audit found two fixture defects: nanosecond crossing rounded down,
and coherent forged env paths. Corrected exact integer ns comparisons and
native SHGetKnownFolderPath for current user Profile and LocalAppData through
system DLLs, matched against runner env before lstat (no path emitted).
Official Microsoft docs: https://learn.microsoft.com/windows/win32/api/shlobj_core/nf-shlobj_core-shgetknownfolderpath
and https://learn.microsoft.com/windows/win32/shell/knownfolderid
This is still an actual future native check, not a native proof from mocks.
Two lstat scans cannot exclude an ABA substitution or mutable file times;
never infer account identity or cryptographic continuity from them.
