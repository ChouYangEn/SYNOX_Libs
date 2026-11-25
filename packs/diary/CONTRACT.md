# 日記工具的契約（0.2.0 的目標：積木、組合、一天一篇、完整畫面）

> **這份寫的是 0.2.0-alpha.1 要做成的樣子。** 這個資料夾裡的程式現在還是 0.1.0-alpha.1（一個 `pack.py`、一天可以好幾篇）；
> 照這份改寫之前，下面的新指令、新格式都還不存在。決定與理由在 [ADR-0010](../../docs/adr/0010-diary-blocks.md)。
> 還沒在真的 SYNOX 上驗過的地方標【待實測】，不要當成事實。

這份寫的是**大家同時會用到、一次定死的介面**：四種 JSON 長什麼樣、內建的 41 個題組怎麼變成組合與積木、舊日記怎麼轉、
輸入的文字怎麼切、編號怎麼算、每一個指令的名字與欄位、畫面讀什麼與做什麼、給 AI 的手冊分哪幾章。
引擎、指令、畫面、手冊分給不同的人寫時，都照這份；要改契約，在回報裡寫清楚「要改什麼、為什麼」，由主 session 決定。

名詞：

| 名詞 | 意思 |
|---|---|
| 積木（block） | 一段：一個標題、幾題。以前叫「段落」，寫死在題組裡；現在是獨立的一塊，可以放進任何組合 |
| 組合（template） | 一份「今天用哪幾塊、照什麼順序」的清單，加上整篇的設定。以前叫「題組」；選單上看到的還是那 41 個名字 |
| 日記（entry） | 某一天。**一天只有一篇**：日期＋排好順序的幾塊積木（每一塊帶自己的答案）＋當天的原文 |
| 實例（instance） | 日記裡的某一塊積木。同一種積木可以出現好幾次，用「積木 id＋第幾個」分辨 |
| 詞彙表（vocab） | 大家共用的字：心情、標籤、步驟、反思層級、共用的選項組、墨水色、圖示、人名 |
| 原文（source） | 作者當天打的字，原樣留著。整理、改寫都不會動它 |

## 1. 目錄與檔案

> **這張清單是 0.2.0 的目標樣子。** 現役的是其中的 Phase 1／2 部分；`engine/segment`（第 5 節切段）、`bridge/table.py`／`session.py` 是 Phase 4，還沒有；
> 現役的 `bridge/` 是 `diary.py`（指令表）＋`appwire.py`（把讀與動作掛到畫面）。積木編輯那幾個指令（compose、block_add…）是 Phase 3（3A）。

```
packs/diary/
  pack.json        宣告（契約檔；第 7、8 節的名字要跟它一模一樣）
  pack.py          很薄：install() 把 bridge 的表掛到 SYNOX 上
  CONTRACT.md      這一份
  content/
    blocks/<id>.json       內建積木（127 個：第 3 節的 124 個＋3 個通用的）
    templates/<id>.json    內建組合（41 個；第 2.2 節的新格式）
    vocab.json             詞彙表（第 2.4 節）
    migrate/v1.json        舊題組 → 積木的對照（第 4.2 節；凍結，之後不再改）
    layouts/               4 個版型＋共用片段（**一個字都不改**）
    presets.json、suggest.json   起始組合、挑組合與分段的規則（照舊）
  engine/          邏輯層：不認識 SYNOX
    blocks、templates、vocab、taxonomy（分類與挑組合）、segment（第 5 節的切段）、
    book（一個人的日記本：存檔、歷史、垃圾桶、備份、匯出匯入、undo）、convert（第 4 節）、
    richtext、document、card、minijinja（照 0.1.0 逐行搬）、prefs
  bridge/          SYNOX 的指令與畫面 ↔ engine：一份指令表，聊天與畫面共用
    table.py（指令表的格式、回覆怎麼排、錯誤怎麼轉）、session.py（「這個人的日記本」的唯一入口）、
    一個領域一個檔、appwire.py（把讀與動作掛到 web.app）
  app/             完整畫面（靜態檔；入口頁第一個 script 是 /_synox/kit.js）
  SKILL.md、skills/*.md   給 AI 的手冊（第 10 節）
```

分層照記帳工具（[packs/money/CONTRACT.md](../money/CONTRACT.md)）：`engine/` 不 import SYNOX；`bridge/` 的同一個函式同時給指令（回一段字）與畫面動作（回 dict）；
`pack.py` 只掛表。`pack.json` 的 `python` 改成 `{"module": "pack", "package": true}`（多檔工具，用相對 import）。

## 2. 四種 JSON

id 的規則四種都一樣：`^[A-Za-z0-9_-]{1,64}$`（跟 0.1.0 的題組 id 同一條；所以 id 裡不會有 `.` 與 `#`，這兩個字留給定址，第 6 節）。
顏色一律 `#rgb` 或 `#rrggbb`。沒寫的鍵就用預設值，所以檔案可以很短。

### 2.1 積木（Block）

內建的在 `content/blocks/<id>.json`；自己做的存在這個人的設定裡（`blocks`）。自己做的跟內建的同一個 id → 用自己的（`block_restore` 放回內建的）。

| 鍵 | 預設 | 說明 |
|---|---|---|
| `id` | — | 見上面的規則 |
| `title` | — | 這一塊的標題（印在輸出上） |
| `icon` | `null` | 標題前的小圖示，一到兩個字元 |
| `color` | `#2f3437` | 這一塊的主色：色條、標題、沒指定顏色的題目的墨水色 |
| `step` | `events` | 這一塊在寫什麼：17 個步驟之一（詞彙表 `steps`）。不在裡面＝不合 |
| `reflection` | `none` | 反思層級：`none` 只記錄／`reflection` 有反思／`devotional` 在神面前反思、有經文／`prayer` 有禱告、代禱 |
| `minutes` | `0` | 認真寫這一塊大概幾分鐘 |
| `moods`、`tags` | `[]` | 適合的心情、短標籤（挑積木與組合的規則會看） |
| `fields` | `[]` | 題目，最多 12 題；同一塊裡 id 不能重複 |

題目的鍵（七種題型跟 0.1.0 一模一樣，存起來的樣子也一樣）：

| 鍵 | 預設 | 說明 |
|---|---|---|
| `id`、`label` | — | **改了 id 等於換一題** |
| `kind` | `text` | `text` 一段字／`list` 一行一項／`short_text` 一句／`choice` 單選／`multi_choice` 複選／`scale` 有順序的單選／`fill` 填空句 |
| `options` | — | `choice`／`multi_choice`／`scale` 要有。兩種寫法：寫在積木裡 `[{"id", "label"}, …]`，或引用詞彙表 `{"set": "yes_no"}` |
| `pattern` | — | `fill` 要有：`{}` 是空格 |
| `placeholder`、`min_rows`、`hint` | | 只在編輯畫面出現 |
| `color` | `null` | 這一題答案的預設墨水色；不寫就跟著這一塊 |
| `ai_hint` | `null` | 給替作者整理的 AI 看：這一題要抓什麼、什麼情況留空。輸出看不到 |

例（內建的 `thanks-list`，題目只有一題）：

```json
{
  "id": "thanks-list",
  "title": "感恩事項", "icon": "🌱", "color": "#1f7a4d",
  "step": "gratitude", "reflection": "none",
  "minutes": 2, "moods": ["平靜", "疲累"], "tags": ["感恩"],
  "fields": [
    {"id": "gratitude", "label": "感恩", "kind": "list", "min_rows": 3, "color": "#1f7a4d",
     "ai_hint": "作者明白感謝的事，一件一行、用作者的話；沒有就留空，不要硬湊。"}
  ]
}
```

例（自己做的一塊，有引用詞彙表的選項）：

```json
{
  "id": "my-walk",
  "title": "散步", "icon": "☀", "color": "#2f7d86",
  "step": "events", "reflection": "none", "minutes": 1, "tags": ["雨天也去"],
  "fields": [
    {"id": "went", "label": "今天有出門走走嗎", "kind": "choice", "options": {"set": "yes_no"}},
    {"id": "saw", "label": "路上看到的一件小事", "kind": "short_text",
     "ai_hint": "只抄作者自己寫到的，沒寫就留空"}
  ]
}
```

三個通用的內建積木（不是從舊題組來的）：

| id | 標題、圖示、顏色 | 題目 | 用在哪 |
|---|---|---|---|
| `note` | 補充、✎、`#22252a` | `text`（text，題目字樣「內容」） | 沒有指定步驟的一段話；舊日記多出來的結語（第 4.4 節） |
| `quote` | 引用的話、❝、`#2f7d86` | `quote`（text，「引用的話」）、`from`（short_text，「出處」） | 開頭是 `＞` 的引文（第 5 節） |
| `kept` | 保留下來的內容、沒有圖示、`#6b675e` | `items`（list，「內容」） | 轉不了的舊答案、積木被刪掉的實例（第 4.5 節） |

`step`：`note` 是 `events`、`quote` 是 `quote`、`kept` 是 `events`；`reflection` 都是 `none`。

內建積木的 `step`、`reflection` 列在第 3.3 節。`minutes`、`moods`、`tags` 這份契約不逐塊規定：實作時照它原本所在題組的值分配
（併過的積木取幾個題組共有的），它們不影響輸出，也不影響內建組合的選單（內建組合的這三項是明寫的）。

### 2.2 組合（Template）

內建的在 `content/templates/<id>.json`；自己做的存在設定裡（`templates`）。規則跟 0.1.0 的題組一樣：自己的同 id 優先、
刪掉內建的只是藏起來、`tpl_restore` 放回來、`default_hidden` 的預設不出現。

| 鍵 | 預設 | 說明 |
|---|---|---|
| `id`、`name` | — | |
| `description`、`group`、`order`、`when`、`minutes`、`moods`、`tags` | 照 0.1.0 | 選單與挑組合用，意思不變。`minutes` 寫 0＝每一塊的 `minutes` 加起來 |
| `default_theme`、`default_layout` | `letterpress`、`letter` | 整篇的紙張顏色、版型 |
| `closing_label`、`closing_hint`、`closing_placeholder` | 照 0.1.0 | 最後那個自由書寫欄叫什麼 |
| `default_hidden` | `false` | 內建、但新使用者預設不出現 |
| `blocks` | `[]` | 用哪幾塊、照什麼順序（下表） |
| `structure`、`reflection`、`flow` | 不寫＝算出來 | **選填的明寫值**，見下面「分類怎麼來」 |

`blocks` 裡的每一列：

| 鍵 | 說明 |
|---|---|
| `use` | 積木 id（要找得到；找不到＝組合不合） |
| `title`、`color`、`icon` | 這一次用的時候換掉標題、主色、圖示 |
| `repeat` | 連放幾個一樣的（1–9，預設 1） |
| `fields` | 這一次用的時候換掉幾題的字：`{"<題目 id>": {"label", "hint", "ai_hint", "placeholder", "min_rows"}}`，**只收這五個鍵** |

> **刻意比原本的設計多兩個覆寫鍵：`icon` 與 `fields`。** 原本的設計只列 `title`、`color`、`repeat`。
> 可是內建題組裡字樣差一點點的段落要併成一塊，又要印出來一個字都不變（第 3.2 節），少了這兩個鍵做不到：
> 連反思膠囊那三段都差在圖示（①②③）。`fields` 只准換「字」，不准換題型、選項、填空句、題目 id、顏色——
> 所以同一塊積木不管在哪個組合裡，答案的形狀永遠一樣。自己做組合時這兩個鍵用不用都可以。

**分類怎麼來**（`structure`／`reflection`／`flow`；`templates` 的篩選、`categories`、`suggest` 都看它）：

| 分類 | 沒明寫時怎麼算 |
|---|---|
| `structure` | 照積木的個數（`repeat` 算進去）：1＝`one-part`、3＝`three-part`、其他＝`n-part` |
| `reflection` | 每一塊的 `reflection` 裡最高的那一級（`none` < `reflection` < `devotional` < `prayer`） |
| `flow` | 每一塊的 `step` 照順序排、重複的只留第一個 |

> **刻意跟原本的設計不一樣：分類可以明寫。** 原本的設計是「分類一律算出來、不存在組合上」。
> 可是一塊積木只有一個步驟，而 41 個內建題組裡有 22 個列的步驟比段落多（例：`three-lines` 一個段落、三個步驟），
> `jot` 兩個段落卻標 `one-part`。全部改用算的，篩選結果與 `suggest` 的分數會變。
> 所以：**41 個內建組合照現在的值明寫**（選單、篩選、`suggest` 跟 0.1.0 完全一樣），自己做的組合不寫就用算的。
> 明寫的值一樣要過檢查（`flow` 只收 17 個步驟）。

例（內建的 `quick-checkin`：三塊，其中兩塊是併過的積木，用覆寫把字放回原樣）：

```json
{
  "id": "quick-checkin",
  "name": "快速打卡",
  "description": "全部用勾的，兩分鐘寫完。適合很忙、但不想斷掉紀錄的日子。",
  "group": "與神同行", "order": 0,
  "when": "很忙、只有兩分鐘，但不想讓靈修紀錄斷掉的日子。",
  "minutes": 2, "moods": ["忙碌", "疲累", "平穩"],
  "tags": ["靈修", "勾選為主", "感恩", "代禱", "快速"],
  "structure": "three-part", "reflection": "prayer", "flow": ["checkin", "gratitude", "prayer"],
  "default_theme": "letterpress", "default_layout": "ledger",
  "closing_label": "給主的話",
  "closing_hint": "今天想對主說的一段話。也可以換色。",
  "closing_placeholder": "親愛的主耶穌，今天…",
  "blocks": [
    {"use": "quick-checkin-checks"},
    {"use": "thanks-list", "title": "感恩",
     "fields": {"gratitude": {"label": "兩件向神感恩的事", "placeholder": "今天讓我想說謝謝的一件小事…", "min_rows": 2}}},
    {"use": "prayer-list", "title": "代禱",
     "fields": {"prayer": {"label": "最緊急的代禱事項", "placeholder": "求主…"}}}
  ]
}
```

