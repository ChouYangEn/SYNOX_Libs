"""小 Jinja：只收原本版型用到的語法（原本用 Jinja2；SYNOX 沒有它、pack 也不能裝套件）。逐行搬。"""
from __future__ import annotations

import html
import re
from dataclasses import asdict

from .document import RenderedDoc, RenderedField, Theme

# ══════════════════════════════════════════════════════════════════════════
# 小 Jinja：只收原本版型用到的語法（原本用 Jinja2；SYNOX 的環境沒有它，pack 也不能自己裝套件）
#   {{ 運算式 }}、{% if/elif/else/endif %}、{% for x in … %}…{% else %}…{% endfor %}、{% set x = … %}（含 ns.x）、
#   {% include "檔名" %}、{# 註解 #}；左右的 - 去空白；trim_blocks＋lstrip_blocks；自動跳脫（同 Jinja 的 autoescape）。
#   運算式：字串、數字、true/false/none、a.b、a[0]、a[:6]、not／and／or、x if c else y、== != < > <= >= in、+ - * / % ~、
#   濾器 runs、selectattr、rejectattr、map、join、list、format、length、default、upper、lower、first、last、safe、e、trim、string、int。
#   取值只查 dict 與 list（輸出用的資料先轉成 dict），不碰物件的屬性。
# ══════════════════════════════════════════════════════════════════════════

class TemplateError(Exception):
    """版型寫錯了（訊息給人看）。"""


class Markup(str):
    """已經跳脫過、可以原樣輸出的字（同 markupsafe.Markup 的用途）。"""


class _Undefined:
    def __bool__(self):
        return False

    def __iter__(self):
        return iter(())

    def __len__(self):
        return 0

    def __str__(self):
        return ""


UNDEF = _Undefined()


def escape(value) -> Markup:
    if isinstance(value, Markup):
        return value
    if value is UNDEF:
        return Markup("")
    text = str(value)
    return Markup(text.replace("&", "&amp;").replace(">", "&gt;").replace("<", "&lt;")
                  .replace("'", "&#39;").replace('"', "&#34;"))


_BEGIN = re.compile(r"\{\{|\{%|\{#")
_CLOSE = {"{{": "}}", "{%": "%}", "{#": "#}"}


def _find_close(src: str, i: int, close: str, where: str) -> int:
    quote = ""
    while i < len(src):
        ch = src[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = ""
        elif close != "#}" and ch in "'\"":
            quote = ch
        elif src.startswith(close, i):
            return i
        i += 1
    raise TemplateError(f"{where}：{close} 沒有關上")


def _lex(src: str, where: str) -> list:
    src = "\n".join(re.split(r"\r\n|\r|\n", src))
    if src.endswith("\n"):
        src = src[:-1]                                      # keep_trailing_newline=False
    tokens: list = []
    pos, line_starting = 0, True
    while pos <= len(src):
        m = _BEGIN.search(src, pos)
        if not m:
            if pos < len(src):
                tokens.append(("text", src[pos:]))
            break
        kind = m.group()
        sign = src[m.end()] if m.end() < len(src) and src[m.end()] in "-+" else ""
        text = src[pos:m.start()]
        if sign == "-":
            text = text.rstrip()
        elif sign != "+" and kind != "{{":                 # lstrip_blocks
            l_pos = text.rfind("\n") + 1
            if (l_pos > 0 or line_starting) and not re.search(r"[^ \t]", text[l_pos:]):
                text = text[:l_pos]
        if text:
            tokens.append(("text", text))
        start = m.end() + (1 if sign else 0)
        end = _find_close(src, start, _CLOSE[kind], where)
        inner = src[start:end]
        after = end + 2
        consumed = ""
        stripped = inner.rstrip()
        if stripped.endswith("-") and kind != "{#" or kind == "{#" and inner.endswith("-"):
            inner = stripped[:-1]
            j = after
            while j < len(src) and src[j].isspace():
                j += 1
            consumed, after = src[after:j], j
        elif stripped.endswith("+") and kind != "{{":
            inner = stripped[:-1]
        elif kind != "{{" and src.startswith("\n", after):  # trim_blocks
            consumed, after = "\n", after + 1
        line_starting = consumed.endswith("\n")
        if kind == "{{":
            tokens.append(("var", inner.strip()))
        elif kind == "{%":
            tokens.append(("block", inner.strip()))
        pos = after
    return tokens


_EXPR_TOKEN = re.compile(
    r"\s*(?:(?P<str>'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")|(?P<num>\d+(?:\.\d+)?)"
    r"|(?P<name>[A-Za-z_][A-Za-z0-9_]*)|(?P<op>==|!=|<=|>=|//|[.\[\](),|=:<>+\-*/%~]))")


