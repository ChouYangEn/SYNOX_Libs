# 日記畫面：原本的樣式 → SYNOX 共用元件

- 日期：2026-11-23　狀態：**討論稿**
- 用途：原本編輯器的 `styles.css`（顏色、字、間距、每個 class）搬到 SYNOX 的畫面時，哪些換成共用元件（`/_synox/kit.css`）的名字、
  哪些留成日記自己的。寫 `packs/diary/app/style.css` 的人照這份做；線框圖 [wireframe.html](wireframe.html) 已經照這份上色。

原則：**看起來還是原本那本日記**（暖色的紙、襯線標題、赭紅的強調色），**骨架用共用元件**（卡片、按鈕、欄位、標籤、分頁、提示、確認框）。
做法跟記帳本一樣：入口頁先載入 `/_synox/kit.css`，再載入日記自己的 `style.css`，在 `:root` 把共用元件的顏色名字換成日記的值。
SYNOX 自己的頁首列用的是它自己的 `--synox-*` 顏色，不會被這裡改到。

## 1. 顏色

| 原本的名字 | 淺色 | 深色 | 換成 | 說明 |
|---|---|---|---|---|
| `--bg` | `#f2efe9` | `#15171b` | kit 的 `--bg` | 只換值 |
| `--panel` | `#fbf9f5` | `#1c1f24` | kit 的 `--surface` | 卡片的底 |
| `--panel-2` | `#ffffff` | `#22262c` | 日記自己的 `--surface-2` | 卡片裡再墊一層（清單的列、輸入框）。kit 沒有對應的名字 |
| `--ink` | `#26282c` | `#e8e5df` | kit 的 `--text` | |
| `--muted` | `#6b675e` | `#aab0b9` | kit 的 `--muted` | 題目的標籤、說明都用它，所以對比維持在 5:1 左右 |
| `--line` | `#ddd7ca` | `#3a4049` | kit 的 `--line` | |
| `--accent` | `#a8542f` | `#d98757` | kit 的 `--accent` | |
| （寫死的 `#fff`） | `#ffffff` | **`#1c1206`** | kit 的 `--accent-ink` | 強調色按鈕上的字。**跟原本不一樣**：深色模式的強調色比較亮，白字只有約 2.8:1，改成深色字約 6.5:1 |
| `--accent-soft` | `#f0e0d7` | `#3a2a22` | kit 的 `--accent-soft` | 選中的那一列 |
| `--ok` | `#1a6b43` | `#4fb383` | kit 的 `--ok` | 「已儲存」 |
| `--danger` | `#a03028` | `#e0685e` | kit 的 `--bad` | |
| — | `#9a6400` | `#e9b44f` | kit 的 `--warn` | 原本沒有；「AI 整理」的標籤用。用 kit 的預設值 |
| — | | | kit 的 `--ok-soft`、`--warn-soft`、`--bad-soft` | 標籤的底。淺色配合暖色的紙稍微調過（見線框圖的 `:root`），深色用 kit 的預設 |
| `--paper` | `#fffefb` | 不變 | 日記自己的 `--paper` | **寫字的那一面，深淺模式都是淺色**：墨水色是照淺色紙挑的，深色底會讓墨黑的字看不見 |
| `--paper-ink` | `#26282c` | 不變 | 日記自己的 `--paper-ink` | |
| `--paper-muted` | `#847f72` | 不變 | 日記自己的 `--paper-muted` | 空格子裡的提示字 |
| `--paper-line` | `#e4dfd4` | 不變 | 日記自己的 `--paper-line` | |
| `--sec`（每一段的顏色） | 每個積木不同 | 同左 | 日記自己的 `--sec` | 由程式設在每個積木的那一塊上（見第 5 節） |
| 輸出區三個圖示的底色 `#2456b8`、`#1f7a4d`、`#8a5fbf` | | | 不搬 | 卡片與畫圖那兩塊這一版不放 |

深色模式跟 kit 一樣，寫在 `@media (prefers-color-scheme: dark)` 的 `:root` 裡；`--paper*` 四個**不要**放進去。

預覽那一頁的顏色（紙、紙邊、字、強調色）不是上面這一組：它照「紙張顏色」來，值從 `diary__themes` 讀，設成預覽那一塊上的 `--pv-*`。

## 2. 字

