"""📔 日記（維護者自己的每日日記程式的 SYNOX 版）：挑一個題組、多半用勾的就寫完，
輸出一頁 HTML 或一張像日記本內頁的卡片（SVG）。

從原專案 1:1 搬來（docs/sources.md）：題組、版型、分類與挑題組的規則、寫入的合併規則（fill／append／overwrite、
AI 整理一律標明並附原文）、歷史版本、垃圾桶、整份備份、匯出匯入、設定、起始組合、輸出（HTML 版型與卡片）、
畫圖用的 prompt（沒有 AI 的那一套）。為了 SYNOX 的 pack 契約改寫的地方：
- 原本的 SQLite／data/ 資料夾 → SYNOX 保管箱（pack.store.of(user)，密文、伺服器版每人一份）；
- 原本靠 pydantic／Jinja2 → 只用標準函式庫：題組照原本的 schema 自己檢查，版型用下面的「小 Jinja」（只收原本版型用到的語法）；
- 原本 FastAPI 的網址與命令列 → /diary_* 指令（AI 的工具 diary__*）；檔案寫在使用者自己的資料夾、傳給他之後就刪。
0.2.0 的積木模型（schema 2）已經是現役：題組拆成可重用的積木、題組變成「用哪幾塊、照什麼順序」的組合，
**一天只有一篇**，裡面是排好順序的積木實例；第一次打開一本舊（schema 1）日記本時就地升級（先整本備份再轉，見 engine/convert.py、engine/book.py 的 _migrate_if_needed）。
輸出（4 版型、卡片、選單、挑組合）跟 0.1.0 逐位元組一樣——內建 41 個組合展開回舊題組的形狀給畫圖用（engine/blocks.py），所以版型與卡片一個字都不用改。
每個人的資料：
  diary（主檔）  {"schema"（2）, "entries"（一天一篇、積木實例）, "revisions", "next_entry", "next_revision", "entry_alias"}
  diary.setup     {"preferences", "templates"（組合）, "blocks"（自己做的積木）, "hidden_templates", "hidden_blocks", "layouts", "hidden_layouts", "seeded", "backups", "vocab"}
  diary.backup-<槽>        整份備份；diary.backup-<槽>-setup  升級前的設定檔
這個檔是整個工具的薄入口（pack.json python.package=true）：
  engine/   不認識 SYNOX 的純邏輯（積木、組合、詞彙表、分類、文字、文件、卡片、小樣板、設定、日記本、遷移）
  bridge/   指令表（Diary）：一次指令 → 這個人的 Book ＋每個動作；appwire 把讀與動作掛到畫面
  pack.py   install() 把指令掛到 SYNOX 上；檔案只寫在使用者自己的資料夾、傳完就刪。
0.1.0 的單檔版本在 git 歷史裡。積木編輯那幾個指令（compose、block_add…）是 Phase 3（3A）。
"""

from __future__ import annotations

import json
import os

from isdtelekit.core.registry import DANGER, WRITE, Field
from synox.packs import kit

from .engine import clock
from .engine import blocks as blocks_mod
from .engine import vocab as vocab_mod
from .engine.errors import DiaryError
from .engine.templates import (AUTHORS, EXPORTS, FORMATS, MERGES, PAPERS, PRESETS, REFLECTIONS, STRUCTURES,
                               parse_template)
from .engine.document import Entry, build_document
from .engine.card import render_document_svg
from .engine.taxonomy import STYLES, categories, suggest
from .engine.book import Book, EXPORT_FORMAT, is_export, recovery_template
from .bridge.diary import Diary
from .bridge import appwire

_base_now = clock.now            # 原本的 datetime.now()（名字綁定）


def now():
    """現在時間。測試用 `module.now = ...`（這個模組的全域）把時間固定住；install 直接呼叫，
    引擎（Book）與橋接（Diary）經 clock.now() 轉接到這裡（見 engine/clock.py、下面的 _host_now）。"""
    return _base_now()


def _host_now():
    return now()                 # 讀這個模組的 now（測試換得掉），一次普通的函式呼叫，不碰模組表、不用反射


clock.now = _host_now            # 引擎／橋接呼叫 clock.now() → 轉接到 pack.now