例（自己做的組合：不寫分類，用算的——兩塊 `capsule-thing` 加一塊感恩，算出來是 `three-part`、`devotional`、`["reflection", "gratitude"]`）：

```json
{
  "id": "my-evening",
  "name": "我的晚上",
  "when": "睡前十分鐘，把今天的兩件事想清楚。",
  "blocks": [
    {"use": "capsule-thing", "repeat": 2},
    {"use": "thanks-list", "color": "#2f7d86"}
  ],
  "default_layout": "letter", "default_theme": "linen",
  "closing_label": "寫給自己的話"
}
```

`tpl_save` 也收 **0.1.0 的舊格式**（有 `sections` 的題組 JSON）：照第 4.2 節「自己的題組」那一條，每個段落存成自己的一塊積木、再存成組合。
所以以前分享出去的題組 JSON 照樣存得進來。

### 2.3 日記（Entry）

**一天一篇。** 組合只是「怎麼排」的一種看法，不是另一份內容；換組合不會多出第二份，也不會刪答案。

| 鍵 | 說明 |
|---|---|
| `id` | 整數編號（回覆裡的 `#12`）。沿用 0.1.0 的編號 |
| `date` | `YYYY-MM-DD`。同一個日期只會有一篇 |
| `title` | 標題（120 字內） |
| `template` | 這一天現在套用的組合 id（決定輸出頁首的名字；可以是 `null`＝沒套組合） |
| `layout`、`theme` | 版型、紙張顏色 |
| `instances` | 排好順序的積木實例（下表） |
| `closing`、`closing_label` | 最後那個自由書寫欄的內容，以及寫下時它叫什麼（存下來，組合之後改了也不變） |
| `closing_mark` | 結語是 AI 整理的才有：`{"author": "ai", "at", "source"?}` |
| `tags` | 這一天的標籤（`＃雨天` 加的） |
| `source_text` | 當天的原文：只會往後接，一次存的一段跟前一段中間空一行 |
| `segments` | 原文照第 5 節切出來的每一段（接上新的一段時只切新的那一段，所以前面的編號不會變） |
| `pending` | `true`＝交給 AI 整理、還沒整理（第 5.4 節） |
| `merged_from` | 轉換時併進這一篇的舊日記編號（第 4.4 節）；新寫的沒有 |
| `created_at`、`updated_at` | |

實例的鍵：

| 鍵 | 說明 |
|---|---|
| `block` | 積木 id |
| `n` | 這一篇裡這種積木的第幾個（從 1 開始；刪掉別的也**不重編**）。`block`＋`n` 就是這一塊的身分，答案綁在它上面 |
| `answers` | `{"<題目 id>": 答案}`；形狀照題型（跟 0.1.0 一樣） |
| `colors` | `{"<題目 id>": "#hex"}`：這一題換過的墨水色 |
| `look` | 這一塊在這一篇的樣子：`{"title", "color", "icon", "fields": {…}}`。從組合那一列的覆寫抄下來，之後 `emoji_set`、`color_set` 改的也是它 |
| `author` | 這一塊是誰寫的：`me` 作者自己的話／`ai` AI 照原文填的／`ai-edited` 作者寫過、AI 整理過 |
| `marks` | 每一題的標記：`{"<題目 id>": {"author": "ai", "at", "source"?}}`。有標的題目輸出時加「（AI 整理）」、後面印原文 |
| `original` | AI 第一次整理這一塊之前，作者原本的答案（只存一次，之後不蓋） |
| `source` | 這一塊來自原文的第幾段（`segments` 的編號；不是從原文來的＝`null`） |
| `hidden` | `true`＝留著但不印（換組合以前收起來的內容） |
| `from` | 轉換來的才有：舊日記的編號 |

例（假的一天：早上記了一句、晚上又打了兩段，其中一段請 AI 整理過）：

```json
{
  "id": 12,
  "date": "2030-01-15",
  "title": "下雨的星期二",
  "template": "free-bullets",
  "layout": "postcard", "theme": "linen",
  "instances": [
    {"block": "notes-list", "n": 1, "author": "me", "source": 0,
     "look": {"title": "今天的片段", "icon": "✳"},
     "answers": {"notes": ["早上下大雨，傘開花了"]}},
    {"block": "thanks-list", "n": 1, "author": "ai-edited", "source": 1,
     "answers": {"gratitude": ["同事多帶了一把傘借我", "晚餐有熱湯"]},
     "marks": {"gratitude": {"author": "ai", "at": "2030-01-15T22:10:00"}},
     "original": {"answers": {"gratitude": ["謝謝同事借我傘還有晚餐的湯很熱很好"]}}},
    {"block": "prayer-list", "n": 1, "author": "me", "source": 2,
     "answers": {"prayer": ["外婆下週的檢查"]}, "colors": {"prayer": "#2456b8"}}
  ],
  "closing": "", "closing_label": "給主的話",
  "tags": ["雨天"],
  "source_text": "早上下大雨，傘開花了\n\n＋感恩\n謝謝同事借我傘還有晚餐的湯很熱很好\n＃雨天\n\n＋代禱 外婆下週的檢查",
  "segments": [
    {"text": "早上下大雨，傘開花了", "step": "events", "explicit": false},
    {"text": "謝謝同事借我傘還有晚餐的湯很熱很好", "step": "gratitude", "explicit": true, "tags": ["雨天"]},
    {"text": "外婆下週的檢查", "step": "prayer", "explicit": true}
  ],
  "pending": false,
  "created_at": "2030-01-15T07:42:00", "updated_at": "2030-01-15T22:10:00"
}
```

存哪裡（都在 SYNOX 保管箱，密文，跟 0.1.0 同樣的三種檔）：

| 檔 | 內容（`schema` 是 2） |
|---|---|
| `diary`（主檔） | `entries`、`revisions`、`next_entry`、`next_revision`、`entry_alias`（併掉的舊編號 → 現在的編號）、`undo`（最近 20 次寫入之前的樣子）、`write_seq` |
| `diary.setup` | `preferences`、`templates`、`blocks`、`vocab`（自己加的與藏起來的）、`hidden_templates`、`hidden_blocks`、`layouts`、`hidden_layouts`、`seeded`、`backups`、`migration`（第 4.1 節的紀錄） |
| `diary.backup-<槽>` | 整份備份 |

### 2.4 詞彙表（Vocab）

內建的在 `content/vocab.json`；自己加的、藏起來的存在設定裡（`vocab`）。積木與組合存檔時照它檢查。

| 鍵 | 內容 | 能不能自己改 |
|---|---|---|
| `steps` | 17 個步驟（跟 0.1.0 的 `flow` 字彙同一份）：`{"id", "label", "words", "block"}`。`words`＝`＋` 後面可以打的字；`block`＝這個步驟預設放哪一塊（第 5.3 節） | 不能加減（寫在組合檢查與分類裡）；`words` 可以加 |
| `reflection` | 4 個層級，照高低排 | 不能 |
| `option_sets` | 共用的選項組：`{"id", "label", "options": [{"id", "label"}]}`。內建 8 組（第 3.6 節） | 可以加自己的；還有積木在用的不能刪 |
| `moods`、`tags` | 心情、標籤（現在內建題組用到的 51 個心情、62 個標籤） | 可以加、可以藏 |
| `pens` | 墨水色：`{"hex", "name"}`（內建六色；就是 0.1.0 的設定 `palette`，那個設定名還能用） | 可以加減，最多 24 色 |
| `emoji` | 積木圖示的候選（內建題組用到的那些） | 可以加減 |
| `people` | 人名與專有名詞：`{"name", "aliases": […]}`。`aliases` 是語音轉文字常聽錯的寫法 | 全部是自己加的 |

檢查的規則：`step`、`reflection`、`{"set": …}` 對不到＝不合、不存，回一句人話說哪一個對不到。
`moods`、`tags` 對不到不算錯：自動加進這個人的詞彙表，回覆裡說「順便加了哪幾個」。

例（節錄）：

```json
{
  "steps": [
    {"id": "gratitude", "label": "感恩", "words": ["感恩", "感謝", "謝謝"], "block": "thanks-list"},
    {"id": "prayer", "label": "禱告／代禱", "words": ["禱告", "代禱"], "block": "prayer-list"}
  ],
  "reflection": [
    {"id": "none", "label": "只記錄"}, {"id": "reflection", "label": "有反思（不談信仰）"},
    {"id": "devotional", "label": "有信仰的反思"}, {"id": "prayer", "label": "有禱告／代禱"}
  ],
  "option_sets": [
    {"id": "yes_no", "label": "有／沒有", "options": [{"id": "yes", "label": "有"}, {"id": "no", "label": "沒有"}]}
  ],
  "moods": ["平靜", "疲累", "焦慮"],
  "tags": ["感恩", "靈修", "不談信仰也可以"],
  "pens": [{"hex": "#22252a", "name": "墨黑"}, {"hex": "#c8322c", "name": "硃紅"}],
  "emoji": ["①", "②", "③", "✎", "🌱", "🕊", "📖"],
  "people": [{"name": "阿哲", "aliases": ["阿折", "啊哲"]}]
}
```

17 個步驟預設放哪一塊（`steps[].block`）：

| 步驟 | 積木 | 步驟 | 積木 | 步驟 | 積木 |
|---|---|---|---|---|---|
| `checkin` | `quick-checkin-checks` | `identity` | `become-picture` | `prayer` | `prayer-list` |
| `events` | `notes-list` | `review` | `week-review-done` | `trust` | `lament-trust` |
| `feelings` | `day-review-feelings` | `scripture` | `three-part-devotion` | `people` | `month-review-people` |
| `worries` | `worry-sort-dump` | `reflection` | `day-review-takeaway` | `quote` | `quote` |
| `work` | `founder-daily-moved` | `confession` | `prayer-acts-confess` | `plan` | `goal-check-next` |
| `decision` | `decision-log-what` | `gratitude` | `thanks-list` | | |

## 3. 內建內容：41 個題組 → 組合，135 個段落 → 積木

### 3.1 先更正數字

這次重做的設計摘要裡寫「77 個段落、225 題、5 個重複的段落標題、18 個重複的題目 id、有／沒有用了 14 次」。
那是**原本的 21 個題組**的數字。現在內建的是 41 個，實際數字（用程式從 `content/templates/*.json` 數的）：

| | 原本的 21 個 | 現在全部 41 個 |
|---|---|---|
| 段落 | 77 | **135** |
| 題目 | 225 | **379** |
| 重複的段落標題 | 5 | **19** |
| 跨題組重複的題目 id | 18 | **50** |
| 「有／沒有」選項組 | 14 題 | **15 題** |
| 印出來一模一樣的重複段落 | 1 組（反思膠囊三段） | 1 組 |

下面的對照都是照 41 個、135 個段落做的。

### 3.2 併成同一塊的段落（7 組、18 個段落 → 7 個積木）

每一組都用程式核對過：題型、選項（連選項 id）、填空句、每一題相對於段落的墨水色完全一樣，只差下表列的字。差的字由組合那一列的覆寫補回去，所以印出來一個字都不變。

| 積木 | 用它的段落（★＝積木本身的寫法） | 這一列覆寫的鍵 | 題目 id（舊 → 新） |
|---|---|---|---|
| `capsule-thing` | ★ `capsule.one`　① 第一件事 | （無） | `a_what`→`what`、`a_feel`→`feel`、`a_learn`→`learn`、`a_verse`→`verse`、`a_verse_gain`→`verse_gain`、`a_wisdom`→`wisdom`、`a_wisdom_gain`→`wisdom_gain`、`a_verdict`→`verdict` |
| `capsule-thing` | `capsule.two`　② 第二件事 | title、icon、color、fields.what（hint、ai_hint、placeholder）、fields.learn（hint）、fields.verse（hint）、fields.wisdom（hint）、fields.verdict（hint） | `b_what`→`what`、`b_feel`→`feel`、`b_learn`→`learn`、`b_verse`→`verse`、`b_verse_gain`→`verse_gain`、`b_wisdom`→`wisdom`、`b_wisdom_gain`→`wisdom_gain`、`b_verdict`→`verdict` |
| `capsule-thing` | `capsule.three`　③ 第三件事 | title、icon、color、fields.what（hint、ai_hint、placeholder）、fields.learn（hint）、fields.verse（hint）、fields.wisdom（hint）、fields.verdict（hint） | `c_what`→`what`、`c_feel`→`feel`、`c_learn`→`learn`、`c_verse`→`verse`、`c_verse_gain`→`verse_gain`、`c_wisdom`→`wisdom`、`c_wisdom_gain`→`wisdom_gain`、`c_verdict`→`verdict` |
| `peak` | ★ `peaks-valleys.high1`　▲ 高峰 ① | （無） | `h1_what`→`what`、`h1_react`→`react`、`h1_grace`→`grace`、`h1_pride`→`pride`、`h1_give`→`give` |
| `peak` | `peaks-valleys.high2`　▲ 高峰 ② | title、fields.what（label、hint、ai_hint、placeholder）、fields.react（hint）、fields.grace（hint、ai_hint）、fields.pride（label、hint、ai_hint）、fields.give（hint） | `h2_what`→`what`、`h2_react`→`react`、`h2_grace`→`grace`、`h2_pride`→`pride`、`h2_give`→`give` |
| `valley` | ★ `peaks-valleys.low1`　▼ 低谷 ① | （無） | `l1_what`→`what`、`l1_react`→`react`、`l1_edge`→`edge`、`l1_trust`→`trust`、`l1_spare`→`spare` |
| `valley` | `peaks-valleys.low2`　▼ 低谷 ② | title、fields.what（label、hint、ai_hint、placeholder）、fields.edge（hint）、fields.trust（hint、ai_hint）、fields.spare（hint） | `l2_what`→`what`、`l2_react`→`react`、`l2_edge`→`edge`、`l2_trust`→`trust`、`l2_spare`→`spare` |
| `thanks-list` | ★ `free-bullets.thanks`　🌱 感恩事項 | （無） | （不變） |
| `thanks-list` | `walk-with-jesus.thanks`　🌱 感恩事項 | fields.gratitude（label、ai_hint、placeholder） | （不變） |
| `thanks-list` | `quick-checkin.thanks`　🌱 感恩 | title、fields.gratitude（label、placeholder、min_rows） | （不變） |
| `thanks-list` | `prayer-acts.thanks`　🌱 感謝 | title、fields.gratitude（label、ai_hint、placeholder） | `list`→`gratitude` |
| `prayer-list` | ★ `free-bullets.pray`　🕊 代禱事項 | （無） | （不變） |
| `prayer-list` | `walk-with-jesus.pray`　🕊 代禱事項 | fields.prayer（label、placeholder） | （不變） |
| `prayer-list` | `quick-checkin.pray`　🕊 代禱 | title、fields.prayer（label、placeholder） | （不變） |
| `notes-list` | ★ `jot.notes`　✎ 今天記下的 | （無） | （不變） |
| `notes-list` | `free-bullets.notes`　✳ 今天的片段 | title、icon、fields.notes（ai_hint、placeholder） | `bullets`→`notes` |
| `passage-line` | ★ `lectio.read`　📖 讀 | （無） | `word`→`line` |
| `passage-line` | `soap-quick.s`　📖 S 經文 | title、fields.line（label、hint、ai_hint） | （不變） |

