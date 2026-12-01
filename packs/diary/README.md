# 📔 日記（diary）0.2.0-alpha.2

> **alpha（尚未實機驗證）**：只在自動測試（假資料）裡跑過，還沒在真的 SYNOX／Telegram 上試過。
> 實機試過、沒問題之後才會發 0.2.0（沒有 `-alpha` 的版本）。

一個寫日記的工具：**一天一篇**，隨手打幾句，或挑一個組合、用一塊一塊的積木把今天組起來，多半用勾的就寫完；
寫完可以做成一頁 HTML，或一張像日記本內頁的卡片。聊天打指令、請 SYNOX 的 AI 幫你、三個分頁的日記畫面，寫進的都是同一篇。
不需要 API key、不連網；日記加密存在 SYNOX 的保管箱，伺服器版每個人一份、互相看不到。

0.1.0 是把維護者自己的「每日日記」程式搬進 SYNOX；0.2.0 照 [ADR-0010](../../docs/adr/0010-diary-blocks.md) 整個重做成積木：
資料、指令、畫面的正本是 [CONTRACT.md](CONTRACT.md)。同一份答案畫出來的頁面與卡片跟 0.1.0 逐位元組一樣（`tests/test_diary_parity.py`）。

一開始是為了寫靈修日記做的，所以靈修那一套是完整的：讀經、省察、感恩、代禱、講道與小組筆記，還有難到說不出話的日子怎麼向神哀哭。
也有不談信仰的：面對情緒、面對痛苦、工作與創業、想成為什麼樣的人。

## 幾個名詞

| 名詞 | 意思 |
|---|---|
| 積木（block） | 一段：一個標題、幾題。可以放進任何組合，也可以複製一塊改成自己的 |
| 組合（template） | 「今天用哪幾塊、照什麼順序」的清單，加上整篇的設定。就是 0.1.0 的「題組」，選單上還是那 41 個名字 |
| 日記（entry） | 某一天。**一天只有一篇**：日期＋排好順序的幾塊積木（各帶自己的答案）＋當天的原文 |
| 原文（source） | 你當天打的字，原樣留著；整理、改寫都不會動它 |
| 詞彙表（vocab） | 共用的字：心情、標籤、步驟、反思層級、選項組、墨水色、圖示、人名 |

同一天分幾次寫、用不同的組合寫，都組進那一天唯一的一篇；換組合不會多出第二篇，也不會刪答案。

## 打字的格式（`＋ ＞ ＃`）

純文字就好，符號都可以不打。行首（前面的空白不算）這三個符號，全形半形都收：

| 符號 | 意思 | 例 |
|---|---|---|
| `＋` 或 `+` | 從這一行開始是新的一塊；後面接步驟的名字＝指定放哪一種 | `＋感恩 同事借我傘`、`＋代禱：考試順利` |
| `＞` 或 `>` | 這一行是引用的經文或別人的話 | `＞凡事謝恩` |
| `＃` 或 `#` | 標籤，一行可以好幾個 | `＃雨天 ＃加班` |

沒打符號時，只照「每一次存的一段、空行、`＋` 開頭的行」切段；關鍵字只決定**建議**放哪一塊。不叫模型，同樣的字一定切出同樣的結果。
真的要用這三個字當一行的開頭：前面加一個 `\`。

## 編號

每一塊有編號：①②③…⑳，第 21 塊起寫 `(21)`。編號＝這一塊在那一天的位置，搬動、新增、刪除之後會變，
所以每一個會改東西的回覆都重列一次；`/diary_preview` 與畫面的預覽也帶編號（`/diary_show` 的純文字不帶）。指令的 `no` 收 `2`、`②`、`(21)`，或不會變的身分 `thanks-list#1`（積木 id＋第幾個），或 `closing`（結語）。
某一題再加 `field`（題目 id，或 `1`、`2`…＝第幾題），清單的某一行再加 `row`：「②的第二行」＝`no=2 field=1 row=2`。傳出去的那一頁不印編號。

## 指令（61 個；0.1.0 的 39 個一個都沒拿掉）