def _unquote(s: str) -> str:
    body = s[1:-1]
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), body)


class _Expr:
    """運算式的 parser（recursive descent，優先順序照 Jinja）。"""

    def __init__(self, src: str, where: str):
        self.where = where
        self.toks: list = []
        pos = 0
        src = src.rstrip()
        while pos < len(src):
            m = _EXPR_TOKEN.match(src, pos)
            if not m or m.end() == pos:
                raise TemplateError(f"{where}：看不懂「{src[pos:pos + 12]}」")
            if m.group("str") is not None:
                self.toks.append(("str", _unquote(m.group("str"))))
            elif m.group("num") is not None:
                n = m.group("num")
                self.toks.append(("num", float(n) if "." in n else int(n)))
            elif m.group("name") is not None:
                self.toks.append(("name", m.group("name")))
            else:
                self.toks.append(("op", m.group("op")))
            pos = m.end()
        self.i = 0

    def peek(self, kind=None, value=None):
        if self.i >= len(self.toks):
            return None
        tok = self.toks[self.i]
        if kind and tok[0] != kind or value is not None and tok[1] != value:
            return None
        return tok

    def take(self, kind=None, value=None):
        tok = self.peek(kind, value)
        if tok is None:
            got = self.toks[self.i][1] if self.i < len(self.toks) else "（結尾）"
            raise TemplateError(f"{self.where}：這裡要 {value or kind}，看到 {got}")
        self.i += 1
        return tok

    def done(self):
        if self.i < len(self.toks):
            raise TemplateError(f"{self.where}：多了「{self.toks[self.i][1]}」")

    def expression(self):
        node = self.or_()
        if self.peek("name", "if"):
            self.take()
            test = self.or_()
            other = None
            if self.peek("name", "else"):
                self.take()
                other = self.expression()
            node = ("cond", test, node, other)
        return node

    def or_(self):
        node = self.and_()
        while self.peek("name", "or"):
            self.take()
            node = ("or", node, self.and_())
        return node

    def and_(self):
        node = self.not_()
        while self.peek("name", "and"):
            self.take()
            node = ("and", node, self.not_())
        return node

    def not_(self):
        if self.peek("name", "not"):
            self.take()
            return ("not", self.not_())
        return self.compare()

    def compare(self):
        node = self.add()
        while True:
            tok = self.peek("op")
            if tok and tok[1] in ("==", "!=", "<", ">", "<=", ">="):
                self.take()
                node = ("cmp", tok[1], node, self.add())
            elif self.peek("name", "in"):
                self.take()
                node = ("cmp", "in", node, self.add())
            elif self.peek("name", "not") and self.i + 1 < len(self.toks) and self.toks[self.i + 1] == ("name", "in"):
                self.i += 2
                node = ("cmp", "not in", node, self.add())
            else:
                return node

    def add(self):
        node = self.mul()
        while True:
            tok = self.peek("op")
            if tok and tok[1] in ("+", "-", "~"):
                self.take()
                node = ("bin", tok[1], node, self.mul())
            else:
                return node

    def mul(self):
        node = self.unary()
        while True:
            tok = self.peek("op")
            if tok and tok[1] in ("*", "/", "//", "%"):
                self.take()
                node = ("bin", tok[1], node, self.unary())
            else:
                return node

    def unary(self):
        if self.peek("op", "-"):
            self.take()
            return ("neg", self.unary())
        node = self.postfix(self.primary())
        while self.peek("op", "|"):
            self.take()
            name = self.take("name")[1]
            args, kwargs = [], {}
            if self.peek("op", "("):
                args, kwargs = self.call_args()
            node = ("filter", name, node, args, kwargs)
        return node

    def primary(self):
        tok = self.take()
        if tok[0] in ("str", "num"):
            return ("const", tok[1])
        if tok[0] == "name":
            word = tok[1]
            if word in ("true", "True"):
                return ("const", True)
            if word in ("false", "False"):
                return ("const", False)
            if word in ("none", "None"):
                return ("const", None)
            return ("name", word)
        if tok == ("op", "("):
            node = self.expression()
            self.take("op", ")")
            return node
        if tok == ("op", "["):
            items = []
            while not self.peek("op", "]"):
                items.append(self.expression())
                if not self.peek("op", ","):
                    break
                self.take()
            self.take("op", "]")
            return ("list", items)
        raise TemplateError(f"{self.where}：看不懂「{tok[1]}」")

    def postfix(self, node):
        while True:
            if self.peek("op", "."):
                self.take()
                tok = self.take()
                node = ("item", node, ("const", tok[1]))
            elif self.peek("op", "["):
                self.take()
                if self.peek("op", ":"):
                    lo = None
                else:
                    lo = self.expression()
                if self.peek("op", ":"):
                    self.take()
                    hi = None if self.peek("op", "]") else self.expression()
                    node = ("slice", node, lo, hi)
                else:
                    node = ("item", node, lo)
                self.take("op", "]")
            elif self.peek("op", "("):
                args, kwargs = self.call_args()
                node = ("call", node, args, kwargs)
            else:
                return node

    def call_args(self):
        self.take("op", "(")
        args, kwargs = [], {}
        while not self.peek("op", ")"):
            if self.peek("name") and self.i + 1 < len(self.toks) and self.toks[self.i + 1] == ("op", "="):
                key = self.take()[1]
                self.take()
                kwargs[key] = self.expression()
            else:
                args.append(self.expression())
            if not self.peek("op", ","):
                break
            self.take()
        self.take("op", ")")
        return args, kwargs