覆寫掉的題目字樣（印得出來的只有 `label`；`hint`、`placeholder` 只在編輯畫面出現，`ai_hint` 只給 AI 看）：

| 積木．題目 | 段落 | 那一列印出來的題目字樣 |
|---|---|---|
| `peak`．`what` | `peaks-valleys.high2` | 還有一件開心的事 |
| `peak`．`pride` | `peaks-valleys.high2` | 這件事最可能讓我在哪裡看不起別人？ |
| `valley`．`what` | `peaks-valleys.low2` | 還有一件難受的事 |
| `thanks-list`．`gratitude` | `walk-with-jesus.thanks` | 三件以上向神感恩的事 |
| `thanks-list`．`gratitude` | `quick-checkin.thanks` | 兩件向神感恩的事 |
| `thanks-list`．`gratitude` | `prayer-acts.thanks` | 感謝神的事 |
| `prayer-list`．`prayer` | `walk-with-jesus.pray` | 今天最重要、最緊急的代禱 |
| `prayer-list`．`prayer` | `quick-checkin.pray` | 最緊急的代禱事項 |
| `passage-line`．`line` | `soap-quick.s` | 最觸動我的一句 |

### 3.3 41 個題組 → 41 個組合（135 個段落每一個去哪裡）

組合的 id、名稱、分組、順序、什麼時候用、幾分鐘、心情、標籤、預設版型與紙色、結語那三個字樣、`default_hidden`，以及現在的 `structure`／`reflection`／`flow`，**全部照現在的題組檔原樣搬**。下表只列會變的那一部分：每個段落變成哪一塊積木。

- 「積木」沒有標 ⊕ 的：id＝`<組合 id>-<段落 id>`（段落 id 的 `_` 換成 `-`），積木的標題、圖示、顏色、每一題就是那個段落原本的樣子，組合那一列不用覆寫。
- 標 ⊕ 的是 3.2 併過的積木，覆寫的鍵見 3.2。
- 「步驟」「層級」是這塊積木的 `step`、`reflection`（層級：只記錄 none／反思 reflection／信仰 devotional／禱告 prayer）。

| 組合 | 段落（id　標題） | → 積木 | 步驟 | 層級 | 題數 |
|---|---|---|---|---|---|
| **快速打卡** `quick-checkin` | `checks`　✓ 今天與主同行 | `quick-checkin-checks` | checkin | 信仰 | 5 |
|  | `thanks`　🌱 感恩 | ⊕ `thanks-list` | gratitude | 只記錄 | 1 |
|  | `pray`　🕊 代禱 | ⊕ `prayer-list` | prayer | 禱告 | 1 |
| **三段式（反省・靈修・代禱）** `three-part` | `reflect`　① 每日反省 | `three-part-reflect` | events | 反思 | 2 |
|  | `devotion`　② 靈修 | `three-part-devotion` | scripture | 信仰 | 3 |
|  | `pray`　③ 代禱 | `three-part-pray` | prayer | 禱告 | 2 |
| **同行日記（完整版）** `walk-with-jesus` | `day`　☀ 這一天 | `walk-with-jesus-day` | checkin | 信仰 | 6 |
|  | `word`　📖 靈修 | `walk-with-jesus-word` | scripture | 信仰 | 4 |
|  | `review`　🔍 自省 | `walk-with-jesus-review` | confession | 信仰 | 3 |
|  | `thanks`　🌱 感恩事項 | ⊕ `thanks-list` | gratitude | 只記錄 | 1 |
|  | `pray`　🕊 代禱事項 | ⊕ `prayer-list` | prayer | 禱告 | 1 |
| **填空式靈修** `scripture-fill` | `read`　📖 讀經 | `scripture-fill-read` | scripture | 信仰 | 3 |
|  | `today`　☀ 今天 | `scripture-fill-today` | events | 反思 | 2 |
|  | `pray`　🕊 禱告 | `scripture-fill-pray` | prayer | 禱告 | 2 |
| **星號隨筆** `free-bullets` | `notes`　✳ 今天的片段 | ⊕ `notes-list` | events | 只記錄 | 1 |
|  | `thanks`　🌱 感恩事項 | ⊕ `thanks-list` | gratitude | 只記錄 | 1 |
|  | `pray`　🕊 代禱事項 | ⊕ `prayer-list` | prayer | 禱告 | 1 |
| **省察 · 一天的回看** `examen` | `still`　✧ 先安靜 | `examen-still` | feelings | 信仰 | 2 |
|  | `light`　☀ 求光照 | `examen-light` | prayer | 禱告 | 1 |
|  | `replay`　⟲ 回看這一天 | `examen-replay` | reflection | 信仰 | 3 |
|  | `confess`　✝ 認罪與領受赦免 | `examen-confess` | confession | 禱告 | 3 |
|  | `tomorrow`　→ 交給明天 | `examen-tomorrow` | plan | 禱告 | 2 |
| **哀歌 · 把痛苦帶到主面前** `lament` | `cry`　🕯 呼求 | `lament-cry` | prayer | 禱告 | 2 |
|  | `tell`　🌧 訴說 | `lament-tell` | events | 信仰 | 3 |
|  | `ask`　🙏 求告 | `lament-ask` | prayer | 禱告 | 2 |
|  | `trust`　⚓ 信靠 | `lament-trust` | trust | 信仰 | 3 |
|  | `entrust`　🕊 交託 | `lament-entrust` | trust | 禱告 | 2 |
| **SOAP 靈修（簡短版）** `soap-quick` | `s`　📖 S 經文 | ⊕ `passage-line` | scripture | 信仰 | 2 |
|  | `o`　🔍 O 觀察 | `soap-quick-o` | scripture | 信仰 | 2 |
|  | `a`　→ A 應用 | `soap-quick-a` | plan | 信仰 | 2 |
|  | `p`　🕊 P 禱告 | `soap-quick-p` | prayer | 禱告 | 1 |
| **SOAP 靈修（完整版）** `soap-full`（預設不出現） | `back`　⟲ 先回頭看 | `soap-full-back` | review | 信仰 | 1 |
|  | `s`　📖 S 經文 | `soap-full-s` | scripture | 信仰 | 2 |
|  | `o`　🔍 O 觀察 | `soap-full-o` | scripture | 信仰 | 3 |
|  | `a`　→ A 應用 | `soap-full-a` | plan | 信仰 | 3 |
|  | `p`　🕊 P 禱告 | `soap-full-p` | prayer | 禱告 | 1 |
| **讀經筆記（觀察・解釋・應用）** `oia-study`（預設不出現） | `o`　① 觀察：寫了什麼 | `oia-study-o` | scripture | 信仰 | 4 |
|  | `i`　② 解釋：原本的意思 | `oia-study-i` | scripture | 信仰 | 3 |
|  | `a`　③ 應用：那我呢 | `oia-study-a` | plan | 信仰 | 3 |
| **默想 · 慢慢讀一段話** `lectio`（預設不出現） | `read`　📖 讀 | ⊕ `passage-line` | scripture | 信仰 | 2 |
|  | `think`　✧ 默想 | `lectio-think` | reflection | 信仰 | 2 |
|  | `pray`　🕊 禱告 | `lectio-pray` | prayer | 禱告 | 1 |
|  | `rest`　☾ 安靜 | `lectio-rest` | trust | 信仰 | 2 |
| **禱告日誌（敬拜・認罪・感謝・祈求）** `prayer-acts` | `adore`　✦ 敬拜 | `prayer-acts-adore` | prayer | 禱告 | 2 |
|  | `confess`　✝ 認罪 | `prayer-acts-confess` | confession | 禱告 | 2 |
|  | `thanks`　🌱 感謝 | ⊕ `thanks-list` | gratitude | 只記錄 | 1 |
|  | `ask`　🙏 祈求 | `prayer-acts-ask` | prayer | 禱告 | 3 |
| **代禱名單 · 記下來，也記蒙應允的** `intercession` | `who`　🕊 今天為誰 | `intercession-who` | prayer | 禱告 | 2 |
|  | `answered`　🌱 神的回應 | `intercession-answered` | gratitude | 禱告 | 3 |
|  | `tell`　✉ 讓他知道 | `intercession-tell` | people | 只記錄 | 1 |
| **數算恩典** `thanks-to-god`（預設不出現） | `where`　🌱 今天的恩典在哪裡 | `thanks-to-god-where` | gratitude | 信仰 | 3 |
|  | `pray`　🕊 說出來 | `thanks-to-god-pray` | prayer | 禱告 | 1 |
| **悔改與回應** `repent-respond`（預設不出現） | `what`　▤ 發生了什麼 | `repent-respond-what` | events | 反思 | 3 |
|  | `confess`　✝ 認罪 | `repent-respond-confess` | confession | 禱告 | 3 |
|  | `respond`　→ 回應 | `repent-respond-respond` | plan | 反思 | 3 |
| **一週靈命回顧** `week-with-god` | `habit`　✓ 這一週的實際狀況 | `week-with-god-habit` | checkin | 信仰 | 4 |
|  | `heard`　📖 神與我 | `week-with-god-heard` | scripture | 信仰 | 3 |
|  | `people`　♢ 人 | `week-with-god-people` | people | 反思 | 2 |
|  | `next`　→ 下一週 | `week-with-god-next` | plan | 信仰 | 2 |
| **背經卡** `verse-memory`（預設不出現） | `card`　📖 這一節 | `verse-memory-card` | scripture | 信仰 | 5 |
| **講道筆記** `sermon-notes` | `info`　▤ 這一場 | `sermon-notes-info` | scripture | 信仰 | 4 |
|  | `notes`　✎ 筆記 | `sermon-notes-notes` | quote | 信仰 | 3 |
|  | `respond`　→ 我的回應 | `sermon-notes-respond` | reflection | 信仰 | 4 |
| **主日一分鐘回應** `sermon-quick`（預設不出現） | `one`　📖 今天的信息 | `sermon-quick-one` | scripture | 信仰 | 4 |
| **服事回顧** `serving-review`（預設不出現） | `what`　▶ 這次的服事 | `serving-review-what` | work | 信仰 | 2 |
|  | `heart`　◍ 我的心 | `serving-review-heart` | feelings | 信仰 | 3 |
|  | `next`　→ 接下來 | `serving-review-next` | plan | 反思 | 3 |
| **小組分享** `small-group` | `me`　☀ 我這一週 | `small-group-me` | checkin | 只記錄 | 4 |
|  | `word`　📖 經文與討論 | `small-group-word` | scripture | 信仰 | 3 |
|  | `pray`　🕊 彼此代禱 | `small-group-pray` | prayer | 禱告 | 2 |
|  | `next`　→ 這一週 | `small-group-next` | plan | 只記錄 | 2 |
| **難熬的一天** `hard-day` | `what`　▤ 發生了什麼 | `hard-day-what` | events | 反思 | 2 |
|  | `feel`　◍ 我的感覺 | `hard-day-feel` | feelings | 只記錄 | 3 |
|  | `sort`　⌥ 分一分 | `hard-day-sort` | reflection | 反思 | 3 |
|  | `next`　→ 接下來 | `hard-day-next` | plan | 反思 | 3 |
| **情緒盤點** `feelings` | `now`　◍ 此刻 | `feelings-now` | feelings | 只記錄 | 3 |
|  | `where`　⌕ 從哪裡來 | `feelings-where` | reflection | 反思 | 3 |
|  | `care`　♡ 怎麼照顧它 | `feelings-care` | plan | 反思 | 2 |
| **擔心的事，分一分** `worry-sort` | `dump`　▤ 先全部倒出來 | `worry-sort-dump` | worries | 只記錄 | 1 |
|  | `split`　⌥ 哪些是我能決定的 | `worry-sort-split` | worries | 反思 | 2 |
|  | `test`　⌕ 拿出來看一看 | `worry-sort-test` | reflection | 反思 | 4 |
|  | `do`　→ 今天要做的 | `worry-sort-do` | plan | 只記錄 | 3 |
| **情緒覺察（一分鐘）** `mood-quick`（預設不出現） | `now`　◍ 此刻 | `mood-quick-now` | feelings | 只記錄 | 5 |
| **三段回看 · 事情・感受・學到** `day-review` | `events`　① 發生了什麼 | `day-review-events` | events | 只記錄 | 2 |
|  | `feelings`　② 我怎麼了 | `day-review-feelings` | feelings | 反思 | 2 |
|  | `takeaway`　③ 我帶走什麼 | `day-review-takeaway` | reflection | 反思 | 2 |
| **我想成為什麼樣的人** `become` | `picture`　✦ 那個人的樣子 | `become-picture` | identity | 反思 | 3 |
|  | `today`　☀ 今天呢 | `become-today` | events | 反思 | 3 |
|  | `step`　→ 往前一步 | `become-step` | plan | 反思 | 3 |
| **高峰與低谷 · 得意時謙卑，難處中敬畏** `peaks-valleys` | `high1`　▲ 高峰 ① | ⊕ `peak` | events | 反思 | 5 |
|  | `low1`　▼ 低谷 ① | ⊕ `valley` | events | 信仰 | 5 |
|  | `high2`　▲ 高峰 ② | ⊕ `peak` | events | 反思 | 5 |
|  | `low2`　▼ 低谷 ② | ⊕ `valley` | events | 信仰 | 5 |
|  | `both`　✦ 合起來看 | `peaks-valleys-both` | reflection | 反思 | 3 |
| **反思膠囊 · 今天的三件事** `capsule` | `one`　① 第一件事 | ⊕ `capsule-thing` | reflection | 信仰 | 8 |
|  | `two`　② 第二件事 | ⊕ `capsule-thing` | reflection | 信仰 | 8 |
|  | `three`　③ 第三件事 | ⊕ `capsule-thing` | reflection | 信仰 | 8 |
|  | `sum`　✦ 收起來 | `capsule-sum` | plan | 反思 | 2 |
| **月回顧 · 這個月我變成了誰** `month-review` | `look_back`　▤ 這個月 | `month-review-look-back` | review | 只記錄 | 3 |
|  | `change`　✦ 我變了什麼 | `month-review-change` | reflection | 反思 | 4 |
|  | `people`　♢ 人 | `month-review-people` | people | 反思 | 2 |
|  | `next`　→ 下個月 | `month-review-next` | plan | 只記錄 | 2 |
| **目標檢視** `goal-check`（預設不出現） | `goal`　◎ 這個目標 | `goal-check-goal` | review | 只記錄 | 3 |
|  | `block`　⚠ 卡在哪 | `goal-check-block` | reflection | 反思 | 2 |
|  | `next`　→ 下一步 | `goal-check-next` | plan | 只記錄 | 2 |
| **創業日記 · 每天** `founder-daily` | `moved`　▶ 今天推進了什麼 | `founder-daily-moved` | work | 只記錄 | 3 |
|  | `bet`　◎ 我在賭什麼 | `founder-daily-bet` | work | 反思 | 3 |
|  | `stuck`　⚠ 卡住的地方 | `founder-daily-stuck` | work | 反思 | 3 |
|  | `me`　◍ 我這個人 | `founder-daily-me` | reflection | 反思 | 5 |
|  | `tomorrow`　→ 明天 | `founder-daily-tomorrow` | plan | 只記錄 | 2 |
| **決策紀錄** `decision-log` | `what`　◈ 這個決定 | `decision-log-what` | decision | 只記錄 | 4 |
|  | `know`　▤ 當時我知道什麼 | `decision-log-know` | decision | 反思 | 3 |
|  | `options`　⌥ 選項 | `decision-log-options` | decision | 反思 | 4 |
|  | `expect`　◎ 我預期會怎樣 | `decision-log-expect` | decision | 反思 | 4 |
|  | `later`　⟲ 事後回來寫 | `decision-log-later` | review | 反思 | 3 |
| **週回顧** `week-review` | `done`　✓ 這一週做完的 | `week-review-done` | review | 只記錄 | 2 |
|  | `not_done`　○ 沒做到的 | `week-review-not-done` | review | 反思 | 3 |
|  | `time`　◷ 時間花在哪 | `week-review-time` | review | 反思 | 3 |
|  | `people_self`　♢ 人與自己 | `week-review-people-self` | people | 反思 | 3 |
|  | `next`　→ 下一週 | `week-review-next` | plan | 只記錄 | 2 |
| **創業打卡（兩分鐘）** `founder-quick` | `today`　✓ 今天 | `founder-quick-today` | checkin | 只記錄 | 5 |
|  | `tomorrow`　→ 明天 | `founder-quick-tomorrow` | plan | 只記錄 | 1 |
| **假設驗證紀錄** `experiment-log`（預設不出現） | `bet`　◎ 假設 | `experiment-log-bet` | work | 反思 | 3 |
|  | `test`　⌥ 怎麼驗 | `experiment-log-test` | plan | 只記錄 | 3 |
|  | `later`　⟲ 事後回來寫 | `experiment-log-later` | review | 反思 | 4 |
| **客戶訪談筆記** `customer-note`（預設不出現） | `who`　▤ 這個人 | `customer-note-who` | people | 只記錄 | 2 |
|  | `heard`　✎ 聽到的 | `customer-note-heard` | quote | 只記錄 | 5 |
|  | `me`　◍ 我自己 | `customer-note-me` | reflection | 反思 | 2 |
| **隨手記 · 一則一則** `jot` | `notes`　✎ 今天記下的 | ⊕ `notes-list` | events | 只記錄 | 1 |
|  | `word`　📖 從聖經來的回應 | `jot-word` | scripture | 信仰 | 2 |
| **三行日記** `three-lines` | `three`　✎ 今天三行 | `three-lines-three` | events | 只記錄 | 4 |
| **感恩清單** `gratitude` | `list`　♡ 今天的感恩 | `gratitude-list` | gratitude | 只記錄 | 3 |
|  | `deeper`　✦ 再想一層 | `gratitude-deeper` | reflection | 反思 | 2 |
| **晚間回顧（三分鐘）** `evening-review` | `day`　☾ 今天 | `evening-review-day` | checkin | 只記錄 | 4 |
|  | `close`　→ 收起來 | `evening-review-close` | plan | 反思 | 2 |