| 打 | 做什麼 |
|---|---|
| `/diary 今天很好` | 記進今天那一篇的「隨手記」那一塊，多一行（接在後面，不蓋掉） |
| `/diary_compose text=…`、`/diary_compose pending=yes` | 把那一天的原文照規則分成幾塊、放進這一篇（`text`＝先接上這段話；`pending=yes`＝標成等 AI 整理）；不叫模型 |
| `/diary_show`、`/diary_show 2026-11-02`、`/diary_show 12` | 今天、某一天、第 12 篇寫了什麼（純文字） |
| `/diary_show_source`、`/diary_show_source no=②` | 那一天的原文（一段一個編號）；某一塊來自哪一段、AI 整理之前你寫的是什麼 |
| `/diary_list` | 最近寫過的（日期、組合、字數、編號） |
| `/diary_answer_set ② 1 早上下大雨 row=2` | 改某一塊的某一題（或清單的某一行）；`mode=append` 接在後面；結語＝`no=closing field=text` |
| `/diary_text_replace 阿折 阿哲 scope=entry` | 換字：`scope` 是 `block`（要給 `no`）／`entry`（整天）／`source`（原文）；超過 5 處不做；`dry=yes` 只看不改 |
| `/diary_undo` | 把最近一次對日記的寫入還原（可以連按，最多 20 次） |
| `/diary_block_add 感恩`、`/diary_block_move ③ 1`、`/diary_block_repeat ②` | 加一塊（積木 id 或步驟名字；`at=` 放第幾個）、搬到第幾個、在後面再放一塊一樣的空積木 |
| `/diary_block_rm ②` | 把一塊從那一天拿掉（`undo` 與歷史版本救得回來） |
| `/diary_color_set ② 硃紅`、`/diary_emoji_set ② 🌧`、`/diary_theme_set linen`、`/diary_layout_set postcard` | 換墨水色（給 `field`＝只換那一題）、圖示、那一天的紙張顏色、版型 |
| `/diary_put yesterday jot 昨天忘了記的事` | 0.1.0 的寫法照樣能用：寫進某一天，第二格是組合 id（只填空著的題目） |
| `/diary_put 2026-11-02 three-lines {"answers": {"fact": "下雨"}}` | 一次填好幾題（JSON；鍵是那個組合的題目 id，跟 0.1.0 一樣） |
| `/diary_overwrite today capsule a_verse user {"answers": {"a_verse": "…"}}` | 換掉已經寫過的一兩題（只動點名的，不留原本的） |
| `/diary_templates`、`/diary_template three-lines`、`/diary_categories` | 有哪些組合、一個組合用了哪幾塊、照分類看 |
| `/diary_suggest 今天很累但很感謝` | 替一段話切段、每段建議放哪一塊、整體最像哪幾個組合，附理由（照規則，不叫模型） |
| `/diary_export today` | 做成一頁 HTML ＋ 一張卡片 SVG，直接傳給你 |
| `/diary_export id=12 layout=ledger theme=midnight gift=yes gift_message=送你` | 換版型、紙張顏色、加一張要點開的封面（只這一次） |
| `/diary_image_prompt today style=ink` | 畫圖用的 prompt（中英各一段，照你寫的） |
| `/diary_title 12 雨天`、`/diary_switch 12 gratitude` | 取標題、換組合（照新組合排；新組合沒有的先藏起來，一個字都不刪，換回去就出現） |
| `/diary_rm 12`、`/diary_trash`、`/diary_undelete 12`、`/diary_purge 12` | 刪掉那一天（進垃圾桶）、看垃圾桶、救回來、永久刪除 |
| `/diary_history 12`、`/diary_restore 5` | 那一天的歷史版本、放回某個版本 |
| `/diary_tidy` | 清掉完全空白的日記（進垃圾桶） |
| `/diary_backups`、`/diary_backup`、`/diary_backup_restore <名稱>`、`/diary_backup_rm <名稱>` | 整本的備份 |
| `/diary_export_all`、`/diary_import`、`/diary_import_replace` | 整本匯出成 JSON（傳給你）、匯入（合併／取代）；只有你本人能用 |
| `/diary_blocks`、`/diary_blocks block=thanks-list` | 有哪些積木（`step`、`tag`、`q`、`own=yes` 篩）；給 `block`＝那一塊的每一題 |
| `/diary_block_save from=thanks-list id=my-thanks`、`/diary_block_save json={…}` | 複製一塊（內建的也行）成自己的、存自己的積木 |
| `/diary_block_delete my-thanks`、`/diary_block_restore thanks-list` | 刪自己的積木（內建的＝藏起來；還有人用要 `force=yes`）、把內建的放回來 |
| `/diary_tpl_save {…}`、`/diary_tpl_rm <id>`、`/diary_tpl_restore <id>` | 新增或改組合、刪組合（日記不會不見）、把內建的拿回來 |
| `/diary_vocab people`、`/diary_vocab_add people 阿哲 alias=阿折`、`/diary_vocab_rm people 阿哲` | 詞彙表：看、加、拿掉（內建的＝藏起來）；人名記了聽錯的寫法，之後分塊時自動更正（原文不換） |
| `/diary_layouts`、`/diary_themes`、`/diary_layout_rm <id>`、`/diary_layout_restore <id>` | 版型、紙張顏色 |
| `/diary_settings`、`/diary_settings_set day_start_hour 4` | 看、改設定 |
| `/diary_setup`、`/diary_setup_init generic` | 狀態與還沒拿出來的組合、挑起始組合 |
| `/diary_preview` | 排好的一頁的純文字版，每一塊帶編號（畫面的讀也用它；不開給 AI） |