def _parse_expr(src: str, where: str):
    p = _Expr(src, where)
    node = p.expression()
    p.done()
    return node


def _parse(tokens: list, where: str) -> list:
    """tokens → 敘述樹。"""
    root: list = []
    stack: list = [("root", root, None)]

    def body():
        return stack[-1][1]

    for kind, value in tokens:
        if kind == "text":
            body().append(("text", value))
        elif kind == "var":
            body().append(("out", _parse_expr(value, where)))
        else:
            word, _, rest = value.partition(" ")
            rest = rest.strip()
            if word == "if":
                node = ["if", [(_parse_expr(rest, where), [])], None]
                body().append(node)
                stack.append(("if", node[1][0][1], node))
            elif word in ("elif", "else") and stack[-1][0] == "if":
                node = stack.pop()[2]
                if word == "elif":
                    node[1].append((_parse_expr(rest, where), []))
                    stack.append(("if", node[1][-1][1], node))
                else:
                    node[2] = []
                    stack.append(("if-else", node[2], node))
            elif word == "endif":
                if stack[-1][0] not in ("if", "if-else"):
                    raise TemplateError(f"{where}：多了一個 endif")
                stack.pop()
            elif word == "for":
                m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*(?:\s*,\s*[A-Za-z_][A-Za-z0-9_]*)*)\s+in\s+(.+)$", rest)
                if not m:
                    raise TemplateError(f"{where}：for 要寫成 for x in …")
                names = [n.strip() for n in m.group(1).split(",")]
                node = ["for", names, _parse_expr(m.group(2), where), [], None]
                body().append(node)
                stack.append(("for", node[3], node))
            elif word == "else" and stack[-1][0] == "for":
                node = stack.pop()[2]
                node[4] = []
                stack.append(("for-else", node[4], node))
            elif word == "endfor":
                if stack[-1][0] not in ("for", "for-else"):
                    raise TemplateError(f"{where}：多了一個 endfor")
                stack.pop()
            elif word == "include":
                body().append(("include", _parse_expr(rest, where)))
            elif word == "set":
                target, eq, expr = rest.partition("=")
                target = target.strip()
                if not eq or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$", target):
                    raise TemplateError(f"{where}：set 要寫成 set x = …")
                body().append(("set", target.split("."), _parse_expr(expr, where)))
            else:
                raise TemplateError(f"{where}：不支援 {{% {word} %}}（這個版型引擎只收 if／for／set／include）")
    if len(stack) > 1:
        raise TemplateError(f"{where}：{stack[-1][0].split('-')[0]} 沒有結束（少了 end{stack[-1][0].split('-')[0]}）")
    return root