合計：41 個組合、135 個段落、379 題 → **124 個內建積木**（117 個段落一對一、18 個段落併成 7 個）、345 題（併掉的 34 題是重複的那幾份）。另有 3 個新的通用積木（`note`、`quote`、`kept`，見第 2.1 節），一共 127 個。

### 3.4 標題重複的段落（19 個標題；原本的 21 個題組裡是 5 個）

標題一樣不等於內容一樣：逐一比過題目之後的判定。

| 標題 | 出現在 | 判定 |
|---|---|---|
| 收起來 | `capsule.sum`、`evening-review.close` | 不併：題目不同（今天的收穫與一句話／想放下的事與明天第一件事） |
| 發生了什麼 | `day-review.events`、`hard-day.what`、`repent-respond.what` | 不併：三段的題目不同（事情＋最佔心思的一件／事實與解讀分開／事實＋屬於哪一類＋真正想要的） |
| 事後回來寫 | `decision-log.later`、`experiment-log.later` | 不併：題目與選項都不同（決定好不好／假設成不成立） |
| 今天 | `evening-review.day`、`founder-quick.today`、`scripture-fill.today` | 不併：三段的題目完全不同（晚間勾選／創業打卡／填空句＋心情） |
| 此刻 | `feelings.now`、`mood-quick.now` | 不併：選項組不同（20 個情緒字＋強度／分數＋12 個字＋身體＋來源＋需要） |
| 明天 | `founder-daily.tomorrow`、`founder-quick.tomorrow` | 不併：一段兩題、一段一題（只有「明天最重要的一件事」那一句一樣） |
| 感恩事項 | `free-bullets.thanks`、`walk-with-jesus.thanks` | **併** → `thanks-list` |
| 代禱事項 | `free-bullets.pray`、`walk-with-jesus.pray` | **併** → `prayer-list` |
| 接下來 | `hard-day.next`、`serving-review.next` | 不併：題目與選項不同 |
| 禱告 | `lectio.pray`、`scripture-fill.pray` | 不併：填空句不同，`scripture-fill.pray` 還多一題清單 |
| 人 | `month-review.people`、`week-with-god.people` | 不併：題目不同（要謝謝的人、還欠一句話／該和好的人、祝福了誰） |
| 認罪 | `prayer-acts.confess`、`repent-respond.confess` | 不併：題目不同；共同的「領受赦免」選項進詞彙表 `received` |
| 代禱 | `quick-checkin.pray`、`three-part.pray` | `quick-checkin.pray` **併** → `prayer-list`；`three-part.pray` 不併（同一段有代禱、感恩兩題，拆開會多印一個段落標題） |
| S 經文 | `soap-full.s`、`soap-quick.s` | 不併：簡短版兩題短句、完整版一題短句一題抄經文（`soap-quick.s` **併** → `passage-line`，跟 `lectio.read`） |
| O 觀察 | `soap-full.o`、`soap-quick.o` | 不併：簡短版勾選＋一句、完整版清單＋兩句 |
| A 應用 | `soap-full.a`、`soap-quick.a` | 不併：題目與選項不同 |
| P 禱告 | `soap-full.p`、`soap-quick.p` | 不併：簡短版填空句、完整版一段文字 |
| 靈修 | `three-part.devotion`、`walk-with-jesus.word` | 不併：題目不同（經文進度＋觀察＋應用／經文＋默想＋兩題勾選） |
| 下一週 | `week-review.next`、`week-with-god.next` | 不併：題目不同（下週三件事＋週一第一件事／讀經進度＋最想做好的一件事） |

### 3.5 跨題組重複的題目 id（50 個；原本的 21 個題組裡是 18 個）

同一個題組裡沒有任何重複的題目 id（程式核對過），所以舊日記照它當時的題組轉換是確定的。跨題組重複的 id 絕大多數**不是同一題**，只是剛好取了同一個短名字（少數幾個字樣相同，但所在段落的其他題目不同，所以段落不併）；以前換題組時，舊答案會被當成新題組那一題的答案。現在答案綁在「積木＋第幾個」上，這些 id 不再相撞，也不需要改名。

| 題目 id | 出現在（題組.段落） | 處理 |
|---|---|---|
| `act` | `oia-study.a`、`sermon-notes.respond`、`sermon-quick.one`、`small-group.next`、`soap-full.a`、`soap-quick.a` | 6 處各留在自己的積木 |
| `ask` | `founder-daily.stuck`、`quick-checkin.checks`、`sermon-notes.notes`、`walk-with-jesus.word` | 4 處各留在自己的積木 |
| `best` | `evening-review.day`、`month-review.look_back` | 2 處各留在自己的積木 |
| `biggest` | `capsule.sum`、`day-review.events` | 2 處各留在自己的積木 |
| `body` | `hard-day.feel`、`mood-quick.now` | 2 處各留在自己的積木 |
| `care` | `evening-review.day`、`small-group.next` | 2 處各留在自己的積木 |
| `cost` | `become.today`、`decision-log.options` | 2 處各留在自己的積木 |
| `energy` | `evening-review.day`、`founder-daily.me`、`founder-quick.today` | 3 處各留在自己的積木 |
| `evidence` | `founder-daily.bet`、`worry-sort.test` | 2 處各留在自己的積木 |
| `fact` | `hard-day.what`、`repent-respond.what`、`three-lines.three` | 3 處各留在自己的積木 |
| `facts` | `decision-log.know`、`oia-study.o` | 2 處各留在自己的積木 |
| `feel` | `day-review.feelings`、`lament.tell`、`three-lines.three` | 3 處各留在自己的積木 |
| `first` | `evening-review.close`、`week-review.next` | 2 處各留在自己的積木 |
| `forgiven` | `prayer-acts.confess`、`repent-respond.confess` | 2 處各留在自己的積木 |
| `gratitude` | `free-bullets.thanks`、`quick-checkin.thanks`、`three-part.pray`、`walk-with-jesus.thanks` | 3 處是同一題，併進 `thanks-list`．`gratitude`；其餘 1 處各留在自己的積木 |
| `heart` | `examen.still`、`intercession.answered` | 2 處各留在自己的積木 |
| `kind` | `experiment-log.bet`、`repent-respond.what`、`sermon-notes.respond`、`sermon-quick.one` | 4 處各留在自己的積木 |
| `learned` | `day-review.takeaway`、`three-part.reflect` | 2 處各留在自己的積木 |
| `level` | `feelings.now`、`verse-memory.card` | 2 處各留在自己的積木 |
| `line` | `experiment-log.bet`、`lectio.pray`、`repent-respond.confess`、`soap-quick.s`、`thanks-to-god.pray` | 1 處是同一題，併進 `passage-line`．`line`；其餘 4 處各留在自己的積木 |
| `looking` | `quick-checkin.checks`、`walk-with-jesus.review` | 2 處各留在自己的積木 |
| `main` | `founder-quick.today`、`oia-study.i` | 2 處各留在自己的積木 |
| `mine` | `hard-day.sort`、`small-group.word` | 2 處各留在自己的積木 |
| `mood` | `hard-day.feel`、`scripture-fill.today` | 2 處各留在自己的積木 |
| `need` | `hard-day.sort`、`mood-quick.now`、`serving-review.next` | 3 處各留在自己的積木 |
| `one` | `founder-quick.tomorrow`、`month-review.next`、`soap-quick.o`、`week-with-god.next` | 4 處各留在自己的積木 |
| `one_thing` | `examen.tomorrow`、`founder-daily.tomorrow` | 2 處各留在自己的積木 |
| `others` | `lament.ask`、`prayer-acts.ask` | 2 處各留在自己的積木 |
| `passage` | `lectio.read`、`oia-study.o`、`sermon-notes.info`、`sermon-quick.one`、`small-group.word`、`soap-full.s`、`soap-quick.s`、`three-part.devotion`、`walk-with-jesus.word` | 2 處是同一題，併進 `passage-line`．`passage`；其餘 7 處各留在自己的積木 |
| `people` | `quick-checkin.checks`、`soap-full.o` | 2 處各留在自己的積木 |
| `pray` | `soap-full.p`、`soap-quick.p` | 2 處各留在自己的積木 |
| `prayer` | `free-bullets.pray`、`quick-checkin.pray`、`scripture-fill.pray`、`three-part.pray`、`walk-with-jesus.pray`、`week-with-god.habit` | 3 處是同一題，併進 `prayer-list`．`prayer`；其餘 3 處各留在自己的積木 |
| `quote` | `sermon-notes.notes`、`sermon-quick.one` | 2 處各留在自己的積木 |
| `rest` | `week-review.people_self`、`week-with-god.habit` | 2 處各留在自己的積木 |
| `score` | `evening-review.day`、`mood-quick.now` | 2 處各留在自己的積木 |
| `sorry` | `examen.confess`、`prayer-acts.confess` | 2 處各留在自己的積木 |
| `state` | `decision-log.know`、`founder-daily.me`、`small-group.me` | 3 處各留在自己的積木 |
| `step` | `goal-check.next`、`hard-day.next`、`repent-respond.respond` | 3 處各留在自己的積木 |
| `still` | `goal-check.block`、`lectio.rest`、`month-review.change` | 3 處各留在自己的積木 |
| `tell` | `hard-day.next`、`oia-study.a` | 2 處各留在自己的積木 |
| `three` | `gratitude.list`、`thanks-to-god.where`、`week-review.next` | 3 處各留在自己的積木 |
| `time` | `founder-quick.today`、`prayer-acts.ask` | 2 處各留在自己的積木 |
| `tome` | `sermon-notes.respond`、`soap-full.a` | 2 處各留在自己的積木 |
| `type` | `customer-note.who`、`decision-log.what` | 2 處各留在自己的積木 |
| `verse` | `lament.trust`、`repent-respond.confess` | 2 處各留在自己的積木 |
| `wake` | `quick-checkin.checks`、`walk-with-jesus.day` | 2 處各留在自己的積木 |
| `when` | `goal-check.next`、`worry-sort.do` | 2 處各留在自己的積木 |
| `why` | `decision-log.options`、`goal-check.block`、`lectio.think`、`week-review.not_done` | 4 處各留在自己的積木 |
| `word` | `lectio.read`、`week-with-god.heard` | 1 處是同一題，併進 `passage-line`．`line`；其餘 1 處各留在自己的積木 |
| `work` | `quick-checkin.checks`、`walk-with-jesus.day` | 2 處各留在自己的積木 |

