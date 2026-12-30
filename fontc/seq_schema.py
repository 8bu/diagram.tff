"""The bounded sequence diagram grammar: limits, parser/validator and encoder.

    #;A->>B:Hello;^AB:both;{alt AB:[ok];B-->>A:yes;|:[else];B-xA:no;};=Alice;@Bob;.

Every statement ends with `;`, and `.` ends the string. One statement is one row,
in this order; the participants come after the rows.

- `A->>B:text` a message from the participant A to B, with the arrow `->` `-->`
  `->>` `-->>` `-x` or `--x`. `A->>A:text` is a message to itself.
- `^A:text` `^AB:text` a note over one or two lifelines, `<A:text` left of one,
  `>A:text` right of one.
- `{loop AC:text` opens a frame (`loop`, `alt`, `opt`, `par`) over the columns A
  to C. `<` before the span or `>` after it widens that side, for what stands
  beside the outer lifeline. `|:text` divides an `alt` or a `par`, `}` closes.
  A frame inside another doubles these marks: `{{` `||` `}}`.
- `=Name` is a participant and `@Name` an actor, lettered A to H in this order.
- `#`, first of all, numbers the messages.

A text holds any printable ASCII character but `;` and `#`, and Vietnamese
letters. The font does not check any of this: validate before shaping.
"""
import re
import string
from dataclasses import dataclass

from .schema import VIETNAMESE

LETTERS = "ABCDEFGH"
MAX_PARTICIPANTS = len(LETTERS)
MAX_ROWS = 40
MAX_DEPTH = 2             # frames inside frames
MAX_NAME = 16
MAX_MESSAGE = 20
MAX_NOTE = 18
MAX_TITLE = 20            # a frame's condition, brackets included
ARROWS = ("->", "-->", "->>", "-->>", "-x", "--x")
KINDS = ("loop", "alt", "opt", "par")
SIDES = {"over": "^", "left": "<", "right": ">"}
TEXT_CHARS = "".join(c for c in string.ascii_letters + string.digits + " " + string.punctuation
                     if c not in ";#") + VIETNAMESE


@dataclass(frozen=True)
class Participant:
    name: str
    actor: bool = False


@dataclass(frozen=True)
class Message:
    source: int
    target: int
    arrow: str
    text: str


@dataclass(frozen=True)
class Note:
    side: str                 # a key of SIDES
    first: int
    last: int                 # other than `first` only over two lifelines
    text: str


@dataclass(frozen=True)
class Frame:
    kind: str
    first: int
    last: int
    text: str = ""
    wide_first: bool = False
    wide_last: bool = False


@dataclass(frozen=True)
class Divider:
    text: str = ""


@dataclass(frozen=True)
class End:
    pass


@dataclass(frozen=True)
class Diagram:
    participants: tuple[Participant, ...]
    rows: tuple[Message | Note | Frame | Divider | End, ...] = ()
    numbered: bool = False


class SequenceError(ValueError):
    pass


def _check_text(what, value, limit, least=1):
    if not least <= len(value) <= limit:
        raise SequenceError(f"{what} {value!r} must have {least}-{limit} characters")
    bad = sorted(set(value) - set(TEXT_CHARS))
    if bad:
        raise SequenceError(f"{what} {value!r} has unsupported characters {''.join(bad)!r}")