# ── 內建內容（pack 資料夾的 content/：題組、版型、起始組合、挑題組的規則） ─────────────────
# 讀檔的東西全集中在 pack.py（引擎不碰檔案）：Content 讀自己 pack 資料夾的 content/，唯讀、讀一次就快取。
class Content:
    """pack 附的內建內容（唯讀，讀一次就快取）。"""

    def __init__(self, folder: str):
        self.folder = folder
        self._text: dict = {}
        self._templates = None
        self._blocks_raw = None
        self._block_sections = None
        self._migrate = None
        self._vocab_eff = None

    def text(self, rel: str) -> str | None:
        if rel not in self._text:
            path = os.path.join(self.folder, *rel.split("/"))
            try:
                with open(path, "r", encoding="utf-8-sig", newline="") as f:
                    self._text[rel] = f.read()
            except OSError:
                self._text[rel] = None
        return self._text[rel]

    def listing(self, sub: str) -> list:
        try:
            return sorted(os.listdir(os.path.join(self.folder, sub)))
        except OSError:
            return []

    def vocab_eff(self) -> dict:
        """內建詞彙表（合併後的；內建內容不帶使用者自己加的，所以 merge 空的即可）。給積木解 `{"set": id}`。"""
        if self._vocab_eff is None:
            self._vocab_eff = vocab_mod.merge(vocab_mod.load_vocab(self.json("vocab.json", {})), {})
        return self._vocab_eff

    def blocks_raw(self) -> dict:
        """{積木 id: 原始 dict}（內建積木；壞掉的跳過）。"""
        if self._blocks_raw is None:
            found = {}
            for name in self.listing("blocks"):
                if not name.endswith(".json"):
                    continue
                try:
                    raw = json.loads(self.text(f"blocks/{name}") or "")
                    raw.setdefault("id", name[:-5])
                    blocks_mod.block_meta(raw, self.vocab_eff())
                except ValueError:
                    continue
                found[raw["id"]] = raw
            self._blocks_raw = found
        return self._blocks_raw

    def block_sections(self) -> dict:
        """{積木 id: Section}（load_blocks 的結果；給組合展開用）。"""
        if self._block_sections is None:
            self._block_sections = blocks_mod.load_blocks(self.blocks_raw(), self.vocab_eff())
        return self._block_sections

    def migrate(self) -> dict:
        """凍結的對照表 content/migrate/v1.json（組合展開回原本段落／題目 id 用）。"""
        if self._migrate is None:
            self._migrate = self.json("migrate/v1.json", {})
        return self._migrate

    def templates(self) -> dict:
        """{id: 舊題組形狀的 dict}（內建組合，展開回有 `sections` 的形狀給畫圖用；壞掉的跳過）。

        內建的 `content/templates/*.json` 是**組合**（新格式，CONTRACT 2.2）：用 blocks＋凍結對照表 v1.json 展開回
        0.1.0 的題組，逐位元組一樣（gen_diary_blocks.py 驗證過）。這樣下游（all_templates、get_template、畫圖、suggest）
        完全不用改。舊格式（有 `sections`、沒 `blocks`）的檔照原樣收，相容分享出去的舊題組 JSON。"""
        if self._templates is None:
            found = {}
            sections = self.block_sections()
            veff = self.vocab_eff()
            migrate = self.migrate()
            for name in self.listing("templates"):
                if not name.endswith(".json"):
                    continue
                try:
                    raw = json.loads(self.text(f"templates/{name}") or "")
                    raw.setdefault("id", name[:-5])
                    if "blocks" in raw and "sections" not in raw:
                        raw = blocks_mod.expand_to_template_dict(raw, sections, veff, migrate.get(raw["id"]))
                    parse_template(raw)
                except (ValueError, KeyError):
                    continue
                found[raw["id"]] = raw
            self._templates = found
        return self._templates

    def layout_ids(self) -> list:
        return [n[:-len(".html.j2")] for n in self.listing("layouts")
                if n.endswith(".html.j2") and not n.startswith("_")]

    def json(self, rel: str, default):
        try:
            value = json.loads(self.text(rel) or "")
        except ValueError:
            return default
        return value


class _Held:
    def __init__(self, lock):
        self.lock = lock

    def __enter__(self):
        if self.lock is not None:
            self.lock.acquire()

    def __exit__(self, *exc):
        if self.lock is not None:
            self.lock.release()


def _write_own(path: str, data: str) -> None:
    """pack 唯一寫檔的地方：path 一定是 pack.path_of(user, ...) 給的（這個人自己的資料夾底下）。"""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(data)


def _read_own(path: str) -> str | None:
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DiaryError("匯入的檔案要是 UTF-8 的 JSON。") from None


