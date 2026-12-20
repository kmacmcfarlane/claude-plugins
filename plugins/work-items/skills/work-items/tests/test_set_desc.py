"""`wi set <id> desc` (133b): replace an item's description, the body text
before its first `## ` heading, from stdin (`-`) or inline. Every byte from
the first heading on stays as it was; the front matter is rewritten as every
`set` writes it (values unchanged, `updated` today: byte for byte here, where
wi wrote it). Refused with exit 1 and the file unchanged: an empty
description, `—` or `--clear`, a line starting `## `, a fence the
description opens and does not close, a decision-record line of any kind
(RECORDS below, a sample per kind), a secret. Refused with exit 3: an old
description holding a fenced `## ` line or a decision-record line. The
write goes through `save_item` (atomic_write) under the store's Lock, and `ls --json`'s summary is the new first paragraph.

Each check here was proved against a mutant of wi.py (the mutant named in
the test's docstring makes it fail). Temporary stores only.

Standard library only. Run from plugins/work-items/skills/work-items:

    python3 -m unittest discover -s tests -q
"""
import contextlib
import fcntl
import io
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_wi  # noqa: E402
from test_wi import WI, WiTestCase, _clean_env, run, wi  # noqa: E402

IID = "thing-1111"
FRONT = (f"---\nid: {IID}\ntitle: Thing\ntype: task\nstatus: todo\n"
         "priority: 2\ncreated: 2026-08-01\nupdated: 2026-08-01\n---\n")
# hand-edited spacing and unheaded trailing text: a re-render would change it
REST = ("## Handoff\n- doing: —\n- next: x\n- blocked: —\n- learned: —\n"
        "\n\n\n## Notes\n- 2026-08-01 first\n   trailing  \n\nloose text\n")

# Sample lines for each decision-record kind (format.md § Decision line
# kinds, its Decision-record lines bullet): {kind label in wi's message: [(sample, the reader pattern it is
# a record for)]}. Each sample carries the marker zzqq, or (the group
# member) a group id starting g-2026, which no refusal may quote.
MARK = "zzqq"
RECORDS = {
    "decision": [("decision 99: zzqq?", "DECISION_RE"),
                 ("  decision 99: zzqq?", "_STRAY_DECISION_RE"),
                 ("- decision 99: zzqq?", "_STRAY_DECISION_RE"),
                 ("- 2026-08-01 decision 99: zzqq?", "_STRAY_DECISION_RE")],
    "answer": [("answer 99: zzqq", "ANSWER_RE")],
    "raised": [("  raised: 2026-08-01T00:00:00Z zzqq", "RAISED_RE")],
    "card": [("  card: zzqq", "_CARD_OPEN_RE"),
             ("  card: cards/x-1111/7/2026-08-01T00-00-00Z.card1.json rev "
              "2026-08-01T00:00:00Z · decision-card/5", "CARD_RE")],
    "shown": [("shown 99: 2026-08-01T00:00Z zzqq", "SHOWN_RE")],
    "seen": [("seen 99: 2026-08-01T00:00Z zzqq", "SEEN_RE")],
    "group or depends": [
        ("group g-2026-abc: zzqq", "GROUP_ENTITY_RE"),
        ("group 99: g-2026-abc", "GROUP_MEMBER_RE"),
        ("depends 99: none — zzqq", "DEPENDS_RE"),
        ("group 99: zzqq not an id", "LINK_CANDIDATE_RE")],
}


def run_in(args, root, stdin):
    env = dict(_clean_env(), WORK_ITEMS_ROOT=str(root),
               WORK_ITEMS_OWNER="tester@local")
    return subprocess.run([sys.executable, str(WI)] + args, env=env,
                          input=stdin, capture_output=True, text=True)


class SetDescCase(WiTestCase):

    def raw(self, body, front=FRONT, eol="\n"):
        path = self.root / "items" / f"{IID}.md"
        path.write_bytes((front + body).replace("\n", eol).encode())
        return path

    def front_and_rest(self, data, eol=b"\n"):
        """(front matter with its updated line blanked, bytes from the
        first `## ` heading on)."""
        end = data.index(eol + b"---" + eol, 3) + len(eol + b"---" + eol)
        front = b"\n".join(b"updated: X" if ln.startswith(b"updated:") else ln
                           for ln in data[:end].split(b"\n"))
        return front, data[data.index(b"## "):]

    def assert_unchanged(self, path, before, r):
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(path.read_bytes(), before)