class _Renderer:
    def __init__(self, loader, filters):
        self.loader = loader          # name → 樹（找不到丟 TemplateError）
        self.filters = filters        # name → 函式（dict）
        self.depth = 0

    def lookup(self, scopes, name):
        for scope in reversed(scopes):
            if name in scope:
                return scope[name]
        return UNDEF

    def ev(self, node, scopes):
        op = node[0]
        if op == "const":
            return node[1]
        if op == "name":
            return self.lookup(scopes, node[1])
        if op == "item":
            obj, key = self.ev(node[1], scopes), self.ev(node[2], scopes)
            if isinstance(obj, dict):
                return obj.get(key, UNDEF)
            if isinstance(obj, (list, tuple, str)) and isinstance(key, int) and not isinstance(key, bool):
                try:
                    return obj[key]
                except IndexError:
                    return UNDEF
            return UNDEF
        if op == "slice":
            obj = self.ev(node[1], scopes)
            lo = None if node[2] is None else self.ev(node[2], scopes)
            hi = None if node[3] is None else self.ev(node[3], scopes)
            if isinstance(obj, (list, tuple, str)):
                return obj[lo:hi]
            return UNDEF
        if op == "not":
            return not self.ev(node[1], scopes)
        if op == "and":
            left = self.ev(node[1], scopes)
            return self.ev(node[2], scopes) if left else left
        if op == "or":
            left = self.ev(node[1], scopes)
            return left if left else self.ev(node[2], scopes)
        if op == "cond":
            if self.ev(node[1], scopes):
                return self.ev(node[2], scopes)
            return UNDEF if node[3] is None else self.ev(node[3], scopes)
        if op == "cmp":
            a, b = self.ev(node[2], scopes), self.ev(node[3], scopes)
            how = node[1]
            try:
                if how == "==":
                    return a == b
                if how == "!=":
                    return a != b
                if how == "<":
                    return a < b
                if how == ">":
                    return a > b
                if how == "<=":
                    return a <= b
                if how == ">=":
                    return a >= b
                if how == "in":
                    return a in b
                return a not in b
            except TypeError:
                return False
        if op == "bin":
            a, b = self.ev(node[2], scopes), self.ev(node[3], scopes)
            how = node[1]
            if how == "~":
                return str(a) + str(b)
            try:
                if how == "+":
                    return a + b
                if how == "-":
                    return a - b
                if how == "*":
                    return a * b
                if how == "/":
                    return a / b
                if how == "//":
                    return a // b
                return a % b
            except (TypeError, ZeroDivisionError, ValueError):
                return UNDEF
        if op == "neg":
            v = self.ev(node[1], scopes)
            return -v if isinstance(v, (int, float)) else UNDEF
        if op == "list":
            return [self.ev(n, scopes) for n in node[1]]
        if op == "call":
            target = node[1]
            kwargs = {k: self.ev(v, scopes) for k, v in node[3].items()}
            args = [self.ev(v, scopes) for v in node[2]]
            if target == ("name", "namespace"):
                return dict(*args, **kwargs)
            if target == ("name", "range"):
                ints = [int(a) for a in args]
                return list(range(*ints))
            return UNDEF
        if op == "filter":
            fn = self.filters.get(node[1])
            if fn is None:
                raise TemplateError(f"沒有這個濾器：{node[1]}")
            value = self.ev(node[2], scopes)
            args = [self.ev(v, scopes) for v in node[3]]
            kwargs = {k: self.ev(v, scopes) for k, v in node[4].items()}
            return fn(self, value, *args, **kwargs)
        raise TemplateError(f"看不懂的運算式 {op}")

    def run(self, tree, scopes, out):
        for node in tree:
            op = node[0]
            if op == "text":
                out.append(node[1])
            elif op == "out":
                value = self.ev(node[1], scopes)
                out.append(escape(value))
            elif op == "if":
                for test, body in node[1]:
                    if self.ev(test, scopes):
                        self.run(body, scopes, out)
                        break
                else:
                    if node[2] is not None:
                        self.run(node[2], scopes, out)
            elif op == "for":
                items = self.ev(node[2], scopes)
                if isinstance(items, dict):
                    items = list(items)
                items = list(items) if items is not UNDEF and items is not None else []
                if not items and node[4] is not None:
                    self.run(node[4], scopes, out)
                    continue
                n = len(items)
                for i, item in enumerate(items):
                    scope = {"loop": {"index": i + 1, "index0": i, "first": i == 0, "last": i == n - 1,
                                      "length": n, "revindex": n - i, "revindex0": n - i - 1}}
                    names = node[1]
                    if len(names) == 1:
                        scope[names[0]] = item
                    else:
                        values = list(item) if isinstance(item, (list, tuple)) else []
                        for k, name in enumerate(names):
                            scope[name] = values[k] if k < len(values) else UNDEF
                    self.run(node[3], scopes + [scope], out)
            elif op == "set":
                target, value = node[1], self.ev(node[2], scopes)
                if len(target) == 1:
                    scopes[-1][target[0]] = value
                else:
                    ns = self.lookup(scopes, target[0])
                    if not isinstance(ns, dict):
                        raise TemplateError(f"{target[0]} 不是 namespace()，不能 set {'.'.join(target)}")
                    ns[target[1]] = value
            elif op == "include":
                name = self.ev(node[1], scopes)
                if self.depth > 10:
                    raise TemplateError("include 太多層")
                self.depth += 1
                try:
                    self.run(self.loader(str(name)), scopes, out)
                finally:
                    self.depth -= 1