def _cleanup(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _yes(value) -> bool:
    return str(value or "").strip().lower() in ("1", "yes", "y", "true", "on", "是", "要", "好")


def install(app, pack):
    g = pack.group
    content = Content(os.path.join(pack.manifest.folder, "content"))

    def locked(user):
        """這個人的日記本整段持鎖（讀 → 改 → 存主檔與設定兩份；SYNOX 的 PackStore 每人一把 RLock）。"""
        return _Held(getattr(pack.store.of(user), "lock", None))

    def book_of(user, *, seed=True) -> Book:
        return Book(pack.store.of(user), content, seed=seed)

    def run(api, chat_id, user, fn, *, seed=True):
        """拿這個人的日記本 → 做 → 存 → 回一句話。DiaryError 回那一句、什麼都不存。"""
        with locked(user):
            book = book_of(user, seed=seed)
            try:
                out = fn(Diary(book))
            except DiaryError as e:
                api.send_message(chat_id, "❌ " + str(e))
                return None
            book.commit()
        api.send_message(chat_id, out[1])
        return out

    def simple(method, *names, seed=True):
        """把 values 裡這幾個欄位照順序交給 Diary 的那個動作。"""
        def handler(api, chat_id, user, values):
            def go(d):
                fn = method
                return fn(d, *[values.get(n, "") for n in names])
            run(api, chat_id, user, go, seed=seed)
        return handler

    def send_files(api, chat_id, user, files, caption):
        for name, text in files:
            path = pack.path_of(user, name)       # data: user：每個人自己的資料夾
            _write_own(path, text)
            try:
                api.send_document(chat_id, path, caption=caption)
            finally:
                _cleanup(path)

    # ── 寫 ───────────────────────────────────────────────────────
    def jot(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.put(date_="today", template="jot", payload_raw=values["text"], merge="fill"))

    def put(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.put(
            date_=values["date"], template=values["template"], payload_raw=values["answers"],
            merge=values.get("merge") or "fill", fmt=values.get("format") or "plain"))

    def put_ai(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.put(
            date_=values["date"], template=values["template"], payload_raw=values["answers"], merge="fill",
            author="ai"))

    def overwrite(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.put(
            date_=values["date"], template=values["template"], payload_raw=values["answers"], merge="fill",
            overwrite=values["fields"], author=values.get("author") or "user"))

    # ── 讀 ───────────────────────────────────────────────────────
    def show(api, chat_id, user, values):
        def go(d):
            day = values.get("date", "")
            if day.strip().lstrip("#").isdigit() and not values.get("id") and len(day.strip().lstrip("#")) < 6:
                return d.show(id=day)            # /diary_show 12 ＝ 看 #12
            return d.show(id=values.get("id"), date_=day or "today", template=values.get("template"))
        run(api, chat_id, user, go)

    def templates(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.templates(
            structure=values.get("structure", ""), reflection=values.get("reflection", ""),
            flow=values.get("flow", ""), tag=values.get("tag", "")))

    def template(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.templates(tid=values["template"], brief=False))

    def suggest_(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.suggest(values["text"], int(values.get("limit") or 5)))

    def list_(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.list_(int(values.get("n") or 14)))

    def settings(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.settings(values.get("key", "")))

    # ── 輸出 ─────────────────────────────────────────────────────
    def export(api, chat_id, user, values):
        with locked(user):
            book = book_of(user)
            try:
                result, text, files = Diary(book).export(
                    id=values.get("id"), date_=values.get("date"), template=values.get("template"),
                    fmt=values.get("format") or "both", layout=values.get("layout"), theme=values.get("theme"),
                    width=values.get("width"), paper=values.get("paper"), gift_cover=_yes(values.get("gift")),
                    gift_message=values.get("gift_message", ""))
            except DiaryError as e:
                api.send_message(chat_id, "❌ " + str(e))
                return
            book.commit()
        send_files(api, chat_id, user, files, "📔 " + text)
        hint = ("頁面用瀏覽器打開（可以列印成 PDF）；卡片是 SVG（要 PNG：瀏覽器打開後截圖，或用 SYNOX 網頁存成圖片）。"
                if len(files) > 1 or files and files[0][0].endswith(".svg") else "用瀏覽器打開，可以列印成 PDF。")
        api.send_message(chat_id, f"📔 {text}\n{hint}")

    def export_all(api, chat_id, user, values):
        kit.require_human()                     # 整本日記：只給本人，不給 AI、排程
        with locked(user):
            book = book_of(user)
            doc = book.export_all()
            book.commit()
        stamp = now().strftime("%Y%m%d-%H%M%S")
        send_files(api, chat_id, user, [(f"journal-export-{stamp}.json", json.dumps(doc, ensure_ascii=False, indent=2))],
                   "📔 整本日記（日記＋題組＋版型＋設定）")
        api.send_message(chat_id, f"📔 匯出了 {len(doc['entries'])} 篇日記、{len(doc['templates'])} 個題組。"
                                  f"這個檔沒有加密：存到你自己的地方，不要轉給別人。")

    def importer(replace):
        def handler(api, chat_id, user, values):
            kit.require_human()
            path = pack.path_of(user, "import.json")

            def go(d):
                text = _read_own(path)
                if text is None:
                    raise DiaryError("找不到要匯入的檔：把「匯出全部」的 JSON 放在你自己的日記資料夾，檔名叫 import.json，再打一次。"
                                     "（/diary_setup 會說資料夾在哪）")
                try:
                    doc = json.loads(text)
                except ValueError:
                    raise DiaryError("import.json 不是 JSON。") from None
                counts = d.book.import_all(doc, replace=replace)
                return counts, (f"匯入了 {counts['entries']} 篇日記（跳過 {counts['skipped_entries']} 篇已經有的或讀不懂的）、"
                                f"{counts['templates']} 個題組、{counts['layouts']} 個版型。匯入前的樣子備份了一份。")
            if run(api, chat_id, user, go) is not None:
                _cleanup(path)
        return handler

    def setup(api, chat_id, user, values):
        def go(d):
            result, text = d.setup_status()
            folder = pack.path_of(user)
            result["files"] = folder
            return result, text + f"\n匯入用的資料夾：{folder}"
        run(api, chat_id, user, go)

    def tpl_rm(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.tpl_rm(values["template"], _yes(values.get("force"))))

    def blocks(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.blocks(
            block=values.get("block", ""), step=values.get("step", ""), tag=values.get("tag", ""),
            q=values.get("q", ""), own=values.get("own", "")))

    def block_save(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.block_save(
            json_raw=values.get("json", ""), frm=values.get("from", ""), bid=values.get("id", ""),
            title=values.get("title", "")))

    def block_delete(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.block_delete(values["block"], _yes(values.get("force"))))

    def image_prompt_(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.image_prompt(
            id=values.get("id"), date_=values.get("date"), template=values.get("template"), style=values.get("style")))

    # ── 積木編輯（Phase 3；CONTRACT 5–7）──────────────────────────────
    def compose(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.compose(
            date_=values.get("date"), text=values.get("text", ""), template=values.get("template") or None,
            pending=_yes(values.get("pending"))))

    def answer_set(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.answer_set(
            no=values.get("no"), field=values.get("field", ""), value=values.get("value", ""),
            date_=values.get("date"), row=values.get("row") or None, mode=values.get("mode") or "replace",
            author=values.get("author") or "me"))

    def rewrite(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.rewrite(
            no=values.get("no"), answers_raw=values.get("answers", ""), date_=values.get("date"),
            source=values.get("source") or None))

    def text_replace(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.text_replace(
            find=values.get("find", ""), replace=values.get("replace", ""), no=values.get("no", ""),
            scope=values.get("scope") or "block", date_=values.get("date"), dry=_yes(values.get("dry"))))

    def undo_(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.undo())

    def block_add(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.block_add(
            block=values.get("block"), date_=values.get("date"), at=values.get("at") or None,
            title=values.get("title") or None, text=values.get("text") or None))

    def block_rm(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.block_rm(no=values.get("no"), date_=values.get("date")))

    def block_move(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.block_move(no=values.get("no"), to=values.get("to"),
                                                       date_=values.get("date")))

    def block_repeat(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.block_repeat(no=values.get("no"), date_=values.get("date"),
                                                        count=values.get("count") or 1))

    def color_set(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.color_set(no=values.get("no"), color=values.get("color"),
                                                     field=values.get("field", ""), date_=values.get("date")))

    def emoji_set(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.emoji_set(no=values.get("no"), emoji=values.get("emoji"),
                                                     date_=values.get("date")))

    def theme_set(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.theme_set(theme=values.get("theme"), date_=values.get("date")))

    def layout_set(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.layout_set(layout=values.get("layout"), date_=values.get("date")))

    def show_source(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.show_source(date_=values.get("date"), no=values.get("no", "")))

    def preview(api, chat_id, user, values):
        run(api, chat_id, user, lambda d: d.preview(date_=values.get("date"), layout=values.get("layout"),
                                                   theme=values.get("theme"), numbers=values.get("numbers")))

    date_field = Field("date", "哪一天（YYYY-MM-DD、today、yesterday）", required=True)
    tpl_field = Field("template", "題組 id（/diary_templates 看）", required=True)

    kit.command(g, "jot", jot, "隨手記一則：直接打字，記進今天的「隨手記」（接在之前那幾則後面，不蓋掉）",
                default=True, effect=WRITE, fields=[Field("text", "要記的話", required=True)])
    kit.command(g, "put", put, "把作者自己的話寫進某一天、某個題組（只填空著的題目；直接打字＝寫進第一題）",
                effect=WRITE, positional=3, fields=[
                    date_field, tpl_field,
                    Field("answers", "要記的話（直接打字＝寫進第一題）或 JSON：{\"answers\": {\"題目 id\": 答案}, \"title\": \"\", \"closing\": \"\"}",
                          required=True),
                    Field("merge", "已經有答案的題目：fill＝不動（預設）、fields＝換成新的、append＝接在後面", choices=MERGES),
                    Field("format", "文字是純文字（plain，預設）還是編輯器的 HTML（html）", choices=FORMATS)])
    kit.command(g, "put_ai", put_ai, "AI 替作者整理的版本：標「AI 整理」、附作者原文，不蓋作者寫的",
                effect=WRITE, positional=3, fields=[
                    date_field, tpl_field,
                    Field("answers", "JSON：{\"answers\": {…}, \"source_text\": \"作者原文（必填）\", \"sources\": {\"題目 id\": \"原文\"}}",
                          required=True)])
    kit.command(g, "overwrite", overwrite, "換掉已經寫過的幾題（只動點名的題目）", effect=DANGER, positional=5, fields=[
        date_field, tpl_field,
        Field("fields", "要換掉的題目 id，逗號分開（或 all）", required=True),
        Field("author", "user（作者的話）或 ai（AI 整理，JSON 要附 source_text）", required=True, choices=AUTHORS),
        Field("answers", "JSON：{\"answers\": {\"題目 id\": 新答案}}", required=True)])
    kit.command(g, "show", show, "某一天寫了什麼（每一篇的純文字；給編號＝看那一篇）", positional=2, fields=[
        Field("date", "哪一天（YYYY-MM-DD、today、yesterday；或日記編號）", default="today"),
        Field("template", "只看這個題組的那一篇"), Field("id", "日記編號")])
    kit.command(g, "list", list_, "最近寫過的日記（只有日期、題組、字數、編號）",
                fields=[Field("n", "幾篇（預設 14）", check=kit.positive_int)])
    kit.command(g, "templates", templates, "有哪些題組（名稱、什麼時候用、幾分鐘、分類；可以篩）", positional=0, fields=[
        Field("structure", "結構：one-part、three-part、n-part（逗號分開＝其中之一）"),
        Field("reflection", "反思層級：none、reflection、devotional、prayer（逗號分開＝其中之一）"),
        Field("flow", "走過這些步驟：events、scripture、reflection、prayer…（逗號分開＝都要有）"),
        Field("tag", "標籤（逗號分開＝其中之一）")])
    kit.command(g, "template", template, "一個題組的每一題（題型、選項、填空格數、每一題怎麼填）", fields=[tpl_field])
    kit.command(g, "suggest", suggest_, "替一段話挑題組（照規則、說出為什麼；不呼叫模型）", positional=1, fields=[
        Field("text", "使用者寫的那段話", required=True), Field("limit", "最多幾個（1–20）", check=kit.positive_int)])
    kit.command(g, "categories", simple(Diary.categories),
                "分類：結構、反思層級、步驟、分組、標籤各有哪些題組（照分類挑用）")
    kit.command(g, "layouts", simple(Diary.layouts), "輸出版型有哪些")
    kit.command(g, "themes", simple(Diary.themes), "紙張顏色有哪些")
    kit.command(g, "export", export, "做成一頁 HTML ＋ 一張卡片 SVG，傳給你（照現在存的內容重新畫）",
                positional=2, fields=[
                    Field("date", "哪一天（YYYY-MM-DD、today、yesterday）"), Field("template", "題組 id"),
                    Field("id", "日記編號（給了就不用日期、題組）"),
                    Field("format", "both＝HTML＋卡片（預設）、html、card", choices=EXPORTS),
                    Field("layout", "版型（/diary_layouts）"), Field("theme", "紙張顏色（/diary_themes）"),
                    Field("width", "卡片寬度 480–2400", check=kit.positive_int),
                    Field("paper", "卡片的紙：ruled、grid、plain、dotted", choices=PAPERS),
                    Field("gift", "加上可翻開的封面（yes／no）"), Field("gift_message", "封面上的一句話")])
    kit.command(g, "image_prompt", image_prompt_, "從那一篇做一段畫圖用的 prompt（中英各一段；照原文、不呼叫模型）",
                positional=2, fields=[Field("date", "哪一天"), Field("template", "題組 id"), Field("id", "日記編號"),
                                      Field("style", "畫風：" + "、".join(STYLES), choices=tuple(STYLES))])
    kit.command(g, "title", simple(Diary.set_title, "id", "title"), "替一篇取標題（空的＝清掉）", effect=WRITE,
                positional=2, fields=[Field("id", "日記編號", required=True, check=kit.positive_int), Field("title", "標題")])
    kit.command(g, "switch", simple(Diary.switch, "id", "template"),
                "替一篇換題組（答案一個都不刪；新題組沒有的題目先藏起來，換回去就出現）", effect=WRITE,
                fields=[Field("id", "日記編號", required=True, check=kit.positive_int), tpl_field])
    kit.command(g, "rm", simple(Diary.rm, "id"), "刪掉一篇（進垃圾桶，救得回來）", effect=DANGER,
                fields=[Field("id", "日記編號（/diary_list 看）", required=True, check=kit.positive_int)])
    kit.command(g, "tidy", simple(Diary.tidy), "清掉完全空白的日記（進垃圾桶）", effect=WRITE)
    kit.command(g, "history", simple(Diary.history, "id"), "一篇的歷史版本（存壞了可以放回去）",
                fields=[Field("id", "日記編號", required=True, check=kit.positive_int)])
    kit.command(g, "restore", simple(Diary.restore, "revision"), "把一篇放回某個歷史版本（換掉的那一份也會留一版）",
                effect=WRITE, fields=[Field("revision", "版本號（/diary_history 看）", required=True, check=kit.positive_int)])
    kit.command(g, "trash", simple(Diary.trash), "垃圾桶：刪掉的日記")
    kit.command(g, "undelete", simple(Diary.undelete, "id"), "從垃圾桶救回一篇", effect=WRITE,
                fields=[Field("id", "日記編號（/diary_trash 看）", required=True, check=kit.positive_int)])
    kit.command(g, "purge", simple(Diary.purge, "id"), "從垃圾桶永久刪除一篇（連歷史版本，救不回來）", effect=DANGER,
                fields=[Field("id", "日記編號（/diary_trash 看）", required=True, check=kit.positive_int)])
    kit.command(g, "backups", simple(Diary.backups), "整本日記的備份與狀態（幾篇、幾份歷史、垃圾桶幾篇）")
    kit.command(g, "backup", simple(Diary.backup), "現在備份一份整本日記（手動的不會被自動清掉）", effect=WRITE)
    kit.command(g, "backup_restore", simple(Diary.backup_restore, "name"), "整本日記還原成某一份備份（還原前先備份一份）",
                effect=DANGER, fields=[Field("name", "備份名稱（/diary_backups 看）", required=True)])
    kit.command(g, "backup_rm", simple(Diary.backup_rm, "name"), "刪掉一份備份", effect=DANGER,
                fields=[Field("name", "備份名稱（/diary_backups 看）", required=True)])
    kit.command(g, "export_all", export_all, "匯出整本日記（日記＋題組＋版型＋設定）成一個 JSON 檔，傳給你", ai=False)
    kit.command(g, "import", importer(False), "匯入「匯出全部」的 JSON（合併：只會增加，不會蓋掉）", effect=WRITE, ai=False)
    kit.command(g, "import_replace", importer(True), "匯入並取代：現有的日記先進垃圾桶，再放進匯入的", effect=DANGER, ai=False)
    kit.command(g, "tpl_save", simple(Diary.tpl_save, "json"), "新增或修改一個題組（給整個題組的 JSON）", effect=WRITE,
                fields=[Field("json", "題組 JSON（格式見 /diary_template 與 README）", required=True)])
    kit.command(g, "tpl_rm", tpl_rm, "刪掉一個題組（還有日記在用要加 force=yes；日記不會不見）", effect=DANGER,
                fields=[tpl_field, Field("force", "還有日記在用也刪（yes）")])
    kit.command(g, "tpl_restore", simple(Diary.tpl_restore, "template"),
                "把一個內建題組放回來（或還原成內建的版本；預設沒出現的也從這裡拿）", effect=WRITE, fields=[tpl_field])
    kit.command(g, "blocks", blocks, "有哪些積木（可以篩）；給 block＝那一塊的每一題", positional=0, fields=[
        Field("block", "只看這一塊積木的每一題（積木 id）"),
        Field("step", "步驟：events、scripture、prayer…（逗號分開＝其中之一）"),
        Field("tag", "標籤（逗號分開＝其中之一）"), Field("q", "搜尋 id 或標題"),
        Field("own", "只看自己做的（yes）")])
    kit.command(g, "block_save", block_save, "新增或修改自己的積木（給整塊積木的 JSON），或 from=複製一塊成自己的",
                effect=WRITE, fields=[
                    Field("json", "積木 JSON（格式見 /diary_blocks 與 README）"),
                    Field("from", "複製這一塊積木（內建的也行）成自己的"),
                    Field("id", "新積木的 id（複製時必填）"), Field("title", "新積木的標題")])
    kit.command(g, "block_delete", block_delete, "刪掉一塊自己的積木（內建的＝藏起來；還有日記或組合在用要 force=yes）",
                effect=DANGER, fields=[
                    Field("block", "積木 id（/diary_blocks 看）", required=True),
                    Field("force", "還有日記或組合在用也刪（yes）")])
    kit.command(g, "block_restore", simple(Diary.block_restore, "block"),
                "把一塊內建積木放回來（或還原成內建的版本）", effect=WRITE,
                fields=[Field("block", "積木 id", required=True)])
    kit.command(g, "layout_rm", simple(Diary.layout_rm, "layout"), "刪掉一個版型", effect=DANGER,
                fields=[Field("layout", "版型 id", required=True)])
    kit.command(g, "layout_restore", simple(Diary.layout_restore, "layout"), "把一個內建版型放回來", effect=WRITE,
                fields=[Field("layout", "版型 id", required=True)])
    kit.command(g, "vocab", simple(Diary.vocab, "kind"),
                "詞彙表：心情、標籤、步驟、反思層級、選項組、墨水色、圖示、人名（給 kind 看那一類）",
                fields=[Field("kind", "哪一類（moods、tags、steps、reflection、option_sets、pens、emoji、people；不給＝摘要）")])
    kit.command(g, "vocab_add", simple(Diary.vocab_add, "kind", "value", "alias"),
                "詞彙表加一個詞（心情、標籤、選項組、墨水色、圖示、人名）", effect=WRITE, positional=2, fields=[
                    Field("kind", "哪一類（moods、tags、option_sets、pens、emoji、people）", required=True),
                    Field("value", "要加的詞（people＝對的寫法；option_sets＝JSON；pens＝「#hex 名字」）", required=True),
                    Field("alias", "people 專用：聽錯的寫法（逗號分開）")])
    kit.command(g, "vocab_rm", simple(Diary.vocab_rm, "kind", "value"),
                "詞彙表拿掉一個詞（內建的＝藏起來；還有積木在用的選項組不能拿）", effect=WRITE, fields=[
                    Field("kind", "哪一類（moods、tags、option_sets、pens、emoji、people）", required=True),
                    Field("value", "要拿掉的詞（pens＝#hex、option_sets＝id、people＝名字）", required=True)])
    kit.command(g, "settings", settings, "每一個設定：現在的值、預設、是什麼、怎麼寫",
                fields=[Field("key", "只看這一個設定")])
    kit.command(g, "settings_set", simple(Diary.settings_set, "key", "value"),
                "改一個設定（預設題組、版型、幾點換日、顏色…；default＝放回內建）", effect=WRITE, fields=[
                    Field("key", "設定名（/diary_settings 看全部）", required=True),
                    Field("value", "新的值（default＝放回內建）", required=True)])
    kit.command(g, "setup", setup, "這份日記的狀態：起始組合、幾個題組、幾篇、還沒拿出來的內建題組")
    kit.command(g, "setup_init", simple(Diary.setup_init, "preset", seed=False),
                "挑起始題組：generic＝不談信仰的幾個、devotional＝靈修（只加不刪）", effect=WRITE,
                fields=[Field("preset", "generic 或 devotional", required=True, choices=PRESETS)])

    # ── 積木編輯指令（Phase 3；CONTRACT 7.3）──────────────────────────
    date_opt = Field("date", "哪一天（YYYY-MM-DD、today、yesterday；不給＝今天，可補寫昨天）")
    no_field = Field("no", "第幾塊（2、②、(21)，或 積木id#第幾個，或 closing）", required=True)
    kit.command(g, "compose", compose, "把今天的原文照規則分成幾塊、放進這一篇（不呼叫模型）；pending=yes＝標成等 AI 整理",
                effect=WRITE, positional=0, fields=[
                    date_opt, Field("text", "先接上這段原文（選填）"),
                    Field("template", "順便套這個組合（選填）"),
                    Field("pending", "標成等 AI 整理（yes／no）")])
    kit.command(g, "answer_set", answer_set, "改某一塊的某一題（或清單的某一行）；結語＝no=closing field=text",
                effect=WRITE, positional=3, fields=[
                    no_field, Field("field", "題目 id，或 1、2…＝第幾題", required=True),
                    Field("value", "新的內容（- ＝清掉）", required=True), date_opt,
                    Field("row", "清單的第幾行（從 1 開始）"),
                    Field("mode", "replace（預設）或 append（接在後面）"),
                    Field("author", "me（作者的話，預設）或 ai（AI 的措辭，會標記）")])
    kit.command(g, "rewrite", rewrite, "AI 把一塊整理好：標「AI 整理」、作者原本的留著、原文不動", effect=WRITE,
                positional=1, fields=[
                    no_field, Field("answers", 'JSON：{"題目 id": 答案}', required=True), date_opt,
                    Field("source", "這一塊對應原文的第幾段（選填）")])
    kit.command(g, "text_replace", text_replace, "換字（一次最多 5 處）；scope block（要 no）／entry／source；dry=yes 只看不改",
                effect=WRITE, positional=2, fields=[
                    Field("find", "想換掉的字", required=True), Field("replace", "換成什麼（空＝刪掉）"),
                    Field("no", "scope=block 時要給：第幾塊"), Field("scope", "block（預設）、entry、source"),
                    date_opt, Field("dry", "只看不改（yes）")])
    kit.command(g, "undo", undo_, "把最近一次對日記的寫入還原（可以連按，最多 20 次）", effect=WRITE)
    kit.command(g, "block_add", block_add, "加一塊：block＝積木 id 或步驟名字；at＝放在第幾個；text＝順便寫進第一題",
                effect=WRITE, positional=1, fields=[
                    Field("block", "積木 id 或步驟名字（/diary_blocks 看）", required=True), date_opt,
                    Field("at", "放在第幾個（預設最後）"), Field("title", "這一次用的標題（選填）"),
                    Field("text", "順便寫進第一題（選填）")])
    kit.command(g, "block_rm", block_rm, "把一塊從這一天拿掉（undo／歷史版本救得回來）", effect=DANGER,
                positional=1, fields=[no_field, date_opt])
    kit.command(g, "block_move", block_move, "把一塊搬到第 to 個", effect=WRITE, positional=2, fields=[
                    no_field, Field("to", "搬到第幾個", required=True), date_opt])
    kit.command(g, "block_repeat", block_repeat, "在這一塊後面再放一個一樣的空積木（count 個，預設 1）", effect=WRITE,
                positional=1, fields=[no_field, date_opt, Field("count", "幾個（1–9，預設 1）", check=kit.positive_int)])
    kit.command(g, "color_set", color_set, "換墨水色：給 field＝那一題，不給＝整塊主色；color 是 #hex 或墨水色的名字",
                effect=WRITE, positional=2, fields=[
                    no_field, Field("color", "#hex 或墨水色的名字", required=True),
                    Field("field", "題目 id（不給＝整塊主色）"), date_opt])
    kit.command(g, "emoji_set", emoji_set, "換一塊的圖示（-＝拿掉）", effect=WRITE, positional=2, fields=[
                    no_field, Field("emoji", "圖示（一到兩個字元；-＝拿掉）", required=True), date_opt])
    kit.command(g, "theme_set", theme_set, "換這一天的紙張顏色", effect=WRITE, positional=1, fields=[
                    Field("theme", "紙張顏色（/diary_themes 看）", required=True), date_opt])
    kit.command(g, "layout_set", layout_set, "換這一天的版型", effect=WRITE, positional=1, fields=[
                    Field("layout", "版型 id（/diary_layouts 看）", required=True), date_opt])
    kit.command(g, "show_source", show_source, "那一天的原文（一段一個編號）；給 no＝那一塊來自哪一段、AI 整理前作者寫的",
                positional=0, fields=[date_opt, Field("no", "只看某一塊（2、②、積木id#第幾個）")])
    kit.command(g, "preview", preview, "排好的一頁（純文字版，每一塊帶編號）", positional=0, fields=[
                    date_opt, Field("layout", "版型（只這一次）"), Field("theme", "紙張顏色（只這一次）"),
                    Field("numbers", "要不要顯示編號（yes／no）")], ai=False)

    appwire.register(pack, book_of, locked)   # 把畫面（web.app）的讀與動作掛上（外殼；見 bridge/appwire.py）