| 原本 | 值 | 換成 | 說明 |
|---|---|---|---|
| `--sans` | `"Noto Sans TC","PingFang TC","Microsoft JhengHei",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif` | 日記自己的 `--sans`，設在 `body` | kit 的 `body` 是系統字；日記蓋過去。只是字型的名字，**不載入任何字型檔**（畫面不能連外） |
| `--serif` | `"Noto Serif TC","Songti TC","PingFang TC",Georgia,serif` | 日記自己的 `--serif` | 積木的標題、編號、預覽那一頁 |
| 內文 15px、行高 1.7 | | 15px（跟 kit 一樣）；行高：介面 1.5（kit）、寫字的格子 1.9、說明 1.6 | 原本整頁 1.7；現在只有寫字的地方鬆 |
| `h2`：`.78rem`、字距 `.18em`、大寫、次要色 | 約 11.7px | `.cap`：12px、字距 `.18em`、次要色、粗體 | 每張卡的小標。中文沒有大寫，拿掉 `text-transform` |
| `h3`：襯線、`1rem` | 15px | 襯線、16px | 積木的標題 |
| `.muted`：`.83rem` | 約 12.5px | `.note`：13px | 卡片裡的說明 |
| `.hint`：`.76rem` | 約 11.4px | `.hint`：12.5px | **比原本大**：手機上不放小於 12px 的字 |
| 清單裡的小字 `.68`–`.76rem` | 10–11.4px | 12px | 同上 |
| 手機上的輸入框 | 16px | 16px | 小於 16px，iPhone 一點就會放大整頁 |

## 3. 間距、圓角、尺寸

原本用 `rem`（1rem＝15px）；共用元件用 px。對照：

| 原本 | 約 | 換成 | 用在 |
|---|---|---|---|
| `.15`–`.25rem` | 2–4px | 4px | 色點之間、小字之間 |
| `.35`–`.45rem` | 5–7px | 6px | 清單的列與列、選項之間 |
| `.5`–`.6rem` | 8–9px | 8px（kit 的 `.row` 也是 8px） | 按鈕之間、列內 |
| `.7`–`.9rem` | 10–13px | 12px | 卡片內的小段落 |
| `1rem` | 15px | 14–16px（kit 的 `.card` 內距 14×16） | 卡片內距、欄與欄 |
| `1.4`–`1.8rem` | 21–27px | 22px | 積木與積木之間 |
| 版面兩側 `clamp(.8rem,2vw,1.4rem)` | 12–21px | `clamp(16px,2vw,22px)` | 手機最少 16px |
| `--radius: 12px` | | 12px（kit 的 `.card` 也是 12px） | 卡片、對話框 |
| 按鈕、輸入框圓角 8px | | 8px（kit 一樣） | |
| 清單的列圓角 10px | | 10px | 組合、版型、積木的列 |
| 膠囊 999px | | 999px（kit 的 `.badge` 一樣） | 選項、紙張顏色、標籤 |
| 三欄 `250px / 1fr / 300px` | | `250px / 1fr / 360px` | 右欄從「輸出」變成「即時預覽」，加寬 |
| 中斷點 1180px、820px | | 一樣 | 見 [mobile.md](mobile.md) |
| 色點 22px（手機 32px） | | 一樣 | |
| 手機的按鈕 | 至少 44px 高 | 一樣 | 手機分頁列每格至少 52px 高 |

## 4. 元件：原本的 class → 現在用什麼

