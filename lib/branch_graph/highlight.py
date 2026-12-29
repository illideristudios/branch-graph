"""Line-local syntax highlighting for the diff on the page.

Each hunk line is tokenized on its own, so a string or block comment that
continues from the previous line is colored only from the mark that is on
this line. Unknown suffixes stay escaped plain text.
"""

from __future__ import annotations

from html import escape
from pathlib import PurePosixPath

LANG = {
    ".py": "python", ".php": "php", ".swift": "swift", ".rs": "rust",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript",
}
JS = {"javascript", "typescript"}

KEYWORDS = {
    "python": {
        "False", "None", "True", "and", "as", "assert", "async", "await", "break", "class", "continue",
        "def", "del", "elif", "else", "except", "finally", "for", "from", "global", "if", "import",
        "in", "is", "lambda", "nonlocal", "not", "or", "pass", "raise", "return", "try", "while",
        "with", "yield", "match", "case",
    },
    "php": {
        "abstract", "and", "array", "as", "break", "callable", "case", "catch", "class", "clone",
        "const", "continue", "declare", "default", "do", "echo", "else", "elseif", "empty", "enddeclare",
        "endfor", "endforeach", "endif", "endswitch", "endwhile", "enum", "extends", "final", "finally",
        "fn", "for", "foreach", "function", "global", "goto", "if", "implements", "include",
        "include_once", "instanceof", "insteadof", "interface", "isset", "list", "match", "namespace",
        "new", "or", "print", "private", "protected", "public", "readonly", "require", "require_once",
        "return", "static", "switch", "throw", "trait", "try", "unset", "use", "var", "while", "xor",
        "yield", "true", "false", "null",
    },
    "swift": {
        "associatedtype", "class", "deinit", "enum", "extension", "fileprivate", "func", "import",
        "init", "inout", "internal", "let", "open", "operator", "private", "protocol", "public",
        "rethrows", "static", "struct", "subscript", "typealias", "var", "break", "case", "continue",
        "default", "defer", "do", "else", "fallthrough", "for", "guard", "if", "in", "repeat",
        "return", "switch", "where", "while", "as", "catch", "false", "is", "nil", "super", "self",
        "throw", "throws", "true", "try", "async", "await", "some", "any",
    },
    "rust": {
        "as", "async", "await", "break", "const", "continue", "crate", "dyn", "else", "enum", "extern",
        "false", "fn", "for", "if", "impl", "in", "let", "loop", "match", "mod", "move", "mut", "pub",
        "ref", "return", "self", "Self", "static", "struct", "super", "trait", "true", "type",
        "unsafe", "use", "where", "while", "abstract", "become", "box", "do", "final", "macro",
        "override", "priv", "typeof", "unsized", "virtual", "yield", "try",
    },
    "javascript": {
        "as", "async", "await", "break", "case", "catch", "class", "const", "continue", "debugger",
        "default", "delete", "do", "else", "export", "extends", "false", "finally", "for", "from",
        "function", "if", "import", "in", "instanceof", "let", "new", "null", "of", "return", "static",
        "super", "switch", "this", "throw", "true", "try", "typeof", "undefined", "var", "void",
        "while", "with", "yield",
    },
}
KEYWORDS["typescript"] = KEYWORDS["javascript"] | {
    "abstract", "any", "boolean", "declare", "enum", "implements", "infer", "interface", "is", "keyof",
    "namespace", "never", "number", "override", "private", "protected", "public", "readonly",
    "satisfies", "string", "type", "unknown",
}

PY_PREFIX = {"r", "f", "b", "u", "rf", "fr", "br", "rb"}


def highlight(path: str, code: str) -> str:
    """HTML for one source line. The result is escaped; token spans are the only markup."""
    lang = LANG.get(PurePosixPath(path).suffix)
    if not lang or not code:
        return escape(code)
    return _scan(code, lang)


def _span(kind: str, text: str) -> str:
    return f'<span class="{kind}">{escape(text)}</span>' if kind else escape(text)