def _f_runs(r, value, *a, **k):
    return runs_to_html(value if isinstance(value, list) else [])


def _attr(item, name):
    if isinstance(item, dict):
        return item.get(name, UNDEF)
    return UNDEF


def _f_selectattr(r, value, name, *test):
    out = []
    for item in value or []:
        v = _attr(item, name)
        if test and test[0] in ("equalto", "eq", "==", "sameas"):
            ok = v == (test[1] if len(test) > 1 else None)
        else:
            ok = bool(v)
        if ok:
            out.append(item)
    return out


def _f_rejectattr(r, value, name, *test):
    keep = _f_selectattr(r, value, name, *test)
    return [item for item in value or [] if not any(item is k for k in keep)]


def _f_map(r, value, *args, attribute=None, default=None):
    if attribute is not None:
        out = []
        for item in value or []:
            v = _attr(item, attribute)
            out.append(default if v is UNDEF and default is not None else v)
        return out
    if args:
        fn = r.filters.get(args[0])
        if fn is None:
            raise TemplateError(f"沒有這個濾器：{args[0]}")
        return [fn(r, item, *args[1:]) for item in value or []]
    return list(value or [])


def _f_join(r, value, d="", attribute=None):
    items = list(value or [])
    if attribute is not None:
        items = [_attr(i, attribute) for i in items]
    return Markup(str(escape(d)).join(str(escape(i)) for i in items))


def _f_format(r, value, *args, **kwargs):
    return str(value) % (kwargs or tuple(args))


def _f_default(r, value, default="", boolean=False):
    if value is UNDEF or boolean and not value:
        return default
    return value


