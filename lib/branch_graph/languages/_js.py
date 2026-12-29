"""Shared JavaScript/TypeScript: a file is its path under the root, `index` is its directory, specifiers name modules.

Not a language: `_` keeps the registry out. `javascript.py` and `typescript.py` claim the suffixes.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Iterator

from . import _braces

ModuleId = tuple[str, ...]

DECL = (".d.ts", ".d.mts", ".d.cts")
STRIP = (".tsx", ".mts", ".cts", ".jsx", ".mjs", ".cjs", ".ts", ".js")

SPACE = re.compile(r"\s+")
WORD = re.compile(r"[\w$]+")
COMMENT = re.compile(r"//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)")
# One line only, so an apostrophe in JSX text cannot swallow the lines after it.
STRING = re.compile(r"'(?:\\[\s\S]|[^'\\\n])*'|\"(?:\\[\s\S]|[^\"\\\n])*\"")
TEMPLATE_TEXT = re.compile(r"(?:\\[\s\S]|\$(?!\{)|[^`\\$])*")
REGEX = re.compile(r"/(?:\\[^\n]|\[(?:\\[^\n]|[^\]\\\n])*\]|[^/\\\[\n])+/[\w$]*")
# Words an expression can follow, so a `/` after one starts a regex rather than divides.
OPERATORS = {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "instanceof", "do", "else", "yield", "await"}
CONTROL = {"if", "while", "for", "with"}

# All matched on masked text, where a string is its quotes around blanks: `spec` is a span to read from the source.
STATIC = re.compile(
    r"(?:^|[;{}])[ \t]*(?P<at>import\b(?:(?!\b(?:import|export)\b)[\w$\s{},*'\"])*?\bfrom"
    r"|import"
    r"|export\b\s*(?:type\b\s*)?(?:\*(?:\s*as\s+[\w$'\" ]+?)?|\{[^{}]*\})\s*from)"
    r"\s*(?P<q>['\"])(?P<spec>\s*)(?P=q)",
    re.M,
)
CALL = re.compile(r"(?:(?<=\.\.\.)|(?<![\w$.]))(?P<at>require|import)\s*\(\s*(?P<q>['\"`])(?P<spec>\s*)(?P=q)\s*[,)]")
TYPE = re.compile(r"\b(?:class|interface|enum)[ \t]+(?!extends\b|implements\b)([A-Za-z_$][\w$]*)")


def _blank(text: str) -> str:
    return re.sub(r"[^\n]", " ", text)


# ponytail: a lexer, not a parser. JSX text is read as code, so an import written out as text at the start of a line
# matches, and a `/` after `}` is always division. Upgrade path: tree-sitter, if reviews show wrong edges.
def mask(source: str) -> str:
    """The source, same length and lines, with comments, regexes and the insides of strings and templates blanked.

    Quotes stay, and so does the `$` of a `${`, which keeps a computed template from reading as a constant one.
    Code inside `${…}` stays too.
    """
    out: list[str] = []
    opened: list[str] = []  # "{", "${", "(", or "if(" for the parentheses of a control statement
    value = False  # the last token ends a value, so a `/` divides it
    word = ""  # the last token, when it is a word that is not a property name
    i, n = 0, len(source)

    def template(start: int) -> int:
        """Blank template text from `start` through its closing backtick or the next `${`."""
        nonlocal value
        end = TEMPLATE_TEXT.match(source, start).end()
        out.append(_blank(source[start:end]))
        value = source.startswith("`", end)
        if value:
            out.append("`")
            return end + 1
        if source.startswith("${", end):
            out.append("$ ")
            opened.append("${")
            return end + 2
        return n if end >= n else end

    while i < n:
        ch = source[i]
        if m := SPACE.match(source, i):
            out.append(m.group())
            i = m.end()
            continue
        if m := COMMENT.match(source, i):
            out.append(_blank(m.group()))
            i = m.end()
            continue
        if m := WORD.match(source, i):
            member = source[i - 1 : i] == "." and source[max(i - 3, 0) : i] != "..."
            word = "" if member else m.group()
            value = word not in OPERATORS
            out.append(m.group())
            i = m.end()
            continue
        before, word = word, ""
        if m := STRING.match(source, i):
            out.append(ch + _blank(m.group()[1:-1]) + ch)
            value = True
            i = m.end()
            continue
        if ch == "`":
            out.append(ch)
            i = template(i + 1)
            continue
        # `</` closes a JSX element.
        if ch == "/" and not value and source[i - 1 : i] != "<" and (m := REGEX.match(source, i)):
            out.append(_blank(m.group()))
            value = True
            i = m.end()
            continue
        if ch == "}":
            while opened and opened[-1].endswith("("):
                opened.pop()
            if opened and opened.pop() == "${":
                out.append(" ")
                i = template(i + 1)
                continue
            value = True
        elif ch == "{":
            opened.append(ch)
            value = False
        elif ch == "(":
            opened.append("if(" if before in CONTROL else "(")
            value = False
        elif ch == ")":
            value = not (opened and opened[-1].endswith("(") and opened.pop() == "if(")
        elif ch == "]" or source[max(i - 1, 0) : i + 1] in ("++", "--"):
            value = True
        elif ch != "!":  # TypeScript's postfix `x!` is still a value
            value = False
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_suffix(name: str) -> str:
    return next((name[: -len(ext)] for ext in STRIP if name.endswith(ext)), name)


def _fold(parts: tuple[str, ...]) -> ModuleId:
    """A path under the root as a module: no suffix, and `index` is its directory. The root itself is `index`."""
    if not parts:
        return ("index",)
    parts = parts[:-1] + (_strip_suffix(parts[-1]),)
    return parts[:-1] if parts[-1] == "index" and len(parts) > 1 else parts


def module_of(path: str, root: str) -> ModuleId | None:
    if path.endswith(DECL):
        return None
    p = PurePosixPath(path)
    return _fold((p.relative_to(root) if root not in ("", ".") else p).parts)


def _root(path: str, module: ModuleId) -> tuple[str, ...]:
    """The import root `module_of` dropped from `path` to name `module`."""
    parts = PurePosixPath(path).parts
    folded = _strip_suffix(parts[-1]) == "index" and module != ("index",)
    return parts[: len(parts) - len(module) - folded]


def resolve(path: str, module: ModuleId, spec: str, known: set[ModuleId]) -> ModuleId | None:
    """The module `spec` names in the file at `path`, matched exactly: a missing file is no edge, never a near one.

    A relative specifier starts at the file. Any other is a path under the root when it has a `/`; a single name is
    always a package, so `import 'events'` is not the root's own `events.js`.
    """
    if not spec.startswith("."):
        parts = tuple(spec.split("/"))
        target = _fold(parts) if len(parts) > 1 else None
        return target if target in known else None
    at = list(PurePosixPath(path).parent.parts)
    for part in spec.split("/"):
        if part == "..":
            if not at:
                return None
            at.pop()
        elif part not in ("", "."):
            at.append(part)
    root = _root(path, module)
    if tuple(at[: len(root)]) != root:
        return None
    target = _fold(tuple(at[len(root) :]))
    return target if target in known else None


# ponytail: constant specifiers only. Misses tsconfig `paths` (`@/x`), package.json `imports`/`exports` and workspace
# package names, `require.resolve`, and a specifier built at runtime. Upgrade path: read tsconfig.json as a manifest.
def specifiers(source: str) -> Iterator[tuple[str, int]]:
    """(specifier, line) for each ESM or CommonJS import, in source order."""
    text = mask(source)
    found = sorted((m.start("at"), *m.span("spec")) for pattern in (STATIC, CALL) for m in pattern.finditer(text))
    for at, start, end in found:
        yield source[start:end], text.count("\n", 0, at) + 1


def imports(path: str, module: ModuleId, source: str, known: set[ModuleId]) -> Iterator[tuple[ModuleId, int]]:
    for spec, line in specifiers(source):
        if (hit := resolve(path, module, spec, known)) is not None:
            yield hit, line


def classes(source: str) -> list[tuple[str, int, int]]:
    # `_braces` reads `#` as a comment, which would hide the `{` of a `#private() {` method.
    return _braces.ranges(re.sub(r"['\"`#]", " ", mask(source)), TYPE)