| 原本 | 現在 | 說明 |
|---|---|---|
| `.panel` | kit 的 `.card` | kit 的 `.card` 自帶 `margin: 12px`；在格線裡要歸零（由格線的 `gap` 管間距） |
| `button.primary` | kit 的 `.btn.primary` | |
| `button.ghost` | kit 的 `.btn.ghost` | |
| `button.danger`（紅框紅字） | kit 的 `.btn.danger`（紅底白字） | **跟原本不一樣**：照 kit 的樣子，全 SYNOX 的危險按鈕長得一樣 |
| `button.small`、`button.tiny` | 日記自己的 `.btn.sm` | 兩種小按鈕併成一種 |
| `button.wide` | 日記自己的 `.btn.wide` | |
| `.field-row`、`.dlg-label` | kit 的 `.field`（`<label class="field"><span>…</span><input></label>`） | |
| `.tpl .badges em` | kit 的 `.badge`（`.read`、`.write`、`.danger`；日記加一個 `.ok`） | 步驟、「我寫的」、「AI 整理」、「內建」、「我的」 |
| 頁首的品牌標誌與名字 | 不搬 | SYNOX 的頁首列已經有工具的名字 |
| `.topbar` | 日記自己的 `.apptop`，裡面是 kit 的 `.tabs` | 三個大分頁＋存檔狀態＋復原＋新的一天 |
| `.toast` | `SynoxApp.toast()` | 不自己畫。手機上要讓開分頁列（[mobile.md](mobile.md)） |
| `confirm()` | 危險的動作：`SynoxApp.act()` 自己會問；其他：`SynoxApp.confirmBox()` | 不用瀏覽器的 `confirm()` |
| `<dialog class="dialog">` | kit 的 `.modal` 裡放 `.card`；手機上從下面升起 | 歷史、挑積木、看原文 |
| `.tabbar`、`.tab` | 日記自己的，原樣搬 | 手機四分頁 |
| `.layout`、`.rail`、`.editor` | 日記自己的，原樣搬 | `.editor` 同時是 `.card` |
| `.template-list`、`.tpl`、`.tpl-row`、`.tpl-edit`、`.tpl-group` | 日記自己的，原樣搬（`.template-list`→`.pick-list`、`.tpl-group`→`.grp`） | 組合、版型的清單 |
| `.theme-list`、`.thm` | 日記自己的，原樣搬 | 紙張顏色 |
| `.entry-list`、`.ent`、`.ent-row`、`.ent-del` | 日記自己的，原樣搬（`.ent-del`→`.icon-btn.del`） | 最近的日記 |
| `.palette-bar`、`.swatches`、`.sw`、`.pal-sep` | 日記自己的，原樣搬 | 筆 |
| `.sec`、`.sec-head`、`.sec-body` | 日記自己的 `.blk`、`.blk-head`、`.blk-body` | 一個積木；標題列多了把手、編號、標籤、↑ ↓ ⧉ ✕ |
| `.fld`、`.rich`、`.list-row`、`.opts`、`.opt-pill`、`.fill-line`、`.blank` | 日記自己的，原樣搬 | 每一種格子 |
| `.closing-block` | 日記自己的 `.closing` | 結尾那一欄 |
| `.history-list`、`.hist-row`、`.hist-text`、`.hist-actions` | 日記自己的 `.hist-row`（裡面 `.acts`） | 歷史、備份、垃圾桶 |
| `.orphan-note` | 不搬 | 換組合不再把內容藏起來（[commands.md](commands.md) 第 7 節第 8 題）。同一個樣子改用在 ① 的「等 AI 整理」卡（`.pending`） |
| `.out-card`、`.out-head`、`.out-icon`、`.card-preview`、`.prompt-out` | 不搬 | 卡片與畫圖那兩塊這一版不放 |
| `.html-preview iframe` | 日記自己的 `.preview`、`.page`、`.pv-blk` | 畫面不能用 `<iframe>`；預覽改成直接畫（[components.md](components.md) 的 C30） |
| `.palette-editor`、`.pal-row`、`.pal-chip`、`.pal-add` | 日記自己的 `.vchips`、`.vchip`、`.addline` | 管理顏色搬到 ③ 詞彙的「筆」，跟其他詞彙同一個樣子 |
| `.tpl-meta`、`.tpl-sections`、`.tpl-section`、`.tpl-field`、`.tpl-opts`、`.tpl-opt` | 日記自己的 `.two`／`.three`、`.slot`、`.fdef` | 原本的題組編輯對話框拆成 ③ 的積木庫（`.fdef`：一格的定義）與組合庫（`.slot`：一個積木的位置） |
| `.save-hint`（`.ok`、`.err`、`.dirty`） | 日記自己的，原樣搬 | |

新的（原本沒有）：`.symbar`、`.sym`、`.chip`、`.jotbox`、`.seg`、`.tag`、`.legend`（① 隨手寫）；`.grip`、`.blk-no`、`.blk-tools`、`.add-blk`、`.ai-note`（積木列）；
`.pv-no`、`.pv-chip`、`.pv-ai`（預覽）；`.subnav`、`.lib-item`、`.dropzone`、`.derived`（③）。

## 5. 一定要注意的三件事

1. **不能寫 `style="…"`**。畫面的安全規則不收寫在標籤上的樣式。每個積木的顏色、色點的底色、預覽的紙張顏色，都要由程式設：
   `el.style.setProperty("--sec", 顏色)`、`el.style.background = 顏色`（記帳本的 `app/js/dom.js` 就是這樣）。線框圖為了是單一檔才用了 `style="…"`。
2. **顏色的值都是資料**（使用者的筆、積木的顏色、紙張顏色）：先檢查是 `#` 開頭的 3 或 6 位十六進位再設上去，不是就用預設色。
3. **類別名字不要跟共用元件撞**。kit 已經有 `.card .btn .primary .danger .ghost .field .badge .table .tablewrap .tabs .meter .toast .modal .mask .row .bar .muted .bad`
   與所有 `synox-` 開頭的。日記自己的不要再定義這些名字（原本的 `.toast` 就是因此拿掉）。
