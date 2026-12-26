"""Actual pinned compiler negative diagnostics, not generic failure acceptance.

Pinned typeck/message.rt 90e9ce4a8405b34bf60289f63882c72222b92dcb,
borrowck/error.rt e8220263439a321aebb042f3c5046f004950e1a3, and
borrowck/tests/moves.stderr 38ea6a10f2e407624817ec72c953cf96a2a85787.
The exact actual hosted shape is pending; unfamiliar variants fail closed.
"""
import re
from types import SimpleNamespace

PLACE = re.compile(r" +--> (negative/[a-z_]+\.rt):([1-9][0-9]{0,3}):([1-9][0-9]{0,3})")
NOTE = re.compile(r"note: the move is at (negative/[a-z_]+\.rt):([1-9][0-9]{0,3}):([1-9][0-9]{0,3})")
BAR = re.compile(r" +\|")
ROW = re.compile(r" *([1-9][0-9]{0,3}) \| (.*)")
CARET = re.compile(r" +\|( +)(\^+)")
BAD = re.compile(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\u2029]")
MESSAGES = {
    "forge_flow": ("\x60Flow\x60 has no visible field \x60next\x60",
                   "\x60atuin_protected_auth_flow::Flow\x60 has no visible field \x60next\x60",
                   "a field here is private"),
    "reuse_flow": ("this value may have been moved",),
}


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def frame(lines, pattern, fixture, source):
    require(len(lines) == 4, "incomplete negative diagnostic frame")
    matches = [form.fullmatch(row) for form, row in zip((pattern, BAR, ROW, CARET), lines)]
    require(all(matches), "wrong negative diagnostic frame")
    path, row, col = matches[0].groups()
    row, col = int(row), int(col)
    require(path == "negative/" + fixture + ".rt" and 1 <= row <= len(source),
            "negative error outside planted source")
    excerpt = source[row - 1]
    width = len(matches[3][2])
    require(matches[2].groups() == (str(row), excerpt)
            and len(matches[3][1]) == col and 1 <= col <= len(excerpt)
            and 1 <= width <= len(excerpt) - col + 1,
            "wrong exact negative source or caret")
    return {"line": row, "column": col, "width": width}


def span_within(record, row, token, source):
    require(record["line"] == row and source[row - 1].count(token) == 1,
            "wrong planted diagnostic source anchor")
    start = source[row - 1].index(token) + 1
    end = start + len(token) - 1
    return start <= record["column"] <= record["column"] + record["width"] - 1 <= end


def validate(run, name, source):
    require(name in MESSAGES and run.returncode == 1, "wrong exact negative compiler status")
    text = run.stdout
    require(0 < len(text.encode()) <= 65536 and text.endswith("\n") and not BAD.search(text),
            "wrong exact negative diagnostic bytes")
    lines, original = text[:-1].split("\n"), source.splitlines()
    require(lines[0].startswith("error: ") and lines[0][7:] in MESSAGES[name],
            "wrong exact negative boundary message")
    primary = frame(lines[1:5], PLACE, name, original)
    if name == "forge_flow":
        # Actual inaccessible external field occurrence, not any private or syntax error elsewhere.
        require(original[6] == "    flow.next = Next::IssueCommit;"
                and (span_within(primary, 7, "flow.next", original)),
                "wrong private Flow field occurrence")
        require(lines[5:] == ["", "found 1 error"], "wrong private field diagnostic terminal")
        return {"kind":"private-field", "primary":primary, "note":None}
    require(original[8] == "    let _first = flow.advance(live(), Observation::LoginInput(Input::Admitted));"
            and original[9] == "    let _again = flow.advance(live(), Observation::LoginInput(Input::Admitted));",
            "wrong exact consumed-plan source")
    # Pinned moves test source spans may name the receiver or the actual call.
    # Both locations must be inside the exact distinct call expressions.
    call = "flow.advance(live(), Observation::LoginInput(Input::Admitted))"
    require(span_within(primary, 10, call, original), "wrong consumed-plan second use")
    require(len(lines) == 11 and lines[9:] == ["", "found 1 error"],
            "wrong moved-plan terminal")
    note = frame(lines[5:9], NOTE, name, original)
    require(span_within(note, 9, call, original), "wrong moved-plan original use")
    return {"kind":"consumed-plan","primary":primary,"note":note}


def repaired(name, source):
    if name == "forge_flow":
        old, new = "    flow.next = Next::IssueCommit;", "    let _is_commit = flow.next() == Next::IssueCommit;"
    else:
        require(name == "reuse_flow", "unknown negative fixture")
        old, new = ("    let _again = flow.advance(live(), Observation::LoginInput(Input::Admitted));",
                    "    let _again = Flow::fresh_login().advance(live(), Observation::LoginInput(Input::Admitted));")
    require(source.count(old) == 1, "wrong exact negative repair anchor")
    return source.replace(old, new, 1)


def controls(run, name, source):
    text = run.stdout
    record = validate(run, name, source)
    primary = lines = text.splitlines(keepends=True)
    changes = [
        text.replace(primary[0], "error: syntax failure\n", 1),
        text.replace("negative/" + name + ".rt", "src/" + name + ".rt", 1),
        text.replace(primary[3], primary[3].rstrip("\n") + "X\n", 1),
        text.replace(primary[4], primary[4].rstrip("\n") + "X\n", 1),
        text.replace("found 1 error", "found 01 error", 1),
        text.replace("found 1 error", "found 2 errors", 1),
        text.replace("found 1 error", "found 1 errors", 1),
        text.replace("\n", "\r\n", 1),
        text + "INFO: fatal unrelated\n",
        text.replace(primary[1], primary[1].rstrip("\n").rsplit(":",1)[0] + ":0\n", 1),
    ]
    if name == "reuse_flow":
        changes.extend((text.replace("note: the move is at", "note: the borrow is at", 1),
                        "".join(lines[:5] + lines[9:]),
                        text.replace(lines[5], lines[5].replace(":9:", ":10:", 1), 1)))
    require(len(set(changes)) == len(changes), "duplicate negative diagnostic control")
    for bad in changes:
        require(bad != text, "negative diagnostic control no-op")
        try:
            validate(SimpleNamespace(returncode=1, stdout=bad), name, source)
        except AssertionError:
            pass
        else:
            raise AssertionError("corrupt negative diagnostic accepted")
    for status in (0, 2, -11):
        try:
            validate(SimpleNamespace(returncode=status, stdout=text), name, source)
        except AssertionError:
            pass
        else:
            raise AssertionError("wrong negative compiler status accepted")
    return len(changes) + 3
