"""The bounded ERD grammar: limits, parser/validator and encoder.

    A[table|*pk:type|fk:type>A1?+~=label|>A0|...]B[...];

A table is its name and its cells. A cell is a field, an empty row (nothing), or
a relationship that belongs to no field (`>A0...`); those come last, and a table
may have no cells. One whose letter is the table's own is a relationship of the
table with itself: a row with a loop beside it, after the fields. A field's
comment follows its type, after `"`.

Names, types, labels and comments may hold any printable ASCII character but
`"`. Those that are also marks of this grammar are written as stand-ins from
U+2200 on, in the order of `MARKS`, so that the font never reads text as syntax.

A field may start with `*` (primary key), `%` (unique key) and `^` (foreign key
without a relationship), in that order. `>A1` makes it a foreign key to row 1 of
table A, a primary key or an empty row; row 0 is the table itself, for a
relationship that names no key field.
By default a relationship is Mermaid's `||--o{`. Optional marks follow, in this
order: `?` `@` `#` the referenced end is `|o`, `}o` or `}|`; `!` `&` `+` the key
end is `||`, `o|` or `|{`; `~` the line is dashed; `=text` is the label.

A capital after the table letter picks a class colour and a lower-case letter a
theme colour (`AC[`, `Ac[`). Table letters run A to P in declaration order, and
a reference must point to an earlier table. The font does not check any of
this: validate before shaping.
"""
import re
import string
import unicodedata
from dataclasses import dataclass

LETTERS = "ABCDEFGHIJKLMNOP"
THEME = "abcdefghijkl"      # the theme's colours, in Mermaid's order
MAX_TABLES = len(LETTERS)
CLASSES = 19                # class colours: red, orange ... slate (`dsl.js`)
CLASS_MARKS = string.ascii_uppercase[:CLASSES]  # a class colour in a string
COLORS = CLASSES + len(THEME)
INK = "#28253D"             # text colour of the theme
MAX_FIELDS = 12
MAX_REFS = 32
MAX_INCOMING = 20         # keys referencing one table: their ports share its edge
MAX_TABLE_NAME = 32
MAX_FIELD_NAME = 32
MAX_TYPE = 24
MAX_LABEL = 15
MAX_COMMENT = 32
# Cardinality at the foreign-key end, in Mermaid's right-hand notation, and its mark.
CARDS = {"o{": "", "||": "!", "o|": "&", "|{": "+"}
# Cardinality at the referenced end, in the same notation, and its mark.
PARENTS = {"||": "", "o|": "?", "o{": "@", "|{": "#"}
ASCII_CHARS = string.ascii_letters + string.digits + " _.-(),"
# Padding after the `;` of a top-down string: a zero-width, empty glyph
# (`padding` in dsl.js).
PAD_CHAR = "\u200b"
# Text characters that are marks of the raw string, and how text writes them there.
MARKS = "[]|*:>;?@#!&+~=%^"
# Math operators: Chrome ends a shaping run at some code points (fullwidth
# punctuation among them), and the font needs the whole string in one run.
_ESCAPE = str.maketrans({c: chr(0x2200 + n) for n, c in enumerate(MARKS)})
_UNESCAPE = str.maketrans({chr(0x2200 + n): c for n, c in enumerate(MARKS)})
# Every Vietnamese letter with a diacritic, precomposed (NFC), in both cases.
_MARKED = {unicodedata.normalize("NFC", vowel + tone)
           for vowel in ["a", "a\u0306", "a\u0302", "e", "e\u0302", "i", "o", "o\u0302", "o\u031b", "u", "u\u031b", "y"]
           for tone in ["", "\u0300", "\u0301", "\u0309", "\u0303", "\u0323"]} | {"\u0111"}
VIETNAMESE = "".join(sorted(c for low in _MARKED if not low.isascii() for c in (low, low.upper())))
# An ERD text takes every other printable ASCII character too, but `"`.
TEXT_CHARS = ASCII_CHARS + "".join(c for c in string.punctuation if c not in ASCII_CHARS + '"') + VIETNAMESE