併積木時改了名字的題目 id 一共 47 個（都列在 3.2 最後一欄）；其餘 332 個題目 id 一個字都不變。

### 3.6 共用的選項組（進詞彙表 `option_sets`）

選項字樣完全一樣、在兩個以上的積木出現的選項組，改成引用詞彙表（`"options": {"set": "…"}`）；只用一次的選項照舊寫在積木裡。

| 選項組 id | 選項（id：字樣） | 用的地方 | 舊選項 id 要換的 |
|---|---|---|---|
| `yes_no` | yes：有、no：沒有 | 15 題：`founder-quick.today`．`users`、`quick-checkin.checks`．`wake`、`quick-checkin.checks`．`work`、`quick-checkin.checks`．`ask`、`quick-checkin.checks`．`people`、`walk-with-jesus.day`．`wake`、`walk-with-jesus.day`．`meal`、`walk-with-jesus.day`．`work`、`walk-with-jesus.day`．`commute`、`walk-with-jesus.day`．`home`、`walk-with-jesus.day`．`meet`、`walk-with-jesus.word`．`ask`、`walk-with-jesus.word`．`obey`、`walk-with-jesus.review`．`pleasing`、`walk-with-jesus.review`．`displeasing` | （不用換） |
| `score_1_5` | r1：1、r2：2、r3：3、r4：4、r5：5 | 3 題：`evening-review.day`．`score`、`goal-check.goal`．`progress`、`mood-quick.now`．`score` | （不用換） |
| `energy` | good：還很好、ok：普通、empty：快沒電了 | 3 題：`evening-review.day`．`energy`、`founder-daily.me`．`energy`、`founder-quick.today`．`energy` | `evening-review.day`．`energy`：o1→good、o2→ok、o3→empty；`founder-quick.today`．`energy`：o1→good、o2→ok、o3→empty |
| `received` | yes：領受了、half：半信半疑、no：還放不下 | 3 題：`examen.confess`．`received`、`prayer-acts.confess`．`forgiven`、`repent-respond.confess`．`forgiven` | `prayer-acts.confess`．`forgiven`：o1→yes、o2→half、o3→no；`repent-respond.confess`．`forgiven`：o1→yes、o2→half、o3→no |
| `enough` | good：滿意、ok：還可以、low：缺乏 | 3 題：`quick-checkin.checks`．`looking`、`walk-with-jesus.review`．`looking`、`week-with-god.habit`．`prayer` | `week-with-god.habit`．`prayer`：o1→good、o2→ok、o3→low |
| `confidence` | high：很有把握、mid：五五波、low：其實是賭的 | 2 題：`decision-log.expect`．`confidence`、`experiment-log.bet`．`sure` | `experiment-log.bet`．`sure`：o1→high、o2→mid、o3→low |
| `sermon_response` | o1：要順服、o2：要悔改、o3：要相信、o4：要感謝、o5：要去行動、o6：還要再想想 | 2 題：`sermon-notes.respond`．`kind`、`sermon-quick.one`．`kind` | （不用換） |
| `rest` | yes：有、barely：勉強、no：完全沒有 | 2 題：`week-review.people_self`．`rest`、`week-with-god.habit`．`rest` | `week-with-god.habit`．`rest`：o1→yes、o2→barely、o3→no |

8 個選項組、33 題。「有／沒有」一共 15 題（原本的 21 個題組裡是 14 題）。
另外有 4 組選項原本各重複 2～3 次，併積木之後只剩一份，留在積木裡、不進詞彙表：`capsule.one`．`a_feel`、`capsule.two`．`b_feel`、`capsule.three`．`c_feel`；`capsule.one`．`a_verdict`、`capsule.two`．`b_verdict`、`capsule.three`．`c_verdict`；`peaks-valleys.high1`．`h1_react`、`peaks-valleys.high2`．`h2_react`；`peaks-valleys.low1`．`l1_react`、`peaks-valleys.low2`．`l2_react`。

## 4. 舊日記怎麼轉（schema 1 → 2）

> 這一節只是寫下來的規則。**現在沒有任何轉換程式在跑**；擁有者審過 ADR-0010 第 5 節之後才會動到真的資料。

### 4.1 什麼時候、怎麼保證不弄丟

1. **什麼時候**：0.2.0 的程式第一次打開一個人的日記本、發現主檔的 `schema` 是 1 的時候。整個過程握著這個人的寫入鎖。
2. **先備份整本**：留一份**手動等級**的備份（不會被自動清掉），名字帶 `before-blocks`。主檔那一份照 0.1.0 的備份格式原樣存（所以認得舊格式的程式也讀得懂）；
   設定檔（自己的題組在裡面）另外存一份在旁邊。備份寫不進去＝不轉、這次指令回一句「還沒辦法升級日記本」並照舊格式唯讀。
3. **全部在記憶體裡轉完才存**：中途出任何錯＝什麼都不存，主檔還是 schema 1，下次再試。
4. **轉完記一筆**（設定檔的 `migration`）：從哪一版、什麼時候、備份叫什麼、舊的幾篇、新的幾篇、併了幾天、幾個答案降成純文字。
   第一個回覆裡用一句話告訴使用者這些數字。
5. **只轉一次**：`schema` 是 2 就不再轉。
6. 歷史版本（`revisions`）、垃圾桶、舊的整份備份、舊的匯出檔**不在這時候轉**，各自在被拿出來用的時候照同一套規則轉（第 4.6 節）。
7. **不能退回舊版**：轉過之後，0.1.0 的程式讀不懂新的主檔（SYNOX 的規矩也是不服務降級）。真的要退，只能靠第 2 點那份備份。
8. **跟 SYNOX 的資料版本機制的關係**（`pack.json` 的 `data_schema`＋`migrations.py`）：那個機制的每一步一次只拿到一個檔、不能用工具自己的模組；
   日記的轉換要同時看主檔、設定檔（自己的題組）與內建的對照表。所以**真正的轉換由工具自己在第一次打開時做**，看的是主檔裡本來就有的 `schema`。
   要不要另外宣告 `data_schema`（好處：SYNOX 的升級報告會先寫「資料會升級」、SYNOX 自己也多留一份備份）【待實測】：
   先確認它的步驟讀不讀得到另一個檔與工具資料夾裡的資料檔；確認之前不宣告。

### 4.2 一篇舊日記照哪一份對照表

舊日記是 `{題目 id: 答案}`，加上它當時的題組 id。同一個題組裡題目 id 不會重複，所以對得回去：

| 這篇的題組是 | 對照表 |
|---|---|
| 這個人**自己存過**的題組（設定檔 `templates` 裡有這個 id，包含他改過的內建題組） | 當場產生：每個段落變成他自己的一塊積木，id＝`<題組 id>-<段落 id>`（已經有人用就在後面加 `-2`、`-3`…；超過 64 字就截短再加序號），題目 id、選項、字樣全部不變；題組變成自己的組合，同一個 id |
| 內建的 41 個之一（沒改過；藏起來的、沒拿出來的也算） | `content/migrate/v1.json`：第 3.3 節的表（段落 → 積木與那一列的覆寫）、第 3.2 節的題目改名、第 3.6 節的選項 id 對照 |
| 都找不到（題組被刪了） | 沒有對照表：整篇降成純文字（第 4.5 節） |

`content/migrate/v1.json` 是資料檔、凍結的：`{"<題組 id>": {"blocks": [{"section", "block", "look"}], "fields": {"<舊題目 id>": [第幾塊, "<新題目 id>"]}, "options": {"<舊題目 id>": {"<舊選項 id>": "<新選項 id>"}}}}`。
它也是**舊指令繼續能用**的依據：`put`、`put_ai`、`overwrite`、`show`、`export` 的 `template` 與題目 id 參數，執行時照同一份表找到是哪一塊的哪一題（第 7.3 節）。

### 4.3 一篇舊日記 → 幾塊實例

照舊題組的段落順序，**每個段落一塊**（空的也建，這樣編輯畫面看到的跟以前一樣、輸出的色點順序也一樣）：

| 舊的 | 新的 |
|---|---|
| 段落 | 一個實例：`block`＝對照表的積木、`n`＝這一天這種積木的第幾個、`look`＝對照表那一列的覆寫、`from`＝舊日記編號 |
| `answers[題目 id]` | `answers[新題目 id]`；勾選題先照選項 id 對照換過 |
| `field_colors[題目 id]` | `colors[新題目 id]` |
| `provenance.fields[題目 id]`（AI 整理的標記與那一題的原文） | `marks[新題目 id]`，原樣 |
| 這一塊有任何一題標了 AI | `author`＝`ai`；都沒有＝`me`（舊資料分不出 `ai-edited`） |
| 不屬於這個題組的答案（以前換題組留下來、平常不顯示的） | 一塊 `kept` 實例，`hidden: true`：一個答案一行「`<舊題目 id>`：內容」。不印（跟以前一樣），編輯畫面看得到 |
| 形狀不對的答案（勾選題存了不認得的選項、該是清單卻不是…） | 一樣進那一塊 `kept`（`hidden: true`），原樣當文字留著，並算進「降成純文字」的數字 |
| `title`、`theme`、`layout`、`created_at` | 見 4.4 |
| `closing` 與 `provenance.fields.closing` | `closing`、`closing_label`（那個題組的 `closing_label`）、`closing_mark` |
| `provenance.source_text` | `source_text` 的一段、`segments` 的一項（`explicit: false`、不重新切）；這篇的每一塊 `source` 指到它。沒有原文＝`source: null` |

**驗收的閘門**：一天只有一篇、題組是內建 41 個之一的舊日記，轉換前後用同一個版型、同一個紙色輸出，HTML 與卡片 SVG **每一個位元組都一樣**
（第 11 節；現有的 `tests/test_diary_parity.py` 那 95 頁、60 張卡片也要原樣通過）。

### 4.4 同一天有好幾篇 → 併成一篇

0.1.0 是「一天、一個題組一篇」，所以同一天可以有好幾篇（最常見：一篇隨手記＋一篇請 AI 整理進別的題組的）。規則：

| 項目 | 規則 |
|---|---|
| 順序 | 照舊日記的編號由小到大，一篇的實例接在前一篇後面；每一塊都帶 `from`＝它原本那一篇的編號 |
| 編號 | 新的一篇用**最小的**舊編號；其他編號記進 `merged_from`，並寫進主檔的 `entry_alias`。之後 `show 13`、`title 13 …` 這種指定舊編號的指令照樣找得到這一天 |
| `template`、`layout`、`theme` | 用**字數最多**的那一篇的（一樣多就用編號小的） |
| `title` | 不是空的、不重複的標題，照順序用「｜」接起來，超過 120 字就截掉 |
| 結語 | 照順序第一個不是空的結語留在 `closing`（`closing_label` 用它那一篇題組的字樣）。**其他不是空的結語各變成一塊 `note`**，放在它那一篇的實例後面：標題＝它原本的結語字樣（例「寫給自己的話」）、題目字樣「結語」、內容原樣；AI 整理的標記照搬 |
| 原文 | 每一篇的 `provenance.source_text` 照順序各成一段（內容一樣的不重複放） |
| `created_at`／`updated_at` | 最早的／最晚的 |

什麼都不丟：每一題的答案、顏色、標記、結語、標題、原文都在新的那一篇裡。

### 4.5 轉不了的，降成純文字

| 情況 | 變成什麼 |
|---|---|
| 題組已經不存在 | 一塊看得到的 `kept`：一個答案一行「`<題目 id>`：內容」（清單的每一項各一行）；`template` 留舊的題組 id，輸出頁首照 0.1.0 寫「…（題組已刪除）」 |
| 某一題形狀不對、或這個題組沒有這一題 | 第 4.3 節：進 `hidden` 的 `kept` |
| 之後（轉換完）某個自己做的積木被刪掉 | 輸出與畫面把那一塊當 `kept` 畫（答案還在實例裡，把積木放回來就恢復） |