class TestReplace(SetDescCase):

    def test_stdin_replaces_only_the_description(self):
        """Everything from the first heading byte-identical, and the
        wi-written front matter too but `updated`. Mutant: the body rebuilt with emit_body from the
        parsed sections."""
        path = self.raw("\nOld desc.\n\nOld para two.\n\n" + REST)
        before = path.read_bytes()
        r = run_in(["set", IID, "desc", "-"], self.root,
                   "New para one\nline two\n\nNew para two\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.strip(), f"set {IID} desc")
        after = path.read_bytes()
        self.assertEqual(self.front_and_rest(after), self.front_and_rest(before))
        self.assertEqual(after, before.replace(
            b"\nOld desc.\n\nOld para two.\n\n",
            b"\nNew para one\nline two\n\nNew para two\n\n").replace(
            b"updated: 2026-08-01", b"updated: " + wi.today().encode()))

    def test_dash_reads_stdin(self):
        """Mutant: `-` taken as the literal text."""
        path = self.raw("\nOld.\n\n" + REST)
        r = run_in(["set", IID, "desc", "-"], self.root, "From stdin.\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(b"\nFrom stdin.\n\n## Handoff", path.read_bytes())

    def test_inline_text_multiline_and_stripped(self):
        """Inline text, a line break included, stripped as `add --desc -`
        strips. Mutants: the desc branch after the one-line check; the
        strip removed."""
        path = self.raw("\nOld.\n\n" + REST)
        self.wi_ok(["set", IID, "desc", "\n\n  Inline one\nInline two  \n\n"])
        self.assertIn(b"---\n\nInline one\nInline two\n\n## Handoff",
                      path.read_bytes())

    def test_updated_date_is_touched(self):
        """Mutant: item.touch() dropped."""
        self.raw("\nOld.\n\n" + REST)
        self.wi_ok(["set", IID, "desc", "New."])
        shown = json.loads(self.wi_ok(["show", IID, "--json"]))
        self.assertEqual(shown["updated"], wi.today())

    def test_ls_json_summary_is_the_new_first_paragraph(self):
        """Mutant: set_desc leaves the body as it was."""
        self.raw("\nOld summary.\n\n" + REST)
        self.wi_ok(["set", IID, "desc", "Fresh first\nparagraph.\n\nSecond."])
        rows = json.loads(self.wi_ok(["ls", "--json"]))
        self.assertEqual([r["summary"] for r in rows if r["id"] == IID],
                         ["Fresh first paragraph."])

    def test_crlf_item_keeps_crlf(self):
        """Mutant: the new text written with `\\n` whatever the item's
        line ending."""
        path = self.raw("\nOld.\n\n" + REST, eol="\r\n")
        before = path.read_bytes()
        r = run_in(["set", IID, "desc", "-"], self.root, "One\r\nTwo\r\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        after = path.read_bytes()
        self.assertEqual(self.front_and_rest(after, b"\r\n"),
                         self.front_and_rest(before, b"\r\n"))
        self.assertIn(b"---\r\n\r\nOne\r\nTwo\r\n\r\n## Handoff", after)
        self.assertNotIn(b"\n", after.replace(b"\r\n", b""))

    def test_body_with_no_section_is_the_description(self):
        """No heading: the whole body is the description, no blank line
        after it. Mutant: the blank line before the first heading always
        added."""
        path = self.raw("\nOld only.\n")
        self.wi_ok(["set", IID, "desc", "New only."])
        self.assertTrue(path.read_bytes().endswith(b"---\n\nNew only.\n"))

    def test_new_description_may_hold_a_closed_fence(self):
        path = self.raw("\nOld.\n\n" + REST)
        self.wi_ok(["set", IID, "desc", "Run:\n```\nmake test\n```"])
        self.assertIn(b"\nRun:\n```\nmake test\n```\n\n## Handoff",
                      path.read_bytes())


    def test_inline_crlf_and_lone_cr_normalised(self):
        """Inline CRLF and a lone CR become the item's own line ending, and
        a lone CR cannot hide a `## ` line. Mutant: CR not normalised."""
        path = self.raw("\nOld.\n\n" + REST)
        self.wi_ok(["set", IID, "desc", "One\r\nTwo\rThree"])
        data = path.read_bytes()
        self.assertIn(b"---\n\nOne\nTwo\nThree\n\n## Handoff", data)
        self.assertNotIn(b"\r", data)
        before = data
        r = run(["set", IID, "desc", "ok\r## Notes"], self.root)
        self.assert_unchanged(path, before, r)

    def test_archived_item_is_replaced(self):
        """An archived item is found and written in place. Mutant: the
        archive not loaded."""
        front = FRONT.replace("status: todo", "status: done").replace(
            "updated: 2026-08-01\n", "updated: 2026-08-01\nclosed: 2026-08-02\n")
        live = self.raw("\nOld.\n\n" + REST, front=front)
        path = self.root / "archive" / "2026" / live.name
        path.parent.mkdir(parents=True)
        live.rename(path)
        self.wi_ok(["set", IID, "desc", "Archived new."])
        self.assertIn(b"---\n\nArchived new.\n\n## Handoff", path.read_bytes())
        self.assertFalse(live.exists())


class TestRefusals(SetDescCase):

    def test_empty_refused(self):
        """Empty, blank, and empty stdin: exit 1, file unchanged. Mutant:
        the empty check removed."""
        path = self.raw("\nOld.\n\n" + REST)
        before = path.read_bytes()
        for text in ("", "   \n\t\n"):
            with self.subTest(text=text):
                r = run(["set", IID, "desc", text], self.root)
                self.assert_unchanged(path, before, r)
                self.assertIn("desc must not be empty", r.stderr)
                r = run_in(["set", IID, "desc", "-"], self.root, text)
                self.assert_unchanged(path, before, r)

    def test_a_line_starting_hash_hash_space_refused(self):
        """On any line, inside a fence too, by stdin or inline. Mutants:
        the heading check removed; only the first line checked."""
        path = self.raw("\nOld.\n\n" + REST)
        before = path.read_bytes()
        for text in ("## Handoff", "ok\n## Notes\nmore", "```\n## x\n```",
                     "ok\r\n## Notes"):
            with self.subTest(text=text):
                r = run(["set", IID, "desc", text], self.root)
                self.assert_unchanged(path, before, r)
                self.assertIn("starts with '## '", r.stderr)
                r = run_in(["set", IID, "desc", "-"], self.root, text)
                self.assert_unchanged(path, before, r)

    def test_unclosed_fence_refused(self):
        """A fence the description opens and does not close could pair with
        one below and hide the Handoff heading. Mutant: the fence check
        removed."""
        path = self.raw("\nOld.\n\n" + REST + "\n```\ncode\n```\n")
        before = path.read_bytes()
        for text in ("x\n```\ncode", "~~~~\ny\n~~~"):
            with self.subTest(text=text):
                r = run(["set", IID, "desc", text], self.root)
                self.assert_unchanged(path, before, r)
                self.assertIn("opens a fence", r.stderr)

    def test_clear_tokens_refused(self):
        """`—` and `--clear` clear other fields, never the description.
        Mutant: the clear-token check removed."""
        path = self.raw("\nOld.\n\n" + REST)
        before = path.read_bytes()
        for text in ("—", " — ", "--clear"):
            with self.subTest(text=text):
                r = run_in(["set", IID, "desc", "-"], self.root, text)
                self.assert_unchanged(path, before, r)
                self.assertIn("use real text", r.stderr)
        r = run(["set", IID, "desc", "--", "--clear"], self.root)
        self.assert_unchanged(path, before, r)

    def test_secret_refused_unquoted(self):
        """A line lint would flag as a secret: exit 1, the value never on
        stderr. Mutant: the secret scan removed."""
        path = self.raw("\nOld.\n\n" + REST)
        before = path.read_bytes()
        fake = test_wi.TestLint.ASSIGN_FAKE
        for text in ("ok\n" + fake, "-----BEGIN RSA PRIVATE KEY-----"):
            with self.subTest(text=text):
                r = run_in(["set", IID, "desc", "-"], self.root, text)
                self.assert_unchanged(path, before, r)
                self.assertIn("desc line", r.stderr)
                self.assertNotIn(fake.split("=", 1)[1], r.stderr)

    def test_record_samples_are_what_the_readers_read(self):
        """Each sample matches the reader pattern it stands for, so a
        refusal below is of a real record line."""
        for kind, samples in RECORDS.items():
            for line, name in samples:
                with self.subTest(line=line):
                    self.assertTrue(getattr(wi, name).match(line), name)

    @staticmethod
    def unsampled(table):
        """The patterns the `wi parses` cells of the Decision line kinds
        `table` name that have no sample in RECORDS, and all it names."""
        named = set()
        for row in table.splitlines():
            cells = row.split(" | ")
            if row.startswith("| ") and len(cells) > 4:
                named.update(re.findall(r"`(_?[A-Z][A-Z0-9_]*_RE)`", cells[4]))
        sampled = {name for samples in RECORDS.values() for _, name in samples}
        return named - sampled, named

    def test_every_parsed_kind_in_format_md_has_a_sample(self):
        """Every pattern the format reference's Decision line kinds table
        says wi parses has a sample here, so a kind added to the table
        without a check fails. Mutant: the SEEN_RE sample removed."""
        text = (Path(wi.__file__).resolve().parent.parent / "references"
                / "format.md").read_text(encoding="utf-8")
        table = text[text.index("## Decision line kinds"):]
        table = table[:table.index("\n- **")]
        missing, named = self.unsampled(table)
        self.assertGreaterEqual(len(named), 9, named)
        self.assertEqual(missing, set())

    def test_a_new_row_without_a_sample_fails_the_parity(self):
        """A row naming a pattern with a digit or a leading underscore, and
        no sample, is caught. Mutant: the capture back to `[A-Z_]+_RE`."""
        rows = ("| wake | `wake N:` | 0 | the caller | `WAKE2_RE` | landed |\n"
                "| x | `x:` | 0 | the caller | `_X9_RE` | landed |\n"
                "| seen | `seen N:` | 0 | it | `SEEN_RE` | landed |\n")
        missing, named = self.unsampled(rows)
        self.assertEqual(named, {"WAKE2_RE", "_X9_RE", "SEEN_RE"})
        self.assertEqual(missing, {"WAKE2_RE", "_X9_RE"})

    def test_each_record_kind_refused_in_new_text_unquoted(self):
        """Every kind, inline and by stdin: exit 1, the file unchanged, the
        kind named and the text never quoted. Mutants: each kind dropped
        from _record_line_kinds; record_lines not called in _desc_arg."""
        path = self.raw("\nOld.\n\n" + REST)
        before = path.read_bytes()
        for kind, samples in RECORDS.items():
            for line, _ in samples:
                with self.subTest(line=line):
                    r = run(["set", IID, "desc", "ok\n" + line], self.root)
                    self.assert_unchanged(path, before, r)
                    self.assertIn(f"desc line 2 is a decision-record line "
                                  f"({kind})", r.stderr)
                    self.assertNotIn(MARK, r.stderr)
                    self.assertNotIn("g-2026", r.stderr)
                    self.assertNotIn(line.strip(), r.stderr)
                    # after a first line, so the strip keeps any indent
                    r = run_in(["set", IID, "desc", "-"], self.root,
                               "ok\n" + line + "\n")
                    self.assert_unchanged(path, before, r)

    def test_each_record_kind_fenced_in_new_text_is_description(self):
        """Inside a closed fence a record line is text, as every reader
        reads it. Mutant: record_lines ignores the fenced set."""
        path = self.raw("\nOld.\n\n" + REST)
        for kind, samples in RECORDS.items():
            for line, _ in samples:
                with self.subTest(line=line):
                    self.wi_ok(["set", IID, "desc", f"Ex:\n```\n{line}\n```"])
                    self.assertIn(f"```\n{line}\n```\n\n## Handoff".encode(),
                                  path.read_bytes())

    def test_prose_naming_a_record_is_description(self):
        self.raw("\nOld.\n\n" + REST)
        self.wi_ok(["set", IID, "desc", "See decision 5: settled; the "
                    "answer 5: line is in Notes."])

    def test_each_record_kind_in_old_description_refused(self):
        """Every kind in the old description: exit 3, the file unchanged,
        a hand edit named. Mutants: each kind dropped from
        _record_line_kinds; the record guard removed from set_desc."""
        for kind, samples in RECORDS.items():
            for line, _ in samples:
                with self.subTest(line=line):
                    path = self.raw("\nOld.\n" + line + "\n\n" + REST)
                    before = path.read_bytes()
                    r = run(["set", IID, "desc", "New."], self.root)
                    self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
                    self.assertIn(f"decision-record line ({kind}, line 3",
                                  r.stderr)
                    self.assertIn("replace the description by hand", r.stderr)
                    self.assertEqual(path.read_bytes(), before)

    def test_each_record_kind_fenced_in_old_description_is_replaced(self):
        """A record line inside a closed fence in the old description is
        text and is replaced. Mutant: set_desc's guard ignores fences."""
        for kind, samples in RECORDS.items():
            for line, _ in samples:
                with self.subTest(line=line):
                    path = self.raw(f"\nOld.\n```\n{line}\n```\n\n" + REST)
                    self.wi_ok(["set", IID, "desc", "New."])
                    self.assertNotIn(line.encode(), path.read_bytes())

    def test_record_after_the_first_heading_is_kept(self):
        """Records in Notes are not the description: the replace goes
        ahead and keeps them. Mutant: the guard reads the whole body."""
        path = self.raw("\nOld.\n\n" + REST + "decision 7: which?\n"
                        "answer 7: this\n")
        self.wi_ok(["set", IID, "desc", "New."])
        self.assertTrue(path.read_bytes().endswith(
            b"decision 7: which?\nanswer 7: this\n"))

    def test_old_description_with_a_fenced_hash_line_refused(self):
        """An unclosed fence in the old description that pairs with one in a
        later section hides the headings between; replacing the description
        would drop them. A closed example holding a `## ` line cannot be
        told from it, so it is refused too. Exit 3, file unchanged. Mutant:
        the fenced-heading guard removed."""
        for body in ("\nOld.\n```\n\n" + REST + "```\n",
                     "\nOld.\n\n```\n## example\n```\n\n" + REST):
            with self.subTest(body=body):
                path = self.raw(body)
                before = path.read_bytes()
                r = run(["set", IID, "desc", "New."], self.root)
                self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
                self.assertIn("fenced code block", r.stderr)
                self.assertIn("replace the description by hand", r.stderr)
                self.assertEqual(path.read_bytes(), before)

    def test_unknown_id_writes_nothing(self):
        path = self.raw("\nOld.\n\n" + REST)
        before = path.read_bytes()
        r = run(["set", "nope-0000", "desc", "New."], self.root)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(path.read_bytes(), before)


class TestWritePath(SetDescCase):

    def test_held_lock_exits_4_and_writes_nothing(self):
        """Mutant: the write taken outside Lock."""
        path = self.raw("\nOld.\n\n" + REST)
        before = path.read_bytes()
        err = io.StringIO()
        with open(self.root / ".lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with mock.patch.object(wi.Lock.__init__, "__defaults__", (0.2,)), \
                    contextlib.redirect_stderr(err):
                code = wi.main(["--root", str(self.root), "set", IID, "desc",
                                "New."])
        self.assertEqual(code, 4)
        self.assertIn("lock timeout", err.getvalue())
        self.assertEqual(path.read_bytes(), before)

    def test_written_by_atomic_write(self):
        """Mutant: the file written with a plain write_text."""
        path = self.raw("\nOld.\n\n" + REST)
        real = wi.atomic_write
        with mock.patch.object(wi, "atomic_write", side_effect=real) as aw, \
                contextlib.redirect_stdout(io.StringIO()):
            code = wi.main(["--root", str(self.root), "set", IID, "desc",
                            "New."])
        self.assertEqual(code, 0)
        self.assertEqual([c.args[0] for c in aw.call_args_list], [path])
        self.assertIn(b"\nNew.\n\n## Handoff", path.read_bytes())


if __name__ == "__main__":
    unittest.main()
