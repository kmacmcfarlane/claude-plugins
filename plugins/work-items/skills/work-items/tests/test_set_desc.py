"""`wi set <id> desc` (133b): replace an item's description, the body text
before its first `## ` heading, from stdin (`-`) or inline. Every byte from
the first heading on stays as it was; the front matter is rewritten as every
`set` writes it (values unchanged, `updated` today: byte for byte here, where
wi wrote it). Refused with exit 1 and the file unchanged: an empty
description, `—` or `--clear`, a line starting `## `, a fence the
description opens and does not close, a decision record line, a secret.
Refused with exit 3: an old description holding a fenced `## ` line or a
decision record. The write goes through `save_item` (atomic_write) under
the store's Lock, and `ls --json`'s summary is the new first paragraph.

Each check here was proved against a mutant of wi.py (the mutant named in
the test's docstring makes it fail). Temporary stores only.

Standard library only. Run from plugins/work-items/skills/work-items:

    python3 -m unittest discover -s tests -q
"""
import contextlib
import fcntl
import io
import json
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

    def test_decision_line_refused_unquoted(self):
        """A line opening `decision N:` (column 0, indented or fenced) is
        refused and its text never quoted. Mutant: the decision check
        removed."""
        path = self.raw("\nOld.\n\n" + REST)
        before = path.read_bytes()
        for text in ("decision 99: zzqq?", "ok\n  decision 99: zzqq?",
                     "```\ndecision 99: zzqq?\n```"):
            with self.subTest(text=text):
                r = run(["set", IID, "desc", text], self.root)
                self.assert_unchanged(path, before, r)
                self.assertIn("opens `decision N:`", r.stderr)
                self.assertNotIn("zzqq", r.stderr)
        # prose naming a decision mid-line is description
        self.wi_ok(["set", IID, "desc", "See decision 5: settled."])

    def test_answer_line_refused_unquoted(self):
        """An unfenced column-0 `answer N:` line is refused, unquoted; fenced
        or mid-line it is text. Mutant: the answer check removed."""
        path = self.raw("\nOld.\n\n" + REST)
        before = path.read_bytes()
        r = run(["set", IID, "desc", "ok\nanswer 99: zzqq"], self.root)
        self.assert_unchanged(path, before, r)
        self.assertIn("opens `answer N:`", r.stderr)
        self.assertNotIn("zzqq", r.stderr)
        self.wi_ok(["set", IID, "desc", "```\nanswer 9: x\n```"])

    def test_answer_check_honours_fences(self):
        """Mutant: the answer check ignores fences."""
        path = self.raw("\nOld.\n\n" + REST)
        self.wi_ok(["set", IID, "desc", "Ex:\n```\nanswer 9: x\n```"])
        self.assertIn(b"```\nanswer 9: x\n```", path.read_bytes())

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

    def test_old_description_holding_a_decision_record_refused(self):
        """An unfenced column-0 `decision N:` or `answer N:` line, or an
        unfenced indented `card:` line, in the old description: exit 3,
        file unchanged, a hand edit named. Mutants: each of the three
        matches dropped from set_desc's record guard."""
        for name, old in (("decision", "decision 7: which?\n"),
                          ("answer", "answer 7: this one\n"),
                          ("card", "  card: cards/x/7/a.json\n")):
            with self.subTest(name=name):
                path = self.raw("\nOld.\n" + old + "\n" + REST)
                before = path.read_bytes()
                r = run(["set", IID, "desc", "New."], self.root)
                self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
                self.assertIn("decision record", r.stderr)
                self.assertIn("replace the description by hand", r.stderr)
                self.assertEqual(path.read_bytes(), before)

    def test_old_description_fenced_record_is_text(self):
        """A record line inside a closed fence is description text and is
        replaced. Mutant: the record guard ignores fences."""
        path = self.raw("\nOld.\n```\ndecision 7: x\nanswer 7: y\n"
                        "  card: z\n```\n\n" + REST)
        self.wi_ok(["set", IID, "desc", "New."])
        self.assertNotIn(b"decision 7", path.read_bytes())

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