@dataclass(frozen=True)
class Field:
    """A cell of a table. Without a name and a type it is a relationship, or else
    an empty row."""

    name: str
    type: str
    pk: bool = False
    ref: tuple[int, int] | None = None  # (table index, field row from 1; 0 is the table)
    # The rest describes the relationship of a `ref`.
    card: str = "o{"  # cardinality at this end, a key of CARDS
    parent: str = "||"  # cardinality at the referenced end, a key of PARENTS
    dashed: bool = False
    label: str = ""
    uk: bool = False
    fk: bool = False  # marked as a foreign key, but with no relationship
    comment: str = ""

    @property
    def is_link(self):
        """A relationship without a field, which takes no row top to bottom."""
        return not self.name and not self.type and self.ref is not None


EMPTY_ROW = Field("", "")


@dataclass(frozen=True)
class Table:
    name: str
    fields: tuple[Field, ...]
    color: int | None = None  # 1-19 a class, 20-31 a theme colour; None: the theme colour of the letter


class SchemaError(ValueError):
    pass


def _check_text(what, value, limit):
    if not 1 <= len(value) <= limit:
        raise SchemaError(f"{what} {value!r} must have 1-{limit} characters")
    bad = sorted(set(value) - set(TEXT_CHARS))
    if bad:
        raise SchemaError(f"{what} {value!r} has unsupported characters {''.join(bad)!r}")


def label_limit(keys):
    """Longest relationship label on a table with this many foreign keys.

    Top to bottom, their lines enter one edge side by side: the more there are,
    the closer they run, and a label must not reach the next one, which a bent
    line's nudge can bring closer still.
    """
    return MAX_LABEL if keys <= 6 else 10 if keys == 7 else 6 if keys <= 11 else 2


def escape(text):
    """Text as the raw string writes it."""
    return text.translate(_ESCAPE)


def _unescape(text):
    """The text of a part of a raw string, which holds no unescaped mark."""
    bad = sorted(set(text) & set(MARKS + '"'))
    if bad:
        raise SchemaError(f"{text!r} has unsupported characters {''.join(bad)!r}")
    return text.translate(_UNESCAPE)


def check_label(label):
    if label:
        _check_text("relationship label", label, MAX_LABEL)


def validate(tables):
    if not 1 <= len(tables) <= MAX_TABLES:
        raise SchemaError(f"need 1-{MAX_TABLES} tables, got {len(tables)}")
    refs, incoming = 0, [0] * len(tables)
    for i, table in enumerate(tables):
        _check_text("table name", table.name, MAX_TABLE_NAME)
        if table.color not in (None, *range(1, COLORS + 1)):
            raise SchemaError(f"table {table.name!r} colour must be 1-{COLORS}")
        if len(table.fields) > MAX_FIELDS:
            raise SchemaError(f"table {table.name!r} takes at most {MAX_FIELDS} fields and unbound relationships")
        keys = sum(field.ref is not None and field.ref[0] != i for field in table.fields)
        rows = True
        for field in table.fields:
            own = field.is_link and field.ref[0] == i
            if field.is_link:
                rows = rows and own
                if field.pk or field.uk or field.fk or field.comment:
                    raise SchemaError(
                        f"table {table.name!r}: a relationship without a field takes no key mark or comment")
                if own and not rows:
                    raise SchemaError(f"table {table.name!r}: relationships with itself come before unbound ones")
            elif not rows:
                raise SchemaError(f"table {table.name!r}: fields come before unbound relationships")
            elif field != EMPTY_ROW:
                _check_text("field name", field.name, MAX_FIELD_NAME)
                _check_text("field type", field.type, MAX_TYPE)
                if field.comment:
                    _check_text("comment", field.comment, MAX_COMMENT)
            if field.ref is None:
                if (field.card, field.parent, field.dashed, field.label) != ("o{", "||", False, ""):
                    raise SchemaError(f"{table.name}.{field.name} has a relationship but no reference")
                continue
            if field.fk:
                raise SchemaError(f"{table.name}.{field.name}: `^` marks a key without a relationship")
            if field.card not in CARDS or field.parent not in PARENTS:
                raise SchemaError(f"{table.name}.{field.name} has unknown cardinality")
            check_label(field.label)
            if own:  # a loop: no line between tables
                if field.ref[1]:
                    raise SchemaError(f"table {table.name!r}: a relationship with itself refers to row 0")
                continue
            if len(field.label) > label_limit(keys):
                raise SchemaError(f"{table.name}.{field.name} label {field.label!r} must have at most "
                                  f"{label_limit(keys)} characters on a table with {keys} relationships")
            refs += 1
            target, row = field.ref
            if not 0 <= target < i:
                raise SchemaError(f"{table.name}.{field.name} must reference an earlier table")
            if row:
                if not 1 <= row <= len(tables[target].fields):
                    raise SchemaError(f"{table.name}.{field.name} references a missing row")
                referenced = tables[target].fields[row - 1]
                if not (referenced.pk or referenced == EMPTY_ROW):
                    raise SchemaError(f"{table.name}.{field.name} references a non-PK field")
            incoming[target] += 1
            if incoming[target] > MAX_INCOMING:
                raise SchemaError(f"at most {MAX_INCOMING} foreign keys may reference table {tables[target].name!r}")
    if refs > MAX_REFS:
        raise SchemaError(f"at most {MAX_REFS} foreign keys, got {refs}")
    return tables


