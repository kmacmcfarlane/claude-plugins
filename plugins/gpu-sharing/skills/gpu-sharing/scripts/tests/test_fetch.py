"""run --tag and fetch: a job's outputs kept under the state dir and returned as a tar whose
top entry is the tag's folder. Opened through descriptors only, never through a symlink;
folders and regular files only; bounded in entries, depth and bytes, refused whole before a
byte is written; no owner names; no lock. Real processes, every call bounded.
"""
import fcntl
import io
import json
import os
import subprocess
import sys
import tarfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import gs  # noqa: E402
from hosttools import HostCase, write_exec  # noqa: E402

PATCHED = """import importlib.util, sys
spec = importlib.util.spec_from_file_location("g", sys.argv[1])
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
g.FETCH_ENTRIES_MAX, g.FETCH_DEPTH_MAX = int(sys.argv[2]), int(sys.argv[3])
sys.exit(g.main(sys.argv[4:]))
"""


class Fetch(HostCase):
    def out(self, tag="t"):
        d = Path(self.dir, "out", tag)
        d.mkdir(parents=True, mode=0o700, exist_ok=True)
        os.chmod(Path(self.dir, "out"), 0o700)
        return d

    def fetch(self, *args, patched=None, timeout=30):
        argv = ["python3", self.script]
        if patched:
            argv = ["python3", "-c", PATCHED, self.script, *map(str, patched)]
        return subprocess.run(argv + ["fetch", *map(str, args)], env=self.env,
                              capture_output=True, timeout=timeout)

    def members(self, data):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            return {m.name: (m, tar.extractfile(m).read() if m.isfile() else None)
                    for m in tar.getmembers()}

    def test_top_entry_is_the_tag_and_no_owner_names(self):
        d = self.out()
        (d / "sub").mkdir()
        (d / "sub" / "a.txt").write_text("alpha")
        (d / "b.bin").write_bytes(bytes(range(256)) * 10)
        p = self.fetch("--tag", "t")
        self.assertEqual(p.returncode, 0, p.stderr)
        with tarfile.open(fileobj=io.BytesIO(p.stdout), mode="r:") as tar:
            first = tar.getmembers()[0]
        self.assertEqual((first.name, first.isdir()), ("t", True))
        m = self.members(p.stdout)
        self.assertEqual(sorted(m), ["t", "t/b.bin", "t/sub", "t/sub/a.txt"])
        self.assertEqual(m["t/sub/a.txt"][1], b"alpha")
        self.assertEqual(m["t/b.bin"][1], bytes(range(256)) * 10)
        for info, _ in m.values():
            self.assertEqual((info.uname, info.gname, info.uid, info.gid), ("", "", 0, 0))

    def test_symlinks_and_special_files_left_out_without_blocking(self):
        secret = self.tmp / "secret"
        secret.write_text("not yours")
        d = self.out()
        (d / "link").symlink_to(secret)
        (d / "dirlink").symlink_to(self.tmp)
        os.mkfifo(d / "fifo")
        (d / "real").write_text("ok")
        p = self.fetch("--tag", "t", timeout=15)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(sorted(self.members(p.stdout)), ["t", "t/real"])
        self.assertNotIn(b"not yours", p.stdout)
        self.assertIn(b"left out", p.stderr)

    def test_symlinked_tag_or_out_refused(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir(mode=0o700)
        (elsewhere / "f").write_text("x")
        Path(self.dir, "out").mkdir(mode=0o700)
        Path(self.dir, "out", "t").symlink_to(elsewhere)
        p = self.fetch("--tag", "t")
        self.assertEqual(p.returncode, 7, p.stderr)
        self.assertEqual(p.stdout, b"")
        os.unlink(Path(self.dir, "out", "t"))
        os.rmdir(Path(self.dir, "out"))
        Path(self.dir, "out").symlink_to(elsewhere)
        p = self.fetch("--tag", "f")
        self.assertEqual(p.returncode, 7, p.stderr)

    def test_tag_writable_by_others_refused(self):
        d = self.out()
        os.chmod(d, 0o770)
        p = self.fetch("--tag", "t")
        self.assertEqual(p.returncode, 7, p.stderr)
        self.assertIn(b"writable", p.stderr)

    def test_size_bound_refuses_before_writing(self):
        d = self.out()
        with open(d / "big", "wb") as f:
            f.truncate((1 << 20) + 1)  # sparse: one byte above 1 MiB
        p = self.fetch("--tag", "t", "--max-mib", 1)
        self.assertEqual(p.returncode, 7, p.stderr)
        self.assertEqual(p.stdout, b"", "a byte written before the refusal")
        self.assertEqual(self.fetch("--tag", "t", "--max-mib", 2).returncode, 0)
        for bad in (0, -1, 16385):
            self.assertEqual(self.fetch("--tag", "t", "--max-mib", bad).returncode, 2, bad)

    def test_entry_and_depth_bounds(self):
        d = self.out()
        for sub in ("a", "b", "c"):  # 9 entries, no folder holding more than 3
            (d / sub).mkdir()
            for f in ("x", "y"):
                (d / sub / f).write_text("x")
        p = self.fetch("--tag", "t", patched=(8, 32))
        self.assertEqual(p.returncode, 7, p.stderr)
        self.assertEqual(p.stdout, b"")
        self.assertEqual(self.fetch("--tag", "t", patched=(9, 32)).returncode, 0)
        deep = self.out("deep")
        (deep / "a" / "b" / "c").mkdir(parents=True)
        p = self.fetch("--tag", "deep", patched=(100, 2))
        self.assertEqual(p.returncode, 7, p.stderr)
        self.assertEqual(p.stdout, b"")
        self.assertEqual(self.fetch("--tag", "deep", patched=(100, 3)).returncode, 0)

    def test_bad_tags_and_json_refused(self):
        self.out()
        for bad in ("../x", "a/b", ".h", "", "x" * 65, "a b", "é"):
            p = self.fetch("--tag", bad)
            self.assertEqual(p.returncode, 2, (bad, p.stderr))
        self.assertEqual(self.fetch("--tag", "x" * 64).returncode, 7)  # valid, missing
        p = self.fetch("--tag", "t", "--json")
        self.assertEqual(p.returncode, 2)

    def test_no_lock_taken(self):
        self.out()
        fd = os.open(Path(self.dir, "lock"), os.O_RDWR)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        p = self.fetch("--tag", "t", timeout=5)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_file_that_shrinks_is_padded_to_its_header(self):
        r, w = os.pipe()
        os.write(w, b"abc")
        os.close(w)
        b = gs.Bounded(r, 8)
        got = b""
        while True:
            chunk = b.read(5)
            if not chunk:
                break
            got += chunk
        os.close(r)
        self.assertEqual(got, b"abc" + bytes(5))


class RunTag(HostCase):
    REQ = ["--holder", "j", "--purpose", "p", "--mode", "shared", "--vram", 1000,
           "--est-min", 5, "--timeout", 0]

    def test_job_gets_its_folder(self):
        job = write_exec(self.tmp / "job", '#!/bin/sh\necho "$GPU_SHARING_OUT" > '
                         '"$GPU_SHARING_OUT/where"\n')
        p = self.gs("run", "--tag", "t", "--json", *self.REQ, "--", job)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        out = Path(self.dir, "out", "t")
        self.assertEqual(json.loads(p.stdout)["out"], str(out))
        self.assertEqual((out / "where").read_text().strip(), str(out))
        self.assertEqual(out.stat().st_mode & 0o777, 0o700)
        self.assertEqual(Path(self.dir, "out").stat().st_mode & 0o777, 0o700)

    def test_refused_tag_takes_no_hold(self):
        Path(self.dir, "out").mkdir(mode=0o700)
        Path(self.dir, "out", "t").symlink_to(self.tmp)
        p = self.gs("run", "--tag", "t", *self.REQ, "--", "true")
        self.assertEqual(p.returncode, 7, p.stdout + p.stderr)
        self.assertEqual((self.holds(), self.tickets()), ({}, {}))
        p = self.gs("run", "--tag", "../t", *self.REQ, "--", "true")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertEqual(self.holds(), {})


if __name__ == "__main__":
    unittest.main()