def validate(diagram):
    count = len(diagram.participants)
    if not 1 <= count <= MAX_PARTICIPANTS:
        raise SequenceError(f"need 1-{MAX_PARTICIPANTS} participants, got {count}")
    if len(diagram.rows) > MAX_ROWS:
        raise SequenceError(f"at most {MAX_ROWS} rows, got {len(diagram.rows)}")
    for participant in diagram.participants:
        _check_text("participant name", participant.name, MAX_NAME)

    def check_columns(*columns):
        if not all(0 <= c < count for c in columns):
            raise SequenceError(f"no participant in column {max(columns, key=abs)}")

    frames = []
    for row in diagram.rows:
        match row:
            case Message():
                check_columns(row.source, row.target)
                if row.arrow not in ARROWS:
                    raise SequenceError(f"unknown arrow {row.arrow!r}")
                _check_text("message", row.text, MAX_MESSAGE)
            case Note():
                check_columns(row.first, row.last)
                if row.side not in SIDES or row.first > row.last or (row.side != "over" and row.first != row.last):
                    raise SequenceError(f"a note {row.side} cannot span columns {row.first} to {row.last}")
                _check_text("note", row.text, MAX_NOTE)
            case Frame():
                check_columns(row.first, row.last)
                if row.kind not in KINDS or row.first > row.last:
                    raise SequenceError(f"bad frame {row.kind!r} from column {row.first} to {row.last}")
                _check_text("frame condition", row.text, MAX_TITLE, 0)
                frames.append(row.kind)
                if len(frames) > MAX_DEPTH:
                    raise SequenceError(f"frames nest at most {MAX_DEPTH} deep")
            case Divider():
                if not frames or frames[-1] not in ("alt", "par"):
                    raise SequenceError("only an alt or a par has a divider")
                _check_text("frame condition", row.text, MAX_TITLE, 0)
            case End():
                if not frames:
                    raise SequenceError("no frame to close")
                frames.pop()
    if frames:
        raise SequenceError(f"{frames[-1]} is not closed")
    return diagram


_MESSAGE = re.compile(r"([A-H])(-->>|-->|--x|->>|->|-x)([A-H]):(.*)")
_NOTE = re.compile(r"([\^<>])([A-H])([A-H])?:(.*)")
_FRAME = re.compile(r"(\{\{?)(loop|alt|opt|par) (<?)([A-H])([A-H])(>?):(.*)")
_DIVIDER = re.compile(r"(\|\|?):(.*)")
_PARTICIPANT = re.compile(r"([=@])(.*)")


def parse(text):
    if not text.endswith(";."):
        raise SequenceError("a diagram must end with ';.'")
    statements = text[:-2].split(";")
    numbered = statements[0] == "#"
    participants, rows, depth = [], [], 0
    for statement in statements[numbered:]:
        if match := _PARTICIPANT.fullmatch(statement):
            participants.append(Participant(match[2], match[1] == "@"))
        elif participants:
            raise SequenceError(f"participants come last, got {statement!r} after them")
        elif match := _MESSAGE.fullmatch(statement):
            rows.append(Message(LETTERS.index(match[1]), LETTERS.index(match[3]), match[2], match[4]))
        elif match := _NOTE.fullmatch(statement):
            side = next(side for side, mark in SIDES.items() if mark == match[1])
            first = LETTERS.index(match[2])
            rows.append(Note(side, first, first if match[3] is None else LETTERS.index(match[3]), match[4]))
        elif (match := _FRAME.fullmatch(statement)) and len(match[1]) == depth + 1:
            depth += 1
            rows.append(Frame(match[2], LETTERS.index(match[4]), LETTERS.index(match[5]), match[7],
                              bool(match[3]), bool(match[6])))
        elif (match := _DIVIDER.fullmatch(statement)) and len(match[1]) == depth:
            rows.append(Divider(match[2]))
        elif depth and statement == "}" * depth:
            depth -= 1
            rows.append(End())
        else:
            raise SequenceError(f"bad statement {statement!r}")
    return validate(Diagram(tuple(participants), tuple(rows), numbered))


def encode(diagram):
    validate(diagram)
    out, depth = ["#"] if diagram.numbered else [], 0
    for row in diagram.rows:
        match row:
            case Message():
                out.append(f"{LETTERS[row.source]}{row.arrow}{LETTERS[row.target]}:{row.text}")
            case Note():
                last = "" if row.last == row.first else LETTERS[row.last]
                out.append(f"{SIDES[row.side]}{LETTERS[row.first]}{last}:{row.text}")
            case Frame():
                depth += 1
                span = "<" * row.wide_first + LETTERS[row.first] + LETTERS[row.last] + ">" * row.wide_last
                out.append("{" * depth + f"{row.kind} {span}:{row.text}")
            case Divider():
                out.append("|" * depth + f":{row.text}")
            case End():
                out.append("}" * depth)
                depth -= 1
    out += [("@" if p.actor else "=") + p.name for p in diagram.participants]
    return ";".join(out) + ";."
