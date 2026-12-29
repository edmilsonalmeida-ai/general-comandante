"""Offline regression tests for GitHub codeload ZIP entry types."""
import ast
import hashlib
import io
import pathlib
import stat
import struct
import subprocess
import textwrap
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATHS = (
    ".github/workflows/general26-prospective-policy-probe-lab.yml",
    "experimentos/general26/prospective_hold_candidate/workflow.yml.example",
)
SHA = "a" * 40


def load(path):
    source = (ROOT / path).read_text()
    tree = ast.parse(textwrap.dedent(source.split("        run: |\n", 1)[1]))
    keep = {"FILES", "FILE_PINS", "PACKAGE_PIN"}
    body = [
        node for node in tree.body
        if (isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in keep)
        or (isinstance(node, ast.FunctionDef) and node.name in {"need", "checked_sources"})
    ]
    ns = dict(hashlib=hashlib, io=io, pathlib=pathlib, stat=stat, zipfile=zipfile)
    exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), ns)
    function = next(node for node in body
                    if isinstance(node, ast.FunctionDef) and node.name == "checked_sources")
    return ns, function


def set_attributes(raw, attributes):
    # Python's ZIP writer replaces a zero external_attr with a default mode.
    # Edit the central directory to reproduce the bytes stored by codeload.
    data = bytearray(raw)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        offset = z.start_dir
        count = len(z.infolist())
    for _ in range(count):
        assert data[offset:offset + 4] == b"PK" + bytes([1, 2])
        name_len, extra_len, comment_len = struct.unpack_from("<HHH", data, offset + 28)
        name = data[offset + 46:offset + 46 + name_len].decode("utf-8")
        if name in attributes:
            struct.pack_into("<I", data, offset + 38, attributes[name])
        offset += 46 + name_len + extra_len + comment_len
    return bytes(data)