FILTERS = {
    "runs": _f_runs,
    "selectattr": _f_selectattr,
    "rejectattr": _f_rejectattr,
    "map": _f_map,
    "join": _f_join,
    "list": lambda r, v, *a: list(v) if v is not UNDEF and v is not None else [],
    "format": _f_format,
    "length": lambda r, v: len(v) if v is not UNDEF and v is not None else 0,
    "count": lambda r, v: len(v) if v is not UNDEF and v is not None else 0,
    "default": _f_default,
    "d": _f_default,
    "upper": lambda r, v: str(v).upper(),
    "lower": lambda r, v: str(v).lower(),
    "trim": lambda r, v: str(v).strip(),
    "first": lambda r, v: next(iter(v), UNDEF) if v else UNDEF,
    "last": lambda r, v: list(v)[-1] if v else UNDEF,
    "safe": lambda r, v: Markup(str(v)),
    "e": lambda r, v: escape(v),
    "escape": lambda r, v: escape(v),
    "string": lambda r, v: str(v),
    "int": lambda r, v, d=0: int(v) if str(v).strip().lstrip("-").isdigit() else d,
}


def runs_to_html(runs: list) -> Markup:
    """顏色 run → 行內標記（原 artifact_html.runs_to_html）：作者選的顏色也放進 --ink，深色模式的版型才調得亮。"""
    out: list = []
    for run in runs:
        text = html.escape(run.text).replace("  ", " &nbsp;")
        if not text:
            continue
        if run.bold:
            text = f"<strong>{text}</strong>"
        if run.italic:
            text = f"<em>{text}</em>"
        if run.color:
            ink = html.escape(run.color, quote=True)
            text = f'<span style="--ink:{ink};color:var(--ink)">{text}</span>'
        out.append(text)
    return Markup("".join(out) or "&nbsp;")


def render_layout(loader, name: str, context: dict) -> str:
    """版型 name（例 letter.html.j2）＋ context → 一頁 HTML。loader(name) 回原始文字（找不到回 None）。"""
    cache: dict = {}

    def tree(n: str):
        if n not in cache:
            src = loader(n)
            if src is None:
                raise TemplateError(f"找不到版型檔：{n}")
            cache[n] = _parse(_lex(src, n), n)
        return cache[n]

    out: list = []
    _Renderer(tree, FILTERS).run(tree(name), [dict(context)], out)
    return "".join(out)


class _DateView(dict):
    """版型裡的日期：{{ doc.entry_date.day }} 取得到、{{ doc.entry_date }} 印出 YYYY-MM-DD。"""

    def __str__(self):
        return "%04d-%02d-%02d" % (self["year"], self["month"], self["day"])


def doc_context(doc: RenderedDoc) -> dict:
    """RenderedDoc → 版型看到的 doc（只有 dict 與 list）。"""
    def fld(f: RenderedField) -> dict:
        return {"id": f.id, "label": f.label, "kind": f.kind, "color": f.color,
                "chips": [{"label": c.label, "selected": c.selected} for c in f.chips],
                "lines": f.lines, "numbered": f.numbered, "plain": f.plain, "author": f.author,
                "is_empty": f.is_empty}

    d = doc.entry_date
    return {
        "entry_id": doc.entry_id, "title": doc.title,
        "entry_date": _DateView(year=d.year, month=d.month, day=d.day),
        "date_display": doc.date_display, "weekday": doc.weekday, "template_name": doc.template_name,
        "theme": doc.theme, "layout": doc.layout,
        "sections": [{"id": s.id, "title": s.title, "color": s.color, "icon": s.icon,
                      "fields": [fld(f) for f in s.fields], "is_empty": s.is_empty} for s in doc.sections],
        "closing_lines": doc.closing_lines, "word_count": doc.word_count, "palette": list(doc.palette),
        "closing_label": doc.closing_label, "has_closing": doc.has_closing,
        "plain_text": doc.to_plain_text(),
    }


def theme_context(t: Theme) -> dict:
    out = asdict(t)
    out["tags"] = list(t.tags)
    return out
