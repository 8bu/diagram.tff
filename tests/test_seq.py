"""Shape sequence diagrams with native HarfBuzz and compare with an independent layout.

Run `uv run -m fontc.build` first, then `uv run pytest -q`.
"""
import random
from pathlib import Path

import pytest
import uharfbuzz as hb
from fontTools.ttLib import TTFont

from fontc import seq_geometry as G
from fontc.core import CHAR
from fontc.jsdsl import call, compile_source
from fontc.seq_build import FONT
from fontc.seq_schema import (ARROWS, KINDS, MAX_DEPTH, MAX_MESSAGE, MAX_NAME, MAX_NOTE, MAX_PARTICIPANTS,
                        MAX_ROWS, MAX_TITLE, TEXT_CHARS, Diagram, Divider, End, Frame, Message, Note, Participant,
                        SequenceError, encode, parse)
from test_font import contours, shape

ROOT = Path(__file__).parent.parent
EXAMPLE = (ROOT / "examples" / "login.sequence").read_text(encoding="utf-8").strip()


@pytest.fixture(scope="module")
def font():
    tt = TTFont(FONT)
    face = hb.Face(hb.Blob.from_file_path(str(FONT)))
    return hb.Font(face), tt.getGlyphOrder(), tt["glyf"]


def text_glyphs(text, x, y, prefix="ch"):
    return [(f"{prefix}{ord(c)}", x + n * CHAR, y) for n, c in enumerate(text) if c != " "]