降成純文字的那一頁長得跟 0.1.0 的「保留下來的內容」不完全一樣（以前是一個答案一題、現在是一行一個），這條路不在「一個位元組都不變」的保證裡。

### 4.6 歷史版本、垃圾桶、備份、匯出檔

| 東西 | 規則 |
|---|---|
| 舊的歷史版本 | 留在原地、標成舊格式。`history` 照樣列得出來。`restore` 一個舊格式的版本：把那個版本單獨照 4.3 轉成實例，**只換掉現在那一天裡 `from` 是那個舊編號的實例**（結語是那一篇來的也一起換），同一天其他篇來的內容不動；換之前照舊先留一版 |
| 新的歷史版本 | 存整天的那一篇（跟 0.1.0 一樣的時機：內容變短之前一定留、平常隔一段時間留一次） |
| 垃圾桶裡的舊日記 | `undelete`：那一天已經有一篇＝照 4.4 接在後面；沒有＝照 4.3 變成新的一篇 |
| 舊的整份備份 | 不動。`backup_restore` 還原之後主檔是 schema 1，馬上照這一節再轉一次（先備份） |
| 舊的匯出檔（`version: 1`） | `import` 時照這一節轉。`export_all` 改寫 `version: 2`（多了 `blocks`、`vocab`；`templates` 是組合） |

## 5. 輸入的文字格式

只有一種格式：**純文字**。符號都可以不打。

### 5.1 行首的三個符號（全形、半形都收）

| 符號 | 意思 | 例 |
|---|---|---|
| `＋` 或 `+` | 從這一行開始是新的一塊 | `＋今天去了海邊` |
| `＋<步驟>` | 新的一塊，而且指定步驟。`＋` 後面到第一個空白、`：` 或換行之前的字，對得上詞彙表 `steps` 的 id、`label` 或 `words` 才算；對不上＝整行都是內容 | `＋感恩 同事借我傘`、`＋代禱：外婆的檢查` |
| `＞` 或 `>` | 這一行是引用的經文或別人的話 | `＞凡事謝恩` |
| `＃<標籤>` 或 `#<標籤>` | 加一個標籤；一行可以好幾個，用空白隔開 | `＃雨天 ＃加班` |

- 符號只看**行首**（前面的空白不算）。行中間的 `+`、`>`、`#` 就是普通的字。
- 真的要用這三個字當一行的開頭：前面加一個 `\`（`\+1 分`）。存原文時 `\` 留著，放進積木時拿掉。
- 標籤記在這一天的 `tags`（不管寫在哪一塊）；`segments` 裡也記它是寫在哪一段。標籤那一行不算內容。
- `＞` 的那一行：前面有一塊正在寫＝屬於那一塊；沒有＝自己成一塊（看起來像經文出處＝步驟 `scripture`，不然＝`quote`）。

### 5.2 沒打符號時怎麼切

斷在哪裡**只看三件事**，所以同樣的字一定切出同樣的結果：

1. 每一次存的一段（Telegram 的一則訊息、畫面按一次「存成今天的原文」）是一個邊界；
2. 空行是一個邊界；
3. 開頭是 `＋` 的行是一個邊界。

關鍵字與長度**不決定斷在哪**，只決定「建議放哪一塊」：用 `content/suggest.json` 現有的那一套線索（一個詞對到哪些步驟、幾分），
分數最高的線索的第一個步驟就是這一段的建議步驟；都沒對到＝`events`。**不叫模型。**
手機上分三則訊息打，跟一次打完中間空兩行，結果一樣：整天的原文是同一份。

`segments` 的每一項：`{"text", "step", "explicit", "quotes"?, "tags"?}`（`text`＝拿掉符號之後的內容；`explicit`＝步驟是不是作者用 `＋` 指定的）。

### 5.3 一段話放進哪一塊（`compose` 做的事；照規則、不叫模型）

| 這一段 | 放哪裡 |
|---|---|
| 作者指定了步驟 | 這一天套的組合裡有一塊空的、步驟一樣的 → 放那一塊；沒有 → 新增 `steps[].block` 那一塊 |
| 沒指定、線索對到某個步驟（不是 `events`） | 同上 |
| 沒指定、也沒對到（`events`） | 留在「隨手記」那一塊（`notes-list`），一段一行 |
| 自己成一塊的引文 | 一塊 `quote` |

- 內容**原樣**放進那一塊第一個能打字的題目（清單＝一行一項、一段字＝整段、一句＝第一行）；其餘題目留空，等作者或 AI 填。這一塊 `author` 是 `me`、`source` 是那一段的編號。
- 屬於這一塊的 `＞` 引文：這一塊有 id 是 `passage`、`verse`、`quote`、`line` 的題目而且是空的 → 第一句引文放那一題；其餘留在內容裡、行首保留「＞」。
- 放進積木的字會照詞彙表 `people` 把聽錯的人名換掉，回覆列出換了哪幾個；**原文不換**。
- 已經放過的段落不會再放一次（`compose` 再叫幾次都一樣）。從「隨手記」搬到別塊的那一行是搬、不是刪；作者改過的行不搬。

### 5.4 交給 AI 整理

畫面不能直接叫 AI（第 12 節）。所以「交給 AI 整理」＝`compose`（`pending=yes`）：存原文、照規則分好塊、把這一天標成 `pending`。
使用者接著在 SYNOX 的聊天說一句（例「整理今天的日記」），AI 用 `show` 看到 `pending` 與每一塊的原樣內容，一塊一塊 `rewrite`。
挑哪幾塊是規則做的，模型只做「填好、順過」這一件事。第一次 `rewrite` 或 `put_ai` 之後 `pending` 清掉。

## 6. 編號定址

- 預覽、輸出、回覆裡，每一塊前面有一個編號：①②③…⑳，第 21 塊起寫成 `(21)`。
- **編號＝這一塊在這一天裡的位置**（`hidden` 的不算）。搬動、新增、刪除之後編號會變，所以**每一個會改東西的回覆都重新列一次**：「①感恩事項 ②發生的事 ③代禱」。
- 結語沒有編號，寫 `closing`。
- 指令的 `no` 欄位收：`2`、`②`、`(21)`；或不會變的身分 `thanks-list#1`（積木 id＋`#`＋第幾個）；或 `closing`。
- 某一題：`no` 加 `field`（題目 id，或 `1`、`2`…＝這一塊的第幾題）。清單的某一行：再加 `row`（從 1 開始）。「②的第二行改成…」＝`no=2 field=1 row=2`。
- 要不要顯示編號是設定 `block_numbers`：`preview`（預設：畫面預覽與回覆有，輸出的檔沒有）／`always`／`never`。`export` 的 `numbers=yes|no` 可以只改那一次。
  輸出的檔要顯示編號時，編號接在標題前面（「① 感恩事項」），版型檔不用改；不顯示時輸出跟 0.1.0 一個位元組都不差。
- 回覆一定帶日記編號與日期，而且寫清楚記在哪一天：「記在 1 月 14 日（凌晨 4 點前算前一天）　#12」。括號那一句只在 `day_start_hour` 不是 0、而且現在還沒過那個鐘點時出現。

## 7. 指令表

### 7.1 規則

- 指令是 `/diary_<名字>`（`jot` 是 `/diary`）；AI 看到的工具名是 `diary__<名字>`。名字都是小寫英數字與 `_`。
- 0.1.0 的 39 個指令**一個都不拿掉**，名字與原本的欄位都還在（只加欄位、把必填放寬）；新的 22 個照這次重做的設計摘要裡的名字，一個字都沒改。合計 61 個。
- 同一個函式給三個地方用：聊天打字、AI 當工具、畫面的同名動作。**畫面的每個動作都有同名、同危險程度的指令**（SYNOX 載入時核對）。
- **危險程度是寫死在指令上的**（SYNOX 的規矩，不能看這次改幾處再決定）。所以「改很多」不是同一個指令變危險，而是安全的那個指令**拒絕**、請你改用危險的那個：

| 你要做的 | 走哪個指令 | 程度 |
|---|---|---|
| 改一題、改一行、接一句 | `answer_set` | WRITE：直接做，回覆附改之前與改之後 |
| 換幾個字（一次最多 5 處） | `text_replace` | WRITE：同上。會改到超過 5 處＝不做，回一句「一塊一塊改，或用 overwrite 整塊換」 |
| AI 把一塊整理過（作者原本的留在 `original`，原文不動） | `rewrite` | WRITE：救得回來（`undo`、`original`、歷史版本） |
| 把作者寫過的幾題整個換掉、不留原本的 | `overwrite` | DANGER：AI 要先送確認卡 |
| 刪一塊、刪一篇、永久刪除、刪積木、刪組合、刪備份、整本還原 | `block_rm`、`rm`、`purge`、`block_delete`、`tpl_rm`、`backup_rm`、`backup_restore`、`import_replace`、`layout_rm` | DANGER |

- 每個欄位最多 2000 字、一次最多 20 個欄位（SYNOX 的上限）。很長的一天分次寫——一塊一次，本來就是這個形狀。
- 照位置填：前面幾格是必填欄位，**最後一格吃掉剩下的字**；也可以寫 `key=value`。
- `date` 收 `YYYY-MM-DD`、`today`、`yesterday`、今天、昨天（照 `day_start_hour` 換日）；沒給＝今天。

### 7.2 沿用的 39 個（「改」＝行為或欄位有變）

「誰叫」：畫面＝完整畫面的動作（①②③ 是分頁）或讀；AI＝給 AI 當工具；聊天＝人打字。每個指令人都打得了，下表只在「聊天」是主要用法時才寫；
哪些開給 AI 以第 7.4 節為準。

| 指令 | | 程度 | 欄位（* 必填） | 誰叫 | 做什麼 |
|---|---|---|---|---|---|
| `jot` | 改 | WRITE | text*、date（新） | 畫面①動作「存成今天的原文」、AI、聊天（`/diary 今天很好`） | 把這段話接在那一天的原文後面，同時在「隨手記」那一塊多一行。不蓋掉任何東西 |
| `put` | 改 | WRITE | date*、template*、answers*、merge、format | AI、聊天 | 把作者的話寫進幾題，只填空的。`answers` 的鍵可以是舊的題目 id（照 `template` 對）或「編號.題目 id」（第 7.3 節） |
| `put_ai` | 改 | WRITE | date*、template*、answers* | AI | AI 整理的版本：標「AI 整理」、附原文、不蓋作者寫的。定址同 `put` |
| `overwrite` | 改 | DANGER | date*、template*、fields*、author*、answers* | AI（確認卡）、聊天 | 換掉點名的幾題，不留原本的。`template` 寫 `-`＝不經組合，`fields` 用「編號.題目 id」 |
| `show` | 改 | READ | date、template、id、no（新） | 畫面讀、AI、聊天 | 那一天寫了什麼：每一塊帶編號。給 `no`＝只看那一塊，連每一題的題型、選項、怎麼填 |
| `list` | | READ | n | 畫面讀（最近的日記）、AI | 最近寫過的：日期、組合、字數、編號 |
| `templates` | | READ | structure、reflection、flow、tag | 畫面讀、AI | 有哪些組合（可以篩） |
| `template` | 改 | READ | template* | 畫面讀、AI | 一個組合用了哪幾塊、每一塊的每一題 |
| `suggest` | 改 | READ | text（原本必填，改成選填）、date（新）、limit | 畫面讀（①邊打邊分段）、AI | 替一段話切段、每一段建議放哪一塊、整體最像哪幾個組合，都附理由。不給 `text`＝用那一天存的原文。不叫模型 |
| `categories` | | READ | — | 畫面讀、AI | 照分類看有哪些組合 |
| `layouts`、`themes` | | READ | — | 畫面讀、AI | 版型、紙張顏色有哪些 |
| `export` | 改 | READ | date、template、id、format、layout、theme、width、paper、gift、gift_message、numbers（新） | AI、聊天 | 做成一頁 HTML＋一張卡片 SVG，傳給你。先送 HTML 與一句摘要；卡片做不出來不擋 |
| `image_prompt` | | READ | date、template、id、style | AI、聊天 | 畫圖用的 prompt |
| `title` | | WRITE | id*、title | 畫面②動作、AI | 替那一天取標題（這次重做的設計摘要裡寫的 `diary_title` 就是它） |
| `switch` | 改 | WRITE | id*、template* | 畫面②動作「換組合」、AI | 套用另一個組合：照它的順序排、缺的積木補上空的；**原本的每一塊都留著**（組合裡沒有的排在後面），答案一個都不動 |
| `rm` | | DANGER | id* | 畫面②動作（最近的日記）、AI（確認卡） | 刪掉那一天（進垃圾桶） |
| `tidy` | | WRITE | — | AI、聊天 | 清掉完全空白的日記（進垃圾桶） |
| `history` | | READ | id* | 畫面讀、AI | 那一天的歷史版本 |
| `restore` | 改 | WRITE | revision* | 畫面③動作、AI | 放回某個歷史版本（舊格式的版本照第 4.6 節） |
| `trash` | | READ | — | 畫面讀、AI | 垃圾桶 |
| `undelete` | 改 | WRITE | id* | 畫面③動作、AI | 從垃圾桶救回來（舊日記照第 4.6 節） |
| `purge` | | DANGER | id* | AI（確認卡）、聊天 | 從垃圾桶永久刪除 |
| `backups` | | READ | — | 畫面讀、AI | 整本的備份與狀態 |
| `backup` | | WRITE | — | 畫面③動作、AI | 現在備份一份 |
| `backup_restore` | 改 | DANGER | name* | 畫面③動作、聊天 | 整本還原成某一份備份（舊格式的還原後馬上轉換） |
| `backup_rm` | | DANGER | name* | 聊天 | 刪掉一份備份 |
| `export_all` | 改 | READ | — | 聊天（只收本人） | 匯出整本（`version: 2`） |
| `import` | 改 | WRITE | — | 聊天（只收本人） | 匯入（合併）；舊格式的檔照第 4 節轉 |
| `import_replace` | 改 | DANGER | — | 聊天（只收本人） | 匯入並取代 |
| `tpl_save` | 改 | WRITE | json* | 畫面③動作「存組合」、AI | 新增或修改一個組合（第 2.2 節的 JSON）；舊格式的題組 JSON 也收 |
| `tpl_rm` | | DANGER | template*、force | 畫面③動作、AI（確認卡） | 刪掉一個組合（日記不會不見） |
| `tpl_restore` | | WRITE | template* | 畫面③動作、AI | 把一個內建組合放回來 |
| `layout_rm` | | DANGER | layout* | 聊天 | 刪掉一個版型 |
| `layout_restore` | | WRITE | layout* | 聊天 | 把一個內建版型放回來 |
| `settings` | | READ | key | 畫面讀、AI | 每一個設定 |
| `settings_set` | 改 | WRITE | key*、value* | 畫面③動作、AI | 改一個設定（多了 `block_numbers`） |
| `setup` | | READ | — | 畫面讀、AI | 這份日記的狀態、還沒拿出來的內建組合 |
| `setup_init` | | WRITE | preset* | 畫面③動作、AI | 挑起始組合 |