照位置填：前面幾格是必填欄位，**最後一格吃掉剩下的字**；也可以寫 `key=value`。
限制（SYNOX 的規矩）：內容不能以 `-` 開頭；照位置填時換行會變成空格（多行要給 AI、用畫面，或寫 JSON）；一個欄位最多 2000 字、一次最多 20 個欄位
（很長的一天分幾次寫，一塊一次）。

`date` 收 `YYYY-MM-DD`、`today`、`yesterday`；沒給＝今天，可以補寫昨天。半夜寫的人可以設 `day_start_hour`（例如 4＝四點以前「今天」還算昨天），
回覆會寫清楚記在哪一天。

**改東西的分寸**（危險程度寫死在指令上，SYNOX 照它送確認卡）：改一題、改一行、接一句（`answer_set`）、換幾個字（`text_replace`，最多 5 處）直接做，回覆附改之前／改之後；
AI 整理一塊（`rewrite`）直接做但救得回來；整塊換掉、拿掉一塊、刪一天、永久刪除、刪積木或組合、刪或還原備份、匯入並取代是 DANGER，AI 要做會先問你。

## 跟 AI 說

直接說就好，例如「記一下：今天下午雨停了」「幫我把今天整理成日記」「②的第二行改成…」「把阿折改成阿哲」「剛剛那個不要」「把代禱搬到最前面」「做成一頁」。
AI 照 [SKILL.md](SKILL.md) 與 `skills/` 九章做：

- 只想留一句話就原話記下，不潤飾、不問格式。
- 整理：分哪幾塊由 `compose` 照規則做（不叫模型挑格式），模型只一塊一塊「填好、順過」（`rewrite`）。整理過的標「AI 整理」，你原本的答案另存一份，原文一直留著。
- 用你自己的話，沒提到的留空；不加你沒寫的情節與結論。

## 日記畫面（三個分頁）

SYNOX 的工具畫面（`web.app`，入口 `app/index.html`）。畫面上每一顆會改東西的按鈕＝一個同名、同危險程度的指令；
聊天裡改的，回到畫面就會更新。同時改同一題＝後寫的贏，蓋錯了用「↶ 還原」收回來。

| 分頁 | 做什麼 |
|---|---|
| ① 隨手寫 | 一大格輸入框，`＋ ＞ ＃` 一鍵插入；右邊打字就更新分段與建議（畫面自己照規則算，不叫 AI）。「存成今天的原文」接在今天原文後面；「交給 AI 整理」只是做記號，到聊天說「整理今天的日記」才整理。也看得到今天這一頁排出來的樣子與已存的原文 |
| ② 編輯 | 左：挑組合（換了答案不會不見）、版型、紙色、最近的日記（可以刪掉一天）。中：一塊一塊填，換墨水色、清單加減一行、積木加／拿掉／搬／再來一塊，每一格改完就存。右：就地預覽，每一塊帶編號，勾選題只畫選到的。頁首「↶ 還原」與「換字」。820px 以下改成四個分頁 |
| ③ 積木與設定 | 詞彙表、積木庫（內建＋自己的；複製、改標題、刪、放回內建）、組合庫（把積木排成組合存起來）、設定（幾點換日、預設組合與版型）與備份、「救回」（垃圾桶、每一天的歷史版本） |