_TABLE = re.compile(r"([A-P])([A-Sa-l]?)\[([^\[\]]*)\]")
_COLOR_MARKS = list(CLASS_MARKS + THEME)  # of colours 1, 2...
_REF = r">([A-P])(1[0-2]|[0-9])([?@#]?)([!&+]?)(~?)(?:=(.*))?"
_FIELD = re.compile(rf'(\*?)(%?)(\^?)([^:>*%^"]*):([^:>*"]*)(?:"([^>]*))?(?:{_REF})?')
_LINK = re.compile(_REF)
_CARD_OF = {mark: card for card, mark in CARDS.items()}
_PARENT_OF = {mark: card for card, mark in PARENTS.items()}


def parse(text):
    text = text.rstrip(PAD_CHAR)
    if not text.endswith(";"):
        raise SchemaError("schema must end with ';'")
    tables, at = [], 0
    while at < len(text) - 1:
        match = _TABLE.match(text, at)
        if not match or len(tables) >= MAX_TABLES or match[1] != LETTERS[len(tables)]:
            raise SchemaError(f"expected table {LETTERS[len(tables) % MAX_TABLES]}[...] at offset {at}")
        name, *cells = match[3].split("|")
        fields = []
        for cell in cells:
            if not cell:
                fields.append(EMPTY_ROW)
                continue
            part = _FIELD.fullmatch(cell)
            link = None if part else _LINK.fullmatch(cell)
            if not part and not link:
                raise SchemaError(f"bad field {cell!r}")
            pk, uk, fk, named, kind, comment, *ref = (part.groups() if part else
                                                      ("", "", "", "", "", None, *link.groups()))
            if part and not (named or kind):
                raise SchemaError(f"bad field {cell!r}")
            target, row, parent, card, dash, label = ref
            if label == "":
                raise SchemaError(f"empty relationship label in {cell!r}")
            if comment == "":
                raise SchemaError(f"empty comment in {cell!r}")
            fields.append(Field(_unescape(named), _unescape(kind), bool(pk),
                                (LETTERS.index(target), int(row)) if target else None,
                                _CARD_OF[card or ""], _PARENT_OF[parent or ""], bool(dash), _unescape(label or ""),
                                bool(uk), bool(fk), _unescape(comment or "")))
        tables.append(Table(_unescape(name), tuple(fields), _COLOR_MARKS.index(match[2]) + 1 if match[2] else None))
        at = match.end()
    return validate(tables)


def encode(tables):
    validate(tables)
    out = []
    for letter, table in zip(LETTERS, tables):
        cells = [escape(table.name)]
        for f in table.fields:
            ref = ""
            if f.ref:
                ref = (f">{LETTERS[f.ref[0]]}{f.ref[1]}{PARENTS[f.parent]}{CARDS[f.card]}"
                       f"{'~' if f.dashed else ''}{'=' + escape(f.label) if f.label else ''}")
            marks = f"{'*' if f.pk else ''}{'%' if f.uk else ''}{'^' if f.fk else ''}"
            comment = '"' + escape(f.comment) if f.comment else ""
            cells.append(ref if f.is_link else "" if f == EMPTY_ROW else
                         f"{marks}{escape(f.name)}:{escape(f.type)}{comment}{ref}")
        out.append(f"{letter}{_COLOR_MARKS[table.color - 1] if table.color else ''}[{'|'.join(cells)}]")
    return "".join(out) + ";"