def centred(text, x, y):
    return text_glyphs(text, x - len(text) * CHAR // 2, y)


def reference(diagram):
    """[(glyph, x, y)] of every inked glyph, in paint order, and the advance."""
    count = len(diagram.participants)
    out, frames, message = [], [], 0
    for r, row in enumerate(diagram.rows):
        y = G.row_y(r)
        out += [(f"life{c}", 0, y) for c in range(count)]
        if isinstance(row, Frame):
            frames.append(row)
        for d, f in enumerate(frames, 1):
            last = d == len(frames)
            state = "o" if last and isinstance(row, Frame) else "s" if last and isinstance(row, Divider) else \
                "e" if last and isinstance(row, End) else "i"
            out.append((f"f{state}{d}_{int(f.wide_first)}{f.first}{f.last}{int(f.wide_last)}d", 0, y))
        match row:
            case Message(source, target, arrow, text):
                message += 1
                dashed = "d" if arrow.startswith("--") else ""
                out.append((f"msg{source}{target}_{ARROWS.index(arrow)}{dashed}", 0, y))
                if diagram.numbered:
                    out.append((f"num{message}", G.column_x(source), y + G.LINE_Y))
                if source == target:
                    out += text_glyphs(text, G.column_x(source) + G.LOOP_TEXT, y + G.LABEL_Y)
                else:
                    out += centred(text, G.middle_x(source + target), y + G.LABEL_Y)
            case Note(side, first, last, text):
                for x, width, start, end in G.note_tiles(*G.note_span(side, first, last)):
                    out.append((f"note{x}_{width}_{int(start)}{int(end)}", 0, y))
                out += centred(text, G.middle_x(G.note_half(side, first, last)), y + G.NOTE_Y)
            case Frame():
                out.append((f"tab{len(frames)}_{row.kind}_{int(row.wide_first)}{row.first}", 0, y))
                out += centred(row.text, G.middle_x(row.first + row.last), y + G.TITLE_Y)
            case Divider(text):
                out += centred(text, G.middle_x(frames[-1].first + frames[-1].last), y + G.DIVIDER_Y)
            case End():
                frames.pop()
    bottom = G.row_y(len(diagram.rows))
    for c, p in enumerate(diagram.participants):
        kind = "a" if p.actor else "p"
        y = G.ACTOR_NAME_Y if p.actor else G.NAME_Y
        under = bottom + y + (G.ACTOR_SHIFT if p.actor else G.BOTTOM_SHIFT)
        left = G.column_x(c) - len(p.name) * CHAR // 2
        out += [(f"box{kind}{c}u", 0, 0), (f"box{kind}{c}l", 0, bottom)]
        for n, ch in enumerate(p.name):
            if ch != " ":
                out += [(f"ch{ord(ch)}", left + n * CHAR, y), (f"b{ord(ch)}", left + n * CHAR, under)]
    return out, G.advance(count)


def inked(font, name, x, y):
    return [(x + x0, y + y0, x + x1, y + y1) for x0, y0, x1, y1 in contours(font[2], name)]


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def union(boxes):
    return tuple(f(v) for f, v in zip((min, min, max, max), zip(*boxes)))


def check_clear(font, shaped):
    """Read back from the outlines: no text runs into an arrow, a tab or other text,
    and everything lies inside the font's line box and the advance."""
    texts, obstacles, run = [], [], []
    for name, x, y in shaped:
        boxes = inked(font, name, x, y)
        if name.startswith(("ch", "b")) and not name.startswith("box"):
            if run and not (run[-1][0] < x <= run[-1][0] + CHAR * MAX_NAME and run[-1][1] == y):
                texts.append(union([b for _, _, bs in run for b in bs]))
                run = []
            run.append((x, y, boxes))
            continue
        if name.startswith(("msg", "tab")):
            obstacles += [(name, b) for b in boxes]
        for x0, y0, x1, y1 in boxes:
            assert 0 <= x0 and -G.DEPTH <= y0 and y1 <= G.ASCENT, (name, (x0, y0, x1, y1))
    for n, text in enumerate(texts):
        for name, box in obstacles:
            assert not overlap(text, box), (name, box, text)
        for other in texts[n + 1:]:
            assert not overlap(text, other), (text, other)


def check(font, diagram):
    text = encode(diagram)
    assert parse(text) == diagram
    shaped, width = shape(font, text)
    expected, expected_width = reference(diagram)
    assert shaped == expected, text
    assert width == expected_width
    return shaped


def people(n, actor=()):
    return tuple(Participant(f"P{c}", c in actor) for c in range(n))


def test_example(font):
    check(font, parse(EXAMPLE))


@pytest.mark.parametrize("arrow", ARROWS)
def test_every_arrow_both_ways_and_to_itself(font, arrow):
    rows = tuple(Message(a, b, arrow, "hello") for a, b in ((0, 1), (1, 0), (0, 2), (1, 1), (2, 2)))
    check_clear(font, check(font, Diagram(people(3), rows)))


def test_notes(font):
    count = MAX_PARTICIPANTS
    rows = [Note("over", a, b, "n" * MAX_NOTE) for a, b in ((0, 0), (0, 1), (2, 6), (0, count - 1))]
    rows += [Note(side, c, c, "beside it") for side in ("left", "right") for c in (0, 3, count - 1)]
    check_clear(font, check(font, Diagram(people(count), tuple(rows))))


def test_frames(font):
    rows = (Frame("loop", 0, 7, "[" + "w" * (MAX_TITLE - 2) + "]", True, True), Message(0, 1, "->>", "one"),
            Frame("alt", 1, 1, "[x]"), Message(1, 1, "->>", "me"), Divider("[else y]"), Divider(""), End(),
            Frame("par", 0, 3), Divider("[and]"), End(), End(), Frame("opt", 6, 7, "[o]", False, True), End())
    check(font, Diagram(people(8), rows, True))


def test_text_after_every_header(font):
    """Text that looks like a statement's own marks stays text."""
    nasty = ["AB->>x", "->>A:", "x-->B", "{{loop AB", "}} |: ^A", "<AB>:", "A.B=@C"]
    rows = []
    for t in nasty:
        rows += [Message(0, 1, "->", t), Message(1, 0, "-x", t), Note("over", 0, 1, t), Note("left", 0, 0, t),
                 Frame("alt", 0, 1, t), Divider(t), End()]
    check(font, Diagram((Participant("A->>B"), Participant(".=@", True)), tuple(rows[:MAX_ROWS - 5])))


def test_every_character(font):
    chars = TEXT_CHARS.replace(" ", "")
    for n in range(0, len(chars), MAX_MESSAGE):
        word = chars[n:n + MAX_MESSAGE]
        check(font, Diagram((Participant(word[:MAX_NAME]),), (Message(0, 0, "->>", word),)))


def test_longest_diagram(font):
    rows = tuple(Message(c % 8, (c + 1) % 8, "-->>", "m" * MAX_MESSAGE) for c in range(MAX_ROWS))
    diagram = Diagram(tuple(Participant("W" * MAX_NAME, c % 2 == 0) for c in range(8)), rows, True)
    check_clear(font, check(font, diagram))


def test_no_messages(font):
    check(font, Diagram((Participant("alone"),)))


def random_diagram(rng):
    count = rng.randint(1, MAX_PARTICIPANTS)
    word = lambda limit: "".join(rng.choice(TEXT_CHARS) for _ in range(rng.randint(1, limit)))
    rows, frames = [], []
    for _ in range(rng.randint(0, MAX_ROWS - MAX_DEPTH)):
        pick = rng.random()
        if pick < 0.1 and len(frames) < MAX_DEPTH:
            a, b = sorted((rng.randrange(count), rng.randrange(count)))
            frames.append(rng.choice(KINDS))
            rows.append(Frame(frames[-1], a, b, rng.choice(("", word(MAX_TITLE))), rng.random() < 0.3,
                              rng.random() < 0.3))
        elif pick < 0.15 and frames and frames[-1] in ("alt", "par"):
            rows.append(Divider(rng.choice(("", word(MAX_TITLE)))))
        elif pick < 0.22 and frames:
            frames.pop()
            rows.append(End())
        elif pick < 0.4:
            side = rng.choice(("over", "left", "right"))
            a, b = sorted((rng.randrange(count), rng.randrange(count)))
            rows.append(Note(side, a, b if side == "over" else a, word(MAX_NOTE)))
        else:
            rows.append(Message(rng.randrange(count), rng.randrange(count), rng.choice(ARROWS), word(MAX_MESSAGE)))
    rows += [End()] * len(frames)
    actors = tuple(Participant(word(MAX_NAME), rng.random() < 0.3) for _ in range(count))
    return Diagram(actors, tuple(rows), rng.random() < 0.5)


def test_random(font):
    rng = random.Random(7)
    for _ in range(300):
        check(font, random_diagram(rng))


@pytest.mark.parametrize("text", [
    "",                                          # nothing
    "=A;",                                       # no terminator
    ".",                                         # no participant
    "A->>B:x;.",                                 # no participants
    "A->>B:x;=a;.",                              # no such column
    "=a;A->>A:x;.",                              # participants not last
    "A=>A:x;=a;.",                               # no such arrow
    "A->>A:;=a;.",                               # no text
    "A->>A:" + "x" * 21 + ";=a;.",               # message too long
    "^A:" + "x" * 19 + ";=a;.",                  # note too long
    "^BA:x;=a;=b;.",                             # note backwards
    "={};.".format("x" * 17),                    # name too long
    "=a#;.",                                     # unsupported character
    "{loop AA:;=a;.",                            # not closed
    "};=a;.",                                    # nothing to close
    "{loop AA:;|:;};=a;.",                       # a loop has no divider
    "{{loop AA:;}};=a;.",                        # depth does not match
    "{loop AA:;{{opt AA:;{{{opt AA:;}}};}};};=a;.",  # too deep
    "A->>A:x;" * 41 + "=a;.",                    # too many rows
    "".join(f"={c};" for c in "abcdefghi") + ".",  # too many participants
])
def test_validator_rejects(text):
    with pytest.raises(SequenceError):
        parse(text)


# ---- the Mermaid compiler --------------------------------------------------

def compiled(*lines):
    return parse(compile_source("\n".join(("sequenceDiagram", *lines))))


def test_compile_messages_and_participants():
    diagram = compiled("autonumber", "actor U as The user", "participant S", "U->>S: hi", "S-->>U: yo: 1",
                       "S->C: a", "C-->S: b", "S-xC: c", "C--xC: d")
    assert diagram.participants == (Participant("The user", True), Participant("S"), Participant("C"))
    assert diagram.numbered
    assert [(m.source, m.target, m.arrow, m.text) for m in diagram.rows] == [
        (0, 1, "->>", "hi"), (1, 0, "-->>", "yo: 1"), (1, 2, "->", "a"), (2, 1, "-->", "b"), (1, 2, "-x", "c"),
        (2, 2, "--x", "d")]


def test_compile_notes_and_frames():
    diagram = compiled("note over B,A: n", "Note left of A: l", "Note right of B: r", "loop forever", "alt ok",
                       "A->>B: x", "else", "A->>A: y", "end", "end", "opt", "Note left of B: m", "end")
    assert diagram.rows == (
        Note("over", 0, 1, "n"), Note("left", 1, 1, "l"),
        Note("right", 0, 0, "r"), Frame("loop", 0, 1, "[forever]", wide_last=True), Frame("alt", 0, 1, "[ok]", wide_last=True),
        Message(1, 0, "->>", "x"), Divider(), Message(1, 1, "->>", "y"), End(), End(),
        Frame("opt", 0, 0, "", True), Note("left", 0, 0, "m"), End())


def test_compile_widens_frames_over_the_edges():
    spans = lambda *lines: [(f.first, f.last, f.wide_first, f.wide_last)
                            for f in compiled("participant A", "participant B", "participant C", "loop", *lines,
                                              "end").rows if isinstance(f, Frame)]
    assert spans("B->>C: x") == [(1, 2, False, False)]
    assert spans("Note left of B: x") == [(0, 1, False, False)]
    assert spans("Note left of A: x") == [(0, 0, True, False)]
    assert spans("Note right of C: x") == [(2, 2, False, True)]
    assert spans("C->>C: x") == [(2, 2, False, True)]
    assert spans("loop", "A->>B: x", "end") == [(0, 1, False, False)] * 2


@pytest.mark.parametrize("lines, at, message", [
    (["A->>B hi"], 2, "expected"),
    (["A->>B: a;b"], 2, "';'"),
    (["A->>B: #1"], 2, "'#'"),
    (["A-)B: x"], 2, "not supported"),
    (["A->>+B: x"], 2, "activation"),
    (["critical x", "end"], 2, "not supported"),
    (["A->>B: x", "autonumber"], 3, "before the first message"),
    (["else"], 2, "belongs in an alt"),
    (["loop", "else", "end"], 3, "belongs in an alt"),
    (["alt", "and", "end"], 3, "belongs in a par"),
    (["end"], 2, "no frame"),
    (["loop", "A->>B: x"], 2, "not closed"),
    (["loop", "opt", "par", "end", "end", "end"], 4, "deep"),
    (["participant A", "participant A"], 3, "already"),
    (["A->>B: " + "x" * 21], 2, "1-20"),
    (["Note over A: " + "x" * 19], 2, "1-18"),
    (["loop " + "x" * 19, "end"], 2, "1-18"),
    (["participant A as " + "x" * 17], 2, "1-16"),
    (["Note over A,A,A: x"], 2, "expected"),
    ([f"participant p{n}" for n in range(9)], 10, "at most 8"),
    (["A->>B: x"] * 41, 42, "at most 40"),
    ([], 1, "participant"),
])
def test_compiler_errors_name_the_line(lines, at, message):
    out = call("error", "\n".join(("sequenceDiagram", *lines)))
    assert out["line"] == at and message in out["error"], out


def test_same_limits_and_characters_as_the_grammar():
    for name, value in (("MAX_PARTICIPANTS", MAX_PARTICIPANTS), ("MAX_ROWS", MAX_ROWS), ("MAX_DEPTH", MAX_DEPTH),
                        ("MAX_NAME", MAX_NAME), ("MAX_MESSAGE", MAX_MESSAGE), ("MAX_NOTE", MAX_NOTE),
                        ("MAX_TITLE", MAX_TITLE)):
        assert call("limit", name) == value, name
    chars = [chr(n) for n in range(0x3000)]
    assert call("accepted", ["sequenceChar", chars]) == sorted(TEXT_CHARS)


def test_bundled_example_is_the_font_string():
    assert compile_source((ROOT / "examples" / "login-sequence.mmd").read_text(encoding="utf-8")) == EXAMPLE