畫面上還沒有、要到聊天做的：做成一頁傳給你（畫面的動作沒有送檔的路）、挑起始組合（`/diary_setup_init`）、改某一塊這一次的標題、
改積木裡的題目與其他欄位（`/diary_block_save`）、把換組合時藏起來的題目叫回來（再 `switch` 回原本的組合）。
其他限制：預覽沒有深色模式，自己做的版型在預覽裡先用信箋畫，實際以傳出去的那一頁為準；畫面先不開放從手機遠端入口打開（`remote: false`）。
畫面怎麼打開、手機上的排版都還沒在真的 SYNOX 上試過。

## 輸出：同一篇日記，兩種形狀

|  | 頁面 · HTML | 卡片 · SVG |
|---|---|---|
| 形狀 | 由**版型**決定，共 4 種 | 單欄，寬度 480～2400（預設 1080） |
| 怎麼看 | 瀏覽器打開、可捲動、可列印成 PDF | 直接看圖；要 PNG 就在瀏覽器打開後截圖 |

- 版型：**信箋 letter**（單欄、最耐看）、**對帳 ledger**（左欄整理勾選答案，右欄放文字）、**稿紙 manuscript**（整頁方格）、
  **明信片 postcard**（郵戳日期＋雙欄密排）。紙張顏色五種：letterpress、notebook、linen、dawn、midnight。每一天可以記住自己的版型與紙色（`layout_set`、`theme_set`）。
- 卡片的紙：橫線 ruled、方格 grid、空白 plain、點陣 dotted；文字真的坐在橫線上。
- `gift=yes` 加一張要點一下才翻開的封面——把日記送給別人的那個想法。
- 檔案寫在你自己的資料夾、傳給你之後就刪，不會留在 SYNOX 這邊的硬碟上。

## 積木與組合：內建 41 個組合、127 塊積木

0.1.0 的 41 個題組變成 41 個組合（選單、分類、`suggest` 都跟原本一樣）；寫死在裡面的 135 個段落拆成 127 塊積木
（大多一對一，幾組幾乎一樣的段落併成同一塊，外加 `note`、`quote`、`kept` 三個通用的）。
29 個組合預設就出現，另外 12 個內建、但預設不出現：`/diary_setup` 列得出來，`/diary_tpl_restore <id>` 拿出來。

每一個在做什麼、什麼時候用，`/diary_templates` 看（`when` 那一句）；內建一覽與七種題型看 [TEMPLATES.md](TEMPLATES.md)
（那份寫的是 0.1.0 的題組格式，`/diary_tpl_save` 照樣收）；新格式（積木清單＋每用一次的覆寫）的正本在 [CONTRACT.md](CONTRACT.md) 第 2 節。

**起始組合**（`/diary_setup_init`，只加不刪）：`generic`＝不談信仰的八個（記事、三行、感恩、三段回看、情緒、難熬的一天、擔心、週回顧）；
`devotional`＝內建的全部（預設不出現的那幾個除外）。沒跑過＝跟 `devotional` 一樣。

- **改積木或組合不會動到已經寫好的日記**（日記存的是當下的積木與答案）；刪掉積木或組合，用它的日記內容還在，只是畫成純文字。
- 積木與組合的定義不進日記的歷史版本：內建的永遠拿得回來（`block_restore`、`tpl_restore`），自己做的要保留舊版就先用別的 id 複製一份再改。

## 存檔：不會弄丟東西

| 層 | 擋什麼 | 怎麼用 |
|---|---|---|
| **復原** | 剛剛那一下改錯了 | `/diary_undo`、畫面的「↶ 還原」（最近 20 次寫入，可以連按） |
| **原文** | 整理得不對 | 原文永遠留著（`/diary_show_source`）；AI 整理過的那一塊，你原本的答案另存一份 |
| **歷史版本** | 一次存檔存壞了 | `/diary_history`、`/diary_restore`（內容變短之前一定先留一份） |
| **垃圾桶** | 刪錯了 | `/diary_trash`、`/diary_undelete` |
| **整本備份** | 一次弄壞很多篇 | 寫入時每 6 小時自動留一份（最多 20 份輪流用）、手動的不會被清；還原前也先備份 |
| **匯出 JSON** | 電腦壞了 | `/diary_export_all`，存到雲端；格式名稱 `synox.diary.export` |