def _scan(code: str, lang: str) -> str:
    out: list[str] = []
    i, n = 0, len(code)
    while i < n:
        ch = code[i]
        if ch in " \t":
            j = i + 1
            while j < n and code[j] in " \t":
                j += 1
            out.append(escape(code[i:j]))
            i = j
            continue
        if lang == "python" and ch == "#":
            out.append(_span("com", code[i:]))
            break
        if lang != "python" and code.startswith("//", i):
            out.append(_span("com", code[i:]))
            break
        if lang == "php" and ch == "#" and not code.startswith("#[", i):
            out.append(_span("com", code[i:]))
            break
        if lang != "python" and code.startswith("/*", i):
            end = code.find("*/", i + 2)
            j = n if end < 0 else end + 2
            out.append(_span("com", code[i:j]))
            i = j
            continue
        if lang == "php" and ch == "$":
            j = i + 1
            while j < n and (code[j].isalnum() or code[j] == "_"):
                j += 1
            out.append(_span("var", code[i:j]))
            i = j
            continue
        quoted = _string_at(code, i, lang)
        if quoted is not None:
            j, text = quoted
            out.append(_span("str", text))
            i = j
            continue
        if ch.isdigit() or (ch == "." and i + 1 < n and code[i + 1].isdigit()):
            j = _number_end(code, i)
            out.append(_span("num", code[i:j]))
            i = j
            continue
        if ch.isalpha() or ch == "_" or (lang in JS and ch == "$"):
            j = i + 1
            while j < n and (code[j].isalnum() or code[j] == "_" or (lang in JS and code[j] == "$")):
                j += 1
            word = code[i:j]
            key = word.lower() if lang == "php" else word
            # `promise.catch(` is a property, not a keyword; `...await x` still is one.
            member = lang in JS and code[:i].endswith(".") and not code[:i].endswith("...")
            if key in KEYWORDS[lang] and not member or (lang == "php" and word.lower() in KEYWORDS[lang]):
                out.append(_span("kw", word))
            elif j < n and code[j] == "(":
                out.append(_span("fn", word))
            elif word[0].isupper():
                out.append(_span("ty", word))
            else:
                out.append(escape(word))
            i = j
            continue
        out.append(escape(ch))
        i += 1
    return "".join(out)


def _string_at(code: str, i: int, lang: str) -> tuple[int, str] | None:
    n = len(code)
    if lang == "python":
        j = i
        if code[i].isalpha():
            k = i
            while k < n and code[k].isalpha():
                k += 1
            if code[i:k].lower() not in PY_PREFIX or k >= n or code[k] not in "\"'":
                return None
            j = k
        elif code[i] not in "\"'":
            return None
        quote = code[j]
        triple = code.startswith(quote * 3, j)
        mark = quote * 3 if triple else quote
        k = j + len(mark)
        while k < n:
            if code[k] == "\\" and not triple:
                k += 2
                continue
            if code.startswith(mark, k):
                k += len(mark)
                return k, code[i:k]
            k += 1
        return n, code[i:]
    if lang == "rust":
        raw = _rust_raw(code, i)
        if raw is not None:
            return raw
        if code[i] == "b" and i + 1 < len(code) and code[i + 1] == '"':
            i_quote = i + 1
            k = i_quote + 1
            n = len(code)
            while k < n:
                if code[k] == "\\":
                    k += 2
                    continue
                if code[k] == '"':
                    return k + 1, code[i:k + 1]
                k += 1
            return n, code[i:]
    if code[i] in "\"'" or (lang in JS and code[i] == "`"):
        quote = code[i]
        if lang == "rust" and quote == "'":
            return _rust_char_or_life(code, i)
        if lang == "swift" and code.startswith('"""', i):
            end = code.find('"""', i + 3)
            j = n if end < 0 else end + 3
            return j, code[i:j]
        k = i + 1
        while k < n:
            if code[k] == "\\":
                k += 2
                continue
            if code[k] == quote:
                return k + 1, code[i:k + 1]
            k += 1
        # Only a template spans lines in JavaScript; a lone quote is an apostrophe in JSX text.
        if lang in JS and quote != "`":
            return None
        return n, code[i:]
    return None


def _rust_raw(code: str, i: int) -> tuple[int, str] | None:
    n = len(code)
    if code.startswith(("br", "rb"), i):
        j = i + 2
    elif code[i] == "r":
        j = i + 1
    else:
        return None
    hashes = 0
    while j < n and code[j] == "#":
        hashes += 1
        j += 1
    if j >= n or code[j] != '"':
        return None
    close = '"' + ("#" * hashes)
    end = code.find(close, j + 1)
    k = n if end < 0 else end + len(close)
    return k, code[i:k]


def _rust_char_or_life(code: str, i: int) -> tuple[int, str] | None:
    n = len(code)
    if i + 1 >= n:
        return None
    if code[i + 1] == "\\":
        k = i + 2
        while k < n and code[k] != "'":
            k += 1
        if k < n:
            return k + 1, code[i:k + 1]
        return n, code[i:]
    if i + 2 < n and code[i + 2] == "'":
        return i + 3, code[i:i + 3]
    # A lifetime or label: 'a, 'static. Leave the quote plain and let the name scan as a word.
    return None


def _number_end(code: str, i: int) -> int:
    n = len(code)
    j = i
    if code.startswith(("0x", "0X", "0b", "0B", "0o", "0O"), i):
        j = i + 2
        while j < n and (code[j].isalnum() or code[j] == "_"):
            j += 1
        return j
    while j < n and (code[j].isdigit() or code[j] == "_"):
        j += 1
    if j < n and code[j] == "." and j + 1 < n and code[j + 1].isdigit():
        j += 1
        while j < n and (code[j].isdigit() or code[j] == "_"):
            j += 1
    if j < n and code[j] in "eE":
        k = j + 1
        if k < n and code[k] in "+-":
            k += 1
        if k < n and code[k].isdigit():
            j = k
            while j < n and code[j].isdigit():
                j += 1
    return j
