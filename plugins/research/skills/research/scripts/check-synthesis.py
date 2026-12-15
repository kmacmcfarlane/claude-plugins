#!/usr/bin/env python3
"""check-synthesis — a research run's Key learnings section, checked by shape.

The orchestrator runs it on `01-synthesis.md` once Step 9 has written it, and on a quick
run's report file before it is copied. The verifier has run by then and the orchestrator
is the synthesis's author, so the shape is checked by a script, not by a reader:

- the file has exactly one `## Key learnings` section (outside code fences);
- the `##` section right before it is the answer (`## Answer` or `## The answer`, or a
  heading that starts with either, as the report form's `## Answer with confidence` does);
- the section holds 3 to 7 top-level list items; a line straight after an item, with no
  blank line, fence or thematic break between, continues it, as does an indented line;
  fenced blocks are skipped, and a fence closes only on the same character, at least as
  long, with nothing after it;
- each item carries its grade in parentheses, one of `(established)`,
  `(well-supported)`, `(contested)` or `(uncertain)`, optionally with `, single-source`
  or `; single-source` before the closing parenthesis;
- each item says what it changes, with a `changes:` clause.

Usage:
    check-synthesis.py FILE

Output, one line per defect, then the counts and a summary:
    <path>:<line>: <rule>
    KEY LEARNINGS: <n> items, <n> graded, <n> with a change
    CHECK: <n> defects
Rules: `missing-section`, `duplicate-section`, `misplaced`, `count <n>`, `ungraded`,
`no-change`. Line 0 means the whole file.

Exit: 0 clean, 1 any defect, 2 usage (file missing or unreadable).
A caller treats any exit other than 0 or 1, or output with no CHECK line, as an unchecked
synthesis.

Stdout never carries the file's text: positions, rule names and counts only, as
check-sheet.py does, since a synthesis is written from fetched sources.

Stdlib only.
"""
import re
import sys

SECTION = "Key learnings"
MIN_ITEMS, MAX_ITEMS = 3, 7
GRADES = ("established", "well-supported", "contested", "uncertain")
GRADE = re.compile(r"\((?:" + "|".join(GRADES) + r")(?:[,;] single-source)?\)")
CHANGE = re.compile(r"(?i)\bchanges:")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
ITEM = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
CLOSE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*$")
BREAK = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
ANSWER = re.compile(r"(?i)(?:the\s+)?answer\b")


def fenced_lines(lines):
    """One flag per line: True for a fence line or a line inside a fence. A fence closes
    only on a line of the same character, at least as long, with nothing after it."""
    flags, opener = [], None
    for line in lines:
        if opener is None:
            m = FENCE.match(line)
            if m:
                opener = m.group(1)
            flags.append(bool(m))
        else:
            m = CLOSE.match(line)
            if m and m.group(1)[0] == opener[0] and len(m.group(1)) >= len(opener):
                opener = None
            flags.append(True)
    return flags


def check(path):
    """Return (defects, counts). defects: list of (line, rule). Raises OSError/ValueError."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    fenced = fenced_lines(lines)

    headings = []  # (index, level, text), fences skipped
    for i, line in enumerate(lines):
        if fenced[i]:
            continue
        h = HEADING.match(line)
        if h:
            headings.append((i, len(h.group(1)), h.group(2)))

    defects = []
    hits = [k for k, (_, lvl, txt) in enumerate(headings)
            if lvl == 2 and txt.strip().lower() == SECTION.lower()]
    if not hits:
        return [(0, "missing-section " + SECTION)], (0, 0, 0)
    for k in hits[1:]:
        defects.append((headings[k][0] + 1, "duplicate-section " + SECTION))

    k = hits[0]
    start = headings[k][0]
    prev = [t for (_, lvl, t) in headings[:k] if lvl == 2]
    if not prev or not ANSWER.match(prev[-1].strip()):
        defects.append((start + 1, "misplaced"))
    end = next((i for (i, lvl, _) in headings[k + 1:] if lvl <= 2), len(lines))

    items = []  # [first line index, text]
    open_item = False  # the last item runs on: no blank, fence or break since it
    for i in range(start + 1, end):
        line = lines[i]
        if fenced[i]:
            open_item = False
            continue
        if not line.strip() or BREAK.match(line):
            open_item = False
            continue
        if ITEM.match(line):
            items.append([i, line])
            open_item = True
        elif items and (open_item or line[:1] in (" ", "\t")):
            items[-1][1] += " " + line.strip()
            open_item = True
    if not MIN_ITEMS <= len(items) <= MAX_ITEMS:
        defects.append((start + 1, f"count {len(items)}"))
    graded = changed = 0
    for i, body in items:
        if GRADE.search(body):
            graded += 1
        else:
            defects.append((i + 1, "ungraded"))
        if CHANGE.search(body):
            changed += 1
        else:
            defects.append((i + 1, "no-change"))
    return sorted(defects), (len(items), graded, changed)


def main(argv):
    if len(argv) != 2 or argv[1].startswith("-"):
        print("usage: check-synthesis.py FILE", file=sys.stderr)
        return 2
    path = argv[1]
    try:
        defects, (n, graded, changed) = check(path)
    except (OSError, UnicodeDecodeError) as e:
        print(f"check-synthesis: cannot read {path}: {type(e).__name__}", file=sys.stderr)
        return 2
    for line, rule in defects:
        print(f"{path}:{line}: {rule}")
    print(f"KEY LEARNINGS: {n} items, {graded} graded, {changed} with a change")
    print(f"CHECK: {len(defects)} defects")
    return 1 if defects else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