## 從 0.1.0 升上來

裝新版不用做別的。0.2.0 第一次打開一個人的日記本時：

1. **先整本備份**：留一份手動等級的備份（不會被自動清掉），名字帶 `before-blocks`；設定檔（自己的題組在裡面）另存一份在旁邊。
   備份寫不進去＝不轉，回一句「還沒辦法升級日記本」。
2. **在記憶體裡全部轉完才存**：中途出錯＝什麼都不存，下次再試。只轉一次。
3. **一天好幾篇併成一篇，什麼都不丟**：其他篇的結語變成一則備註、舊編號照樣找得到（`/diary_show 12` 會帶你到併進去的那一天）；
   題組已經刪掉、或答案形狀對不上的，降成純文字保留。自己改過的題組變成自己的積木與組合。
4. 歷史版本、垃圾桶、舊備份、舊的匯出檔在被拿出來用的時候照同一套規則轉。

**不能退回舊版**：轉過之後 0.1.0 讀不懂新的主檔；真的要退，只能靠第 1 步那份備份。這一段只在測試裡用假資料跑過，還沒拿真的舊日記試。

## 資料存哪

都在 SYNOX 的保管箱（密文）：個人版 `data/diary.json.enc`（日記、歷史版本、復原紀錄）、`data/diary.setup.json.enc`（設定、自己的積木、組合、詞彙與版型）、
`data/diary.backup-<槽>.json.enc`（整本備份）；伺服器版在 `data/users/<id>/` 底下，每人一份。
匯出、匯入用的暫存檔在你自己的資料夾（`/diary_setup` 會說在哪），傳完、匯完就刪。

**從原本的每日日記搬過來**：在原本的程式按「匯出全部」，把那個 JSON 放進上面那個資料夾、檔名改成 `import.json`，打 `/diary_import`
（舊格式照上面那套規則轉成一天一篇）。

## 跟原本的每日日記不一樣的地方（為了 SYNOX）

- 原本的網頁編輯器換成 SYNOX 的工具畫面（上面三個分頁）；畫面不能嵌 `<iframe>`，所以預覽是畫面自己照資料畫的，不是把輸出的 HTML 放進去。
- 原本的 PNG 是瀏覽器轉的；這裡給 SVG，要 PNG 用瀏覽器打開後截圖。
- 原本「用 AI 設計新版型」「AI 取名」要 Anthropic 的 key、直接叫 API：SYNOX 版不叫外面的 API（SYNOX 自己的 AI 可以替你取標題，用 `/diary_title`）。
  畫圖 prompt 是原本「沒有 key」的那一套規則。
- 原本的設定 `export_dir`（匯出到哪個資料夾）拿掉了：檔案直接傳給你。
- 版型原本是 Jinja2；SYNOX 不能替工具裝套件，所以內建一個只收原本版型用到的語法的小引擎（`if`、`for`、`set`、`include`、濾器 `runs`…），
  輸出跟原本逐字一樣。

## 測試

全部假資料、不連網：

- `tests/test_diary.py`（寫入規則、垃圾桶、歷史、備份、輸出、設定、權限、每人一份、密文）、`tests/test_diary_parity.py`（跟原本逐字比對：95 頁 HTML、60 張卡片、挑題組；期望值由 `scripts/dump_diary_parity.py` 從原本的程式錄下來）。
- 積木與組合 `test_diary_blocks.py`、積木庫 `test_diary_block_library.py`、詞彙表 `test_diary_vocab.py`、編輯指令與編號 `test_diary_edit.py`、
  跨組合定址 `test_diary_merge_addressing.py`、升級 `test_diary_migrate_open.py`／`test_diary_migrate_check.py`、
  畫面的讀與動作 `test_diary_app.py`、就地預覽 `test_diary_app_preview.py`。
