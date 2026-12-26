"""Negative policy contracts. Actual NTFS and SQLite tests use a disposable Windows VM."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import ast
import textwrap
import unittest

from core import p2_windows_store35 as store
from core import p2_windows_acl35 as acl
from core import p2_windows_filesystem35 as fs

USER = "S-1-5-21-1000-2000-3000-1001"
OTHER = "S-1-5-32-545"
ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/general35-p2-private-store-lab.yml"


def ace(sid, mask, flags):
    return {"kind": "allow", "sid": sid, "mask": mask, "flags": flags}


def sample(kind):
    flags = {"directory": 3, "database": 0, "rollback": 16}[kind]
    return {"owner": USER, "dacl_present": True, "protected": kind != "rollback",
            "aces": [ace(USER, store.MODIFY, flags), ace(acl.SYSTEM, acl.FILE_ALL_ACCESS, flags)]}


class StorePolicy(unittest.TestCase):
    def test_rejected_implicit_creation_stays_rejected(self):
        t = {"sid": USER, "thread_impersonating": False, "dacl_present": True,
             "aces": [ace(USER, store.MODIFY, 0), ace(OTHER, 1, 0)]}
        copy = deepcopy(t)
        with self.assertRaises(fs.FsStop) as err:
            fs.verify_default_dacl(t)
        self.assertEqual(err.exception.reason, "FS_TOKEN_UNTRUSTED_ALLOW")
        self.assertEqual(store.owner(t), USER)
        for is_dir in [True, False]:
            value = store.descriptor(store.owner(t), is_dir)
            self.assertNotIn(OTHER, value)
            self.assertIn("D:PAI", value)
            self.assertEqual(value.count("(A;"), 2)
            self.assertEqual(value.count("OICI"), 2 if is_dir else 0)
        self.assertEqual(copy, t)
        for delta in [dict(sid=acl.ADMIN), dict(sid=USER + ")"), dict(dacl_present=False),
                      dict(thread_impersonating=True), dict(thread_impersonating=0)]:
            with self.assertRaises(store.StoreStop):
                store.owner({**t, **delta})

    def test_only_two_trustees_and_exact_rights(self):
        for kind in ("directory", "database", "rollback"):
            ok = sample(kind)
            store.verify_acl(ok, USER, kind)
            for bad in [dict(protected=not ok["protected"]), dict(owner=OTHER),
                        dict(dacl_present=1), dict(aces=ok["aces"][:1]),
                        dict(aces=ok["aces"] * 2), dict(aces=ok["aces"] + [ace(OTHER, 1, 0)])]:
                with self.assertRaises(store.StoreStop):
                    store.verify_acl({**ok, **bad}, USER, kind)
            for index in (0, 1):
                for delta in [dict(flags=8), dict(flags=True), dict(kind="deny"), dict(sid=OTHER),
                              dict(mask=0), dict(mask=True), dict(mask=0xffffffff),
                              dict(sid=ok["aces"][1-index]["sid"])]:
                    v = deepcopy(ok)
                    v["aces"][index].update(delta)
                    with self.assertRaises(store.StoreStop):
                        store.verify_acl(v, USER, kind)

    def test_no_ancestor_replacement_or_delete_child(self):
        base = sample("directory")
        for root in [True, False]:
            for mask in (0x40, 0x10000, 0x40000, 0x80000, 0x100, 0x10000000, 0x40000000, 2):
                with self.assertRaises(store.StoreStop):
                    store.ancestor({**base, "aces": [ace(OTHER, mask, 0)]}, USER, root=root)
        with self.assertRaises(store.StoreStop):
            store.ancestor({**base, "aces": [ace(OTHER, 4, 0)]}, USER, local=True)
        with self.assertRaises(store.StoreStop):
            store.ancestor({**base, "owner": OTHER}, USER)
        store.ancestor({**base, "aces": [ace(OTHER, 0x1200a9, 0)]}, USER)

    def test_proof_is_specific_to_identity_files_and_build(self):
        example = SimpleNamespace(sid=USER, integrity=("S-1-16-8192", 1), token={"sid": USER},
                                  refs=[("path", ((4, "id"), sample("directory")), {})])
        args = [example, (4, "file"), ("3.45.1", "src", "build"), "123", "b"*40, b"x"*32]
        original = store._anchor(*args)
        for index, replacement in [(1, (4, "copy")), (2, ("3.45.1", "src", "other")),
                                   (3, "456"), (4, "f"*40), (5, b"y"*32)]:
            changed = list(args)
            changed[index] = replacement
            self.assertNotEqual(original, store._anchor(*changed))
        example.refs[0][1][1]["aces"][0]["mask"] = 1
        self.assertNotEqual(original, store._anchor(*args))
        with self.assertRaises(store.StoreStop):
            store._principal("invalid", "b"*40)

    def test_integrity(self):
        for sid, bits in [("S-1-16-4096", 1), ("S-1-16-8192", 0), ("S-1-16-8192", True),
                          ("S-1-16-8192", 8), ("S-1-16-8192\n", 1), (USER, 1)]:
            with self.assertRaises(store.StoreStop):
                store.check_label(sid, bits)
        for sid in ("S-1-16-8192", "S-1-16-12288"):
            store.check_label(sid, 1)

    def test_no_ambient_scope_or_path(self):
        with self.assertRaises(store.StoreStop):
            store.bound_store(Path(store.JOURNAL))
        with self.assertRaises(store.StoreStop):
            with store.storage(initialize="yes"):
                self.fail()
        with self.assertRaises(store.StoreStop):
            store.descriptor(USER + "(A;;FA;;;WD)", True)

    def test_no_mutation_of_existing_security_objects(self):
        source = (ROOT / "core/p2_windows_store35.py").read_text(encoding="utf-8")
        for forbidden in ["SetTokenInformation", "SetNamedSecurityInfo", "SetFileSecurity",
                          "SetSecurityInfo", "AdjustTokenPrivileges", "icacls", "takeown",
                          "RemoveDirectory", "DeleteFile", "os.remove", "os.replace", "unlink("]:
            self.assertNotIn(forbidden, source)
        self.assertIn("self.mkdir(str(path), sa)", source)
        self.assertIn("0xc0000000, 0, sa, 1,", source)

    def test_no_unexpected_names_or_sidecars(self):
        fake = SimpleNamespace(directory="unused")
        for extra in ("x", store.JOURNAL + "-shm", store.JOURNAL + "-wal",
                      store.JOURNAL + "-journal", store.PROBE + "-journal"):
            with patch.object(store.os, "listdir", return_value=[store.PROBE, store.JOURNAL, extra]):
                with self.assertRaises(store.StoreStop):
                    store.Store.inventory(fake, store.JOURNAL, False)
        with patch.object(store.os, "listdir",
                          return_value=[store.PROBE, store.JOURNAL, store.JOURNAL + "-journal"]):
            store.Store.inventory(fake, store.JOURNAL, True)

    def test_marker_uses_actual_file_checks(self):
        with self.assertRaises(store.StoreStop):
            store.check_marker(SimpleNamespace(), anchor="0"*64)
        self.assertEqual(store.reason(ValueError("raw")), "NATIVE_ERROR")
        self.assertEqual(store.reason(store.StoreStop("private or remote")), "NATIVE_ERROR")


class OperatorPolicy(unittest.TestCase):
    def setUp(self):
        self.raw = WORKFLOW.read_text(encoding="utf-8")
        head, body = self.raw.split("        run: |\n")
        self.head = head
        self.ns = {"__name__": "offline"}
        exec(compile(textwrap.dedent(body), "<offline>", "exec"), self.ns)

    def test_owner_lab_only(self):
        for clause in ["on:\n  workflow_dispatch:\npermissions: {}", "environment: lab",
                       "group: general35-local-readiness", "cancel-in-progress: false",
                       "github.actor == github.repository_owner", "github.run_attempt == '1'",
                       "github.ref == 'refs/heads/main'", "github.actor_id == '334182461'",
                       "github.repository_id == '1389293938'", "shell: python.exe -I -B -S {0}"]:
            self.assertIn(clause, self.head)
        for forbidden in ["secrets.", "actions/checkout", "pull_request:", "schedule:", "push:",
                          "workflow_call:", "PGPASSWORD", "PGHOST", "Journal.create", "broker.perform"]:
            self.assertNotIn(forbidden, self.raw)

    def test_all_sources_pinned_twice(self):
        expected = {f"core.{name}": sha256((ROOT / "core" / (name + ".py")).read_bytes()).hexdigest()
                    for name in ("p2_windows_acl35", "p2_windows_filesystem35", "p2_windows_explicit_diag35", "p2_windows_store35")}
        self.assertEqual(self.ns["PINS"], expected)
        child = ast.parse(self.ns["CHILD"])
        pins = next(x for x in child.body if isinstance(x, ast.Assign) and x.targets[0].id == "PINS")
        self.assertEqual(ast.literal_eval(pins.value), expected)
        self.assertIn("store.initialize_probe(sys.argv[1],sys.argv[2])", self.ns["CHILD"])

    def test_fixed_receipt_enum(self):
        self.assertEqual(set(self.ns["STOPS"]), store.STOPS)
        for code in store.STOPS:
            raw = code.encode("ascii")
            self.assertEqual(self.ns["parse_failure"](raw + b"\r\n"), code)
            self.assertEqual(self.ns["parse_failure"](raw + b"\nprivate"), "CHILD")

    def test_reject_mismatched_identity_before_network(self):
        for key in self.ns["EXPECTED"]:
            env = {**self.ns["EXPECTED"], key: "wrong"}
            flags = SimpleNamespace(isolated=1, dont_write_bytecode=1, no_site=1)
            with patch.object(self.ns["sys"], "platform", "win32"), patch.object(self.ns["sys"], "flags", flags), \
                    patch.dict(self.ns["os"].environ, env, clear=True), \
                    patch.object(self.ns["urllib"].request, "build_opener", side_effect=AssertionError), \
                    self.assertRaises(PermissionError):
                self.ns["run"]()