class CodeloadZipTypes(unittest.TestCase):
    def name(self, ns, index):
        return "general-comandante-" + SHA + "/" + ns["FILES"][index]

    def archive(self, ns, *, attr=0, changed=None, changed_attr=0,
                directory=False, tamper=False, creator=None, changed_creator=None):
        buf = io.BytesIO()
        prefix = "general-comandante-" + SHA + "/"
        attributes = {prefix: 0x10}
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
            root = zipfile.ZipInfo(prefix)
            root.create_system = 0
            z.writestr(root, b"")
            for index, rel in enumerate(ns["FILES"]):
                selected = index == changed
                name = self.name(ns, index)
                if selected and directory:
                    name += "/"
                info = zipfile.ZipInfo(name)
                effective_attr = changed_attr if selected else attr
                explicit_creator = changed_creator if selected and changed_creator is not None else creator
                info.create_system = (3 if effective_attr >> 16 else 0) if explicit_creator is None else explicit_creator
                attributes[name] = effective_attr
                data = (ROOT / rel).read_bytes()
                if selected and tamper:
                    data += b"#bad"
                z.writestr(info, data)
        return set_attributes(buf.getvalue(), attributes)

    def cases(self):
        for path in PATHS:
            ns, function = load(path)
            yield path, ns, function

    def condition(self, path, function):
        checks = [
            node for node in ast.walk(function)
            if isinstance(node, ast.GeneratorExp)
            and "external_attr" in ast.unparse(node.elt)
        ]
        self.assertEqual(len(checks), 1)
        return compile(ast.Expression(body=checks[0].elt), path, "eval")

    def test_codeload_zero_attributes_and_regular_files_pass(self):
        for path, ns, _ in self.cases():
            expected = [(ROOT / rel).read_bytes() for rel in ns["FILES"]]
            for attr in (0, 0o100644 << 16, 0o100755 << 16):
                with self.subTest(path=path, attr=oct(attr)):
                    raw = self.archive(ns, attr=attr)
                    with zipfile.ZipFile(io.BytesIO(raw)) as z:
                        for index in range(len(ns["FILES"])):
                            info = z.getinfo(self.name(ns, index))
                            self.assertEqual(info.external_attr, attr)
                    self.assertEqual(ns["checked_sources"](raw, SHA), expected)

    def test_symlink_rejected_at_every_position(self):
        for path, ns, function in self.cases():
            condition = self.condition(path, function)
            for index in range(len(ns["FILES"])):
                with self.subTest(path=path, index=index):
                    raw = self.archive(ns, changed=index, changed_attr=0o120777 << 16)
                    with zipfile.ZipFile(io.BytesIO(raw)) as z:
                        name = self.name(ns, index)
                        self.assertEqual(z.getinfo(name).external_attr, 0o120777 << 16)
                        self.assertFalse(eval(condition, dict(ns, z=z, n=name)))
                    with self.assertRaises(PermissionError):
                        ns["checked_sources"](raw, SHA)

    def test_directories_rejected(self):
        for path, ns, function in self.cases():
            condition = self.condition(path, function)
            for index in range(len(ns["FILES"])):
                name = self.name(ns, index)
                with self.subTest(path=path, index=index, kind="typed-directory"):
                    raw = self.archive(ns, changed=index,
                                       changed_attr=(0o040755 << 16) | 0x10)
                    with self.assertRaises(PermissionError):
                        ns["checked_sources"](raw, SHA)
                for attr in (0, (0o040755 << 16) | 0x10, 0o100644 << 16):
                    with self.subTest(path=path, index=index, kind="trailing-slash",
                                      attr=oct(attr)):
                        raw = self.archive(ns, changed=index, changed_attr=attr,
                                           directory=True)
                        # The workflow looks up exact file names.
                        with self.assertRaises(PermissionError):
                            ns["checked_sources"](raw, SHA)
                        # Also exercise its own entry-type condition on a directory.
                        with zipfile.ZipFile(io.BytesIO(raw)) as z:
                            directory_name = name + "/"
                            self.assertTrue(z.getinfo(directory_name).is_dir())
                            self.assertEqual(z.getinfo(directory_name).external_attr, attr)
                            self.assertFalse(
                                eval(condition, dict(ns, z=z, n=directory_name)))

    def test_other_special_types_rejected(self):
        for path, ns, _ in self.cases():
            for mode in (0o020644, 0o060644, 0o010644, 0o140644, 0o000644):
                with self.subTest(path=path, mode=oct(mode)):
                    raw = self.archive(ns, changed=0, changed_attr=mode << 16)
                    with self.assertRaises(PermissionError):
                        ns["checked_sources"](raw, SHA)

    def test_dos_attributes_and_unknown_creator_rejected(self):
        for path, ns, _ in self.cases():
            for creator, attr in ((0, 0x10), (0, 0x400), (0, 0x20), (3, 0), (7, 0),
                                  (0, 0o100644 << 16), (7, 0o100644 << 16),
                                  (3, (0o100644 << 16) | 0x10)):
                with self.subTest(path=path, creator=creator, attr=hex(attr)):
                    raw = self.archive(ns, changed=0, changed_attr=attr, changed_creator=creator)
                    with self.assertRaises(PermissionError):
                        ns["checked_sources"](raw, SHA)

    def test_actual_git_archive_exact_five_paths(self):
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, timeout=10).decode().strip()
        for path, ns, _ in self.cases():
            raw = subprocess.check_output(["git", "archive", "--format=zip",
                "--prefix=general-comandante-" + sha + "/", "HEAD", "--", *ns["FILES"]],
                cwd=ROOT, timeout=30)
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                infos = [z.getinfo("general-comandante-" + sha + "/" + p) for p in ns["FILES"]]
                self.assertTrue(any(i.create_system == 0 and i.external_attr == 0 for i in infos))
            self.assertEqual(ns["checked_sources"](raw, sha), [(ROOT / p).read_bytes() for p in ns["FILES"]])

    def test_codeload_archive_still_requires_matching_hashes(self):
        for path, ns, _ in self.cases():
            with self.subTest(path=path):
                raw = self.archive(ns, changed=0, tamper=True)
                with self.assertRaises(PermissionError):
                    ns["checked_sources"](raw, SHA)


if __name__ == "__main__":
    unittest.main()