### 7.3 新的 22 個

| 指令 | 程度 | 欄位（* 必填） | 誰叫 | 做什麼 |
|---|---|---|---|---|
| `compose` | WRITE | date、text、template、pending | 畫面①動作「交給 AI 整理」、AI、聊天 | 把那一天的原文照規則分成幾塊（第 5.3 節）。`text`＝先接上這段話；`template`＝順便套這個組合；`pending=yes`＝標成等 AI 整理。不叫模型 |
| `answer_set` | WRITE | no*、field*、value*、date、row、mode、author | 畫面②動作（每一題存檔）、AI、聊天 | 改某一塊的某一題（或清單的某一行）。`mode`：`replace`（預設）／`append` 接在後面。`author`：`me`（預設：作者說的字）／`ai`（AI 自己的措辭，會標記）。結語＝`no=closing field=text` |
| `rewrite` | WRITE | no*、answers*、date、source | AI | AI 把一塊整理好：`answers` 是 `{"題目 id": 答案}`。作者原本的答案第一次會留在 `original`，這幾題標「AI 整理」；原文不動 |
| `text_replace` | WRITE | find*、replace*、no、scope、date、dry | 畫面②動作、AI、聊天 | 把字換掉。`scope`：`block`（預設，要給 `no`）／`entry`（整天的每一塊＋結語＋標題）／`source`（原文）。回改之前與改之後；超過 5 處不做。`dry=yes` 只看不改 |
| `undo` | WRITE | — | 畫面②動作、AI、聊天 | 把最近一次對日記的寫入還原（可以連按，最多 20 次） |
| `block_add` | WRITE | block*、date、at、title、text | 畫面②動作、AI、聊天 | 加一塊。`block`＝積木 id，或步驟的名字（用那個步驟預設的那一塊）；`at`＝放在第幾個（預設最後）；`text`＝順便寫進第一題 |
| `block_rm` | DANGER | no*、date | 畫面②動作、AI（確認卡） | 把一塊從那一天拿掉（連它的答案；`undo` 與歷史版本救得回來） |
| `block_move` | WRITE | no*、to*、date | 畫面②動作（拖曳）、AI | 把一塊搬到第 `to` 個 |
| `block_repeat` | WRITE | no*、date、count | 畫面②動作、AI | 在這一塊後面再放一個一樣的空積木（`count` 個，預設 1） |
| `color_set` | WRITE | no*、color*、field、date | 畫面②動作（換色）、AI | 換墨水色：給 `field`＝那一題，不給＝整塊的主色。`color` 是 `#hex` 或墨水色的名字 |
| `emoji_set` | WRITE | no*、emoji*、date | 畫面②動作、AI | 換那一塊的圖示（`-`＝拿掉） |
| `theme_set` | WRITE | theme*、date | 畫面②動作、AI | 換那一天的紙張顏色 |
| `layout_set` | WRITE | layout*、date | 畫面②動作、AI | 換那一天的版型 |
| `show_source` | READ | date、no | 畫面讀（看原文）、AI、聊天 | 那一天的原文，一段一個編號；給 `no`＝那一塊來自哪一段、AI 整理之前作者寫的是什麼 |
| `preview` | READ | date、layout、theme、numbers | 畫面讀（②右邊的預覽） | 排好的一頁：每一塊、每一題、每一行的字與顏色（畫面用它自己畫，不是 HTML）。聊天打它＝回純文字版 |
| `blocks` | READ | block、step、tag、q、own | 畫面讀（③積木庫、②加一塊的選單）、AI | 有哪些積木（可以篩）；給 `block`＝那一塊的每一題 |
| `block_save` | WRITE | json、from、id、title | 畫面③動作、AI | 新增或修改自己的積木（`json`）；或 `from`＝複製一塊（內建的也行）成自己的，`id`、`title` 是新的名字 |
| `block_delete` | DANGER | block*、force | 畫面③動作、AI（確認卡） | 刪掉一塊自己的積木（內建的＝藏起來）。還有日記或組合在用要 `force=yes`；用它的日記內容還在，只是畫成純文字 |
| `block_restore` | WRITE | block* | 畫面③動作、AI | 把一塊內建積木放回來（或還原成內建的版本） |
| `vocab` | READ | kind | 畫面讀、AI | 詞彙表（`kind`：`moods`、`tags`、`steps`、`reflection`、`option_sets`、`pens`、`emoji`、`people`；不給＝全部的摘要） |
| `vocab_add` | WRITE | kind*、value*、alias | 畫面③動作、AI | 加一個詞。`people`：`value`＝對的寫法、`alias`＝聽錯的寫法（逗號分開）；`option_sets`：`value` 是 JSON；`pens`：`value` 是「#hex 名字」 |
| `vocab_rm` | WRITE | kind*、value* | 畫面③動作、AI | 拿掉一個詞（內建的＝藏起來）。還有積木在用的選項組、步驟、層級不能拿 |

**舊的定址怎麼對到新的**（`put`、`put_ai`、`overwrite` 的 `answers` 鍵與 `fields`）：

| 寫法 | 找到哪一題 |
|---|---|
| `"2.what"`、`"②.what"`、`"capsule-thing#2.what"` | 第 6 節的編號（或身分）那一塊的 `what` |
| `"a_what"`（舊的題目 id）＋`template=capsule` | 照 `content/migrate/v1.json`：`capsule` 的第 1 塊（`capsule-thing`）的 `what`。那一天還沒有這一塊＝先照組合補上 |
| `"closing"` | 結語 |

所以 0.1.0 的手冊教 AI 的寫法（`diary__put` 給 `date`、`template`、`{"answers": {"fact": "…"}}`）照樣寫得進去，只是寫進的是那一天唯一的一篇。

### 7.4 每一個指令都有人叫

61 個指令分三群，沒有一個是沒人叫的：

- **畫面的動作 30 個**（第 8.2 節）。
- **畫面的讀背後的唯讀指令 17 個**（第 8.1 節；`meta` 是畫面專用的讀，不是指令）。
- **不在畫面上的 14 個**，由聊天或 AI 叫：`put`、`put_ai`、`overwrite`、`rewrite`（AI 整理與舊寫法）、`export`、`image_prompt`（輸出；`export` 見第 12 節 R3）、
  `tidy`、`purge`、`backup_rm`、`layout_rm`、`layout_restore`（整理與清除），以及只收本人的 `export_all`、`import`、`import_replace`（`pack.json` 的 `callers`，照 0.1.0）。

給 AI 的：除了只收本人的 3 個與 `preview`（畫面專用），其餘都開。`agent.load` 是 `on_trigger`；手冊（第 10 節）把常用的 12 個排在最前面：
`jot`、`compose`、`show`、`show_source`、`rewrite`、`answer_set`、`text_replace`、`undo`、`block_add`、`block_move`、`switch`、`export`。

## 8. 畫面（`web.app`）讀什麼、做什麼

三個分頁：① 隨手寫、② 編輯、③ 積木與設定。畫面的每一顆會改東西的按鈕＝下面的一個動作＝同名的指令。

### 8.1 讀（18 個）

**一個讀＝同名的唯讀指令回的那一包資料**（參數就是那個指令的欄位）；只有 `meta` 是畫面專用的。

| 名字 | 分頁 | 畫面上是什麼 | 參數 |
|---|---|---|---|
| `meta` | 全部 | 寫入序號、今天是哪一天（照換日設定）、那一句「凌晨幾點前算前一天」、今天有沒有等 AI 整理的、有沒有可以 `undo` 的 | — |
| `suggest` | ① | 右邊邊打邊顯示的分段與建議的積木（照規則，不叫 AI） | text、date、limit |
| `show_source` | ①② | 今天已經存的原文；某一塊的原文 | date、no |
| `show` | ② | 編輯器中間：那一天的每一塊與答案 | date、id、no |
| `preview` | ② | 右邊的預覽（每一塊帶編號） | date、layout、theme、numbers |
| `list` | ② | 左邊「最近的日記」 | n |
| `templates` | ②③ | 挑組合；組合庫 | structure、reflection、flow、tag |
| `template` | ②③ | 一個組合用了哪幾塊 | template |
| `categories` | ② | 照分類挑組合 | — |
| `layouts`、`themes` | ②③ | 挑版型、紙張顏色 | — |
| `blocks` | ②③ | 加一塊的選單；積木庫 | block、step、tag、q、own |
| `vocab` | ②③ | 墨水色、圖示（②）；詞彙表（③） | kind |
| `history` | ③ | 某一天的歷史版本 | id |
| `trash` | ③ | 垃圾桶 | — |
| `backups` | ③ | 備份 | — |
| `settings` | ③ | 設定 | key |
| `setup` | ③ | 起始組合、還沒拿出來的內建組合 | — |

### 8.2 動作（30 個；SYNOX 一個畫面最多 40 個）

| 動作 | 程度 | 分頁 | 畫面上是什麼 |
|---|---|---|---|
| `jot` | WRITE | ① | 「存成今天的原文」（超過 2000 字的畫面自己分幾次送，一次一段） |
| `compose` | WRITE | ① | 「交給 AI 整理」（`pending=yes`）；「照規則分一分」（不標 pending） |
| `answer_set` | WRITE | ② | 每一題存檔、清單加一行改一行、結語 |
| `text_replace` | WRITE | ② | 找字換字 |
| `undo` | WRITE | ② | 復原 |
| `block_add` | WRITE | ② | 加一塊 |
| `block_rm` | DANGER | ② | 拿掉一塊（會先問你） |
| `block_move` | WRITE | ② | 拖曳排序 |
| `block_repeat` | WRITE | ② | 再來一塊一樣的 |
| `color_set` | WRITE | ② | 換墨水色 |
| `emoji_set` | WRITE | ② | 換圖示 |
| `theme_set` | WRITE | ② | 換紙張顏色 |
| `layout_set` | WRITE | ② | 換版型 |
| `title` | WRITE | ② | 標題 |
| `switch` | WRITE | ② | 換組合（答案不會不見） |
| `rm` | DANGER | ② | 刪掉那一天（會先問你） |
| `restore` | WRITE | ③ | 放回某個歷史版本 |
| `undelete` | WRITE | ③ | 從垃圾桶救回來 |
| `backup` | WRITE | ③ | 現在備份一份 |
| `backup_restore` | DANGER | ③ | 整本還原（會先問你） |
| `vocab_add`、`vocab_rm` | WRITE | ③ | 詞彙表加一個、拿掉一個 |
| `block_save` | WRITE | ③ | 存積木、複製一塊成自己的 |
| `block_delete` | DANGER | ③ | 刪積木（會先問你） |
| `block_restore` | WRITE | ③ | 放回內建的積木 |
| `tpl_save` | WRITE | ③ | 存組合（把積木拖進去之後按存） |
| `tpl_rm` | DANGER | ③ | 刪組合（會先問你） |
| `tpl_restore` | WRITE | ③ | 放回內建的組合 |
| `settings_set` | WRITE | ③ | 改設定（換日的鐘點、預設組合、要不要顯示編號…） |
| `setup_init` | WRITE | ③ | 挑起始組合 **【這一階段只在聊天】**：指令照常用（`/diary_setup_init`），但還沒掛成畫面動作；③ 設定頁用一句話指路到聊天。 |

- 匯出（`web.app.exports`）：**這一版沒有**。SYNOX 的畫面匯出只收 CSV（第 12 節）；整本匯出是聊天的 `export_all`。
- 「傳到 Telegram」那一顆（②）：對應的是 `export` 指令，但畫面的動作拿不到「送訊息給這個人」的管道【待實測】。
  SYNOX 沒有這個管道之前，這一顆只顯示一句話：「到 SYNOX 的聊天說『把今天做成一頁』」。有了之後才把 `export` 加進動作（那時它要改成 WRITE，升級報告會是紅字）。
- `remote`：先寫 `false`。要不要讓這個畫面從手機入口用，是擁有者的決定（ADR-0010 第 13 節）；窄螢幕的四分頁排版跟這個開關無關，一樣要做。
- **改積木／組合本身（`block_save`、`tpl_save`）不進日記的歷史版本。** 歷史版本（`restore`）與垃圾桶（`undelete`）保的是**日記內容**（一天一天的）；
  積木庫、組合庫的定義是另一套東西，覆蓋掉自己做的積木或組合**沒有逐版還原**。但：內建的積木／組合永遠拿得回來（`block_restore`、`tpl_restore` 放回內建版本），
  而且改積木／組合的定義**不會動到任何已經寫好的日記**（日記存的是當下的實例與答案）。真的要保留自己改之前的版本，先用別的 `id` 複製一份再改。

### 8.3 畫面那一側的規矩

照 [ADR-0003](../../docs/adr/0003-tool-apps-and-money-app.md) 與記帳工具：只經 `SynoxApp.read`／`act`，不自己連線、不輪詢、不用瀏覽器的儲存、字一律 `textContent`、樣式走 class。
畫面不能嵌 `<iframe>`，所以預覽不是把 HTML 放進去，而是用 `preview` 回的資料在畫面上自己畫（把原本編輯器的排版程式搬成 JS）。
回到這個分頁時讀一次 `meta`，寫入序號變了才重畫。畫面上的字照 SYNOX 工具頁的寫法：唯讀／會寫入／危險：會先問你。

**同時改＝後寫的贏（last-writer-wins）。** `web.app` 的每一次寫入都是獨立的一次指令；`write_seq` 只是「要不要重畫」的提示，不是鎖。
聊天跟畫面（或兩個畫面）同時改同一題，兩邊各送一次，後到的那次蓋過前一次——不會壞檔、也不會互相合併。真的蓋錯了，用 `undo`（②的「↶ 還原」）收回來；
每一次寫入前的樣子都留在 `undo`（最近 20 次）與歷史版本裡，救得回來。這一版不做欄位層級的鎖或衝突提示。

### 8.4 這一版畫面的已知限制（誠實記著，不是 bug）

- **單一塊的標題（per-instance title）畫面上還不能改。** 一塊積木的抬頭用 `look.title`（蓋過積木定義的 `title`）；
  聊天改得了，但 ② 編輯這一版沒有就地改「這一塊這一次」標題的欄位。要改先到聊天。
- **「換回原本的組合」把藏起來的題目叫回來——畫面上還沒有一鍵。** `switch` 換組合時，新組合沒有的題目不刪、只藏（第 2.3 節）；
  `show` 會回報「另外還留著 N 題」。要把它們叫回來，得再 `switch` 回原本的組合，這一版畫面沒有專門的「重開組合／看被藏起來的題」入口，先到聊天。
- **就地預覽沒有深色模式、而且自製版型會退回 letter。** 預覽永遠用紙色自己的底色（不跟系統深色）；4 個內建版型以外的自製版型，預覽退回 `letter`
  （排版對齊的是「傳出去那一頁」的 4 個版型）。細節在 `app/js/preview.js` 檔頭。
- **① 隨手寫的「今天這一頁長這樣」是預覽的鏡像。** 跟 ② 編輯右欄用的是同一支 `preview.js`；它是「看看長什麼樣」，實際輸出以傳出去的那一頁為準。

## 9. 值怎麼寫、回什麼、錯誤怎麼說

### 9.1 值（畫面與指令一樣）

- 一律是字串。是／否：`yes`／`no`（也收 `true`／`false`、`1`／`0`、是／否）。清掉：`-`。
- 清單：一行一項；`answer_set` 給 `row`＝只動那一行（`value=-`＝刪那一行）。
- 單選：選項的 id 或字樣（要完全對得上）。複選：逗號或頓號分開。填空：一格一行，或 JSON 陣列。
- 一整塊、整個積木、整個組合：JSON 字串。

### 9.2 回傳

每一個會改日記的指令，回給人的字固定這幾段、照這個順序：

1. 記在哪一天、編號（第 6 節那一句）；
2. 做了什麼，一句話；改字的附**改之前／改之後**；
3. 現在的編號清單：「①感恩事項 ②發生的事 ③代禱」（AI 整理的後面標「AI」）；
4. 提醒（一行一個 `⚠️`）：哪幾題略過、順便加了哪些詞、換了哪些人名。

給畫面的 `data` 是同一件事的 dict：`entry`（`id`、`date`、`day_note`）、`blocks`（每一塊：`no`、`key`、`block`、`title`、`author`、`chars`、`empty`）、
`diff`（`[{no, field, row?, before, after}]`）、`warnings`、`write_seq`、`undo`（還有沒有可以復原的）。

**回覆不整段複述日記。** 勾選題只說「12 選 2」和選了哪兩個，不列沒選的。給 AI 的工具結果預設只留 3000 字：`show` 整天回的是結構與每一塊的前幾十個字，要全文就一塊一塊 `show no=`。

### 9.3 錯誤

- 使用者改得了的事：一句人話（指令回「❌ …」，畫面跳同一句）。句子裡要有**下一步**：找不到編號＝附現在的編號清單；
  超過 5 處＝說改用哪個指令；積木還有人用＝說有幾篇、加 `force=yes`。
- 不准回「我沒有權限，請到電腦上改」這種話：這個工具裡的每一樣東西，聊天都改得了。
- 別的例外不接，交給 SYNOX（訊息不外流）。錯誤訊息裡不放日記內容、不放路徑。

### 9.4 隔離與存檔（照 0.1.0，不放寬）

個人資料只經 `pack.store.of(user)`、檔案只經 `pack.path_of(user, …)`；不用 `chat_id` 分人；`engine/`、`bridge/` 沒有模組層級會變的狀態；
畫面與指令的參數裡沒有「使用者」「路徑」這種欄位；每個人一把寫入鎖；輸出的檔傳完就刪。日記照舊加密存在保管箱。

## 10. 給 AI 的手冊：分哪幾章

`SKILL.md` 是總表（一頁）：這個工具一句話、常用的 12 個工具各一行、遇到什麼情況讀哪一章、三條一定要守的（下表粗體）。
細節在 `skills/*.md`，每一章對一種情境；`pack.json` 的 `agent.skill.topics` 宣告這 9 章。

| 主題 | 檔 | 情境 | 內容大綱 |
|---|---|---|---|
| `write` | `skills/write.md` | 「記一下：…」「幫我整理今天的日記」、今天標了等 AI 整理 | 只留一句話＝`jot`，不問格式、不潤飾。整理：`show` 看到每一塊與原文 → 一塊一塊 `rewrite`；**挑哪幾塊是 `compose` 照規則做的，不要自己先叫一輪模型挑組合**。`＋ ＞ ＃` 是什麼。做完回哪一天、哪幾塊 |
| `edit` | `skills/edit.md` | 「②的第二行改成…」「把阿折改成阿哲」「剛剛那個不要」、回覆某一則訊息說要改 | 編號怎麼讀、只動點名的那一塊；`answer_set`、`text_replace`、`undo`；改完一定附改之前改之後；`author` 什麼時候填 `ai`。**一定幫他改，不叫他去電腦上改；真的做不到就說下一步** |
| `danger` | `skills/danger.md` | 要刪一塊、整塊重寫、一次改很多處 | 哪些直接做、哪些會送確認卡（第 7.1 節那張表）；超過 5 處被拒之後怎麼辦；不替使用者按確認 |
| `blocks` | `skills/blocks.md` | 「加一塊感恩」「把代禱搬到最前面」「再來一件事」「換成三段式」「幫我做一個積木」 | `block_add`／`block_move`／`block_repeat`／`block_rm`；`switch` 不會丟答案；`blocks`、`block_save`、`tpl_save` 的 JSON 怎麼寫；分類怎麼來 |
| `fill` | `skills/fill.md` | 要往題目裡填東西的時候 | 七種題型各給什麼；`ai_hint` 怎麼用；**用作者的話、沒提到就留空、不替作者下結論、不替作者認罪、經文只照抄作者寫過的**；勾選題回覆說「12 選 2」 |
| `source` | `skills/source.md` | 「我原本寫的是什麼」、整理過的想看原樣 | 原文永遠留著；`show_source`；AI 整理的一律走 `rewrite`／`put_ai`（會標記），不用 `answer_set` 假裝是作者寫的；一天只有一份內容 |
| `output` | `skills/output.md` | 「做成一頁」「做成圖」「換稿紙那個版型」 | `export`、`theme_set`、`layout_set`、編號開關；先給 HTML 與一句摘要，圖做不出來照實說、不擋；回覆不貼全文 |
| `dates` | `skills/dates.md` | 半夜寫、補昨天的、「我某天寫了什麼」 | `day_start_hour`；回覆一定說記在哪一天；`show`、`list`；只看使用者問的那一天 |
| `legacy` | `skills/legacy.md` | 用舊的說法（題組、`put`、`template=`）；升級後第一次用 | 題組＝組合；舊指令照樣能用、怎麼對到新的（第 7.3 節）；同一天的幾篇併成一篇了；信仰類的組合只在他提到或自己選的時候用 |

隱私那一段（工具的輸出不複述、不記到別的地方、只用作者給的那一天）放在 `SKILL.md` 本身，每一輪都看得到。

`pack.json` 的 `agent` 區塊：

```json
"agent": {
  "index": "記一句話、把今天的話整理成日記、改某一塊、做成一頁",
  "triggers": ["日記", "記一下", "幫我記", "靈修", "感恩", "代禱", "整理今天", "改成", "原文", "做成圖"],
  "load": "on_trigger",
  "skill": { "file": "SKILL.md",
             "topics": { "write": "skills/write.md", "edit": "skills/edit.md", "danger": "skills/danger.md",
                         "blocks": "skills/blocks.md", "fill": "skills/fill.md", "source": "skills/source.md",
                         "output": "skills/output.md", "dates": "skills/dates.md", "legacy": "skills/legacy.md" } },
  "provides": ["diary.jot", "diary.compose", "diary.edit", "diary.export"]
}
```

## 11. 測試與閘門

| 閘門 | 檢查什麼 |
|---|---|
| 契約 | 這份的名字清單（第 7、8 節）跟 `pack.json` 一樣；每個名字都掛了函式；每個動作都有同名、同危險程度的指令；39 個舊指令的名字與原本的欄位都還在 |
| 內建內容 | 41 個組合、127 個積木、詞彙表都過檢查；`content/migrate/v1.json` 涵蓋 41 個題組的 135 個段落、379 題，一題都不漏、不重複 |
| 輸出一個位元組都不變 | 每個內建題組：同一份答案，0.1.0 的畫法與「轉成實例之後」的畫法，4 個版型 × 5 種紙色的 HTML 與卡片 SVG 逐位元組相同；現有 `tests/test_diary_parity.py`（95 頁、60 張卡片、挑題組、23 次寫入）不改期望值就過 |
| 選單不變 | `templates`（每一種篩選）、`categories`、`suggest` 對同樣的輸入回同樣的組合與分數 |
| 轉換 | 第 4 節每一條各有案例：一天一篇、一天三篇（結語、標題、編號別名）、自己改過的內建題組、題組已刪、形狀不對的答案、舊歷史版本只換自己那幾塊、垃圾桶、舊備份、舊匯出檔；轉換中途出錯＝主檔沒變；轉換前後每一題的答案都找得到（一個字都不少） |
| 切段 | 第 5 節：全形半形、`\` 跳脫、標籤、引文；分三則打與一次打完結果一樣；同樣的字切兩次結果一樣 |
| 危險程度 | 超過 5 處 `text_replace` 不寫入；`rewrite` 之後 `original` 還在；`undo` 連按；`block_rm` 之後救得回來 |
| 隔離 | 兩個人交錯跑每個讀、動作、指令，互相看不到、改不到；落地是密文（照 0.1.0 的 `tests/test_diary.py`） |
| 畫面 | `tests/test_apps_common.py` 那一套（不自己連線、不輪詢、入口頁第一個 script 是共用元件…） |
| 公開檢查 | `scripts/public_check.py` 乾淨；範例與測試資料全部是假的 |

## 12. SYNOX 的限制，與要請 SYNOX 加的東西

查過 SYNOX 文件與程式的（不是猜的）：

| 限制 | 這裡怎麼辦 |
|---|---|
| 畫面的動作只回 JSON；匯出只收 `text/csv` | 畫面不給下載；輸出走聊天的 `export` |
| 畫面不能嵌 `<iframe>`、不能內嵌程式、連不到自己以外的地方 | 預覽用 `preview` 的資料在畫面上自己畫；翻開封面的那段小程式在畫面裡不跑 |
| 畫面沒有叫 AI 的路 | 「交給 AI 整理」＝`compose` 標 `pending`，使用者到聊天說一句 |
| 指令的危險程度是固定的 | 第 7.1 節：安全的那個拒絕、指到危險的那個 |
| 每欄 2000 字、一次 20 欄；給 AI 的工具結果預設留 3000 字 | 一塊一次；回覆只給結構與摘要 |
| 一個畫面最多 40 個讀、40 個動作 | 現在 18 個讀、30 個動作 |
| 工具只能是 python、不能裝套件、不能動態執行 | 版型用的小引擎照舊；不加任何第三方套件 |

要請 SYNOX 做的（寫進 PR 說明，不在這個 repo 改 SYNOX）：

| # | 需求 | 沒有之前 |
|---|---|---|
| R1 | 語音、圖片由 SYNOX 先轉成文字再交給工具 | 日記只收文字；自己不連網、不辨識 |
| R2 | 畫面可以請 AI 做一件事 | `pending`＋到聊天說一句 |
| R3 | 畫面的動作可以把檔案送到這個人的聊天【待實測：現在的 `app_action` 只拿到使用者與欄位】 | 「傳到 Telegram」那一顆只顯示怎麼做 |
| R4 | 畫面匯出開放 `text/html`、`image/svg+xml` | 畫面不給下載 |
| R5 | 網頁聊天也收得到檔案 | 網頁上說「到 Telegram 拿」 |
| R6 | 日記的那幾輪，log 只記結構（哪個指令、第幾塊、幾個字），不記內容；但還是查得出發生了什麼 | 照 SYNOX 現在的 log |

還沒驗過、先這樣寫的【待實測】：畫面上把預覽畫成圖片（PNG）——受 CSP 與單檔 512 KB 的限制，做不出來就只給 HTML；手機入口打開這個畫面的樣子；
要不要宣告 SYNOX 的 `data_schema`（第 4.1 節第 8 點）。
