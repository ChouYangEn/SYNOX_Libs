# Changelog

工具庫本身的版本在 `VERSION`；每個工具的版本在自己的 `pack.json`（下面每行標出來）。格式照 Keep a Changelog。

## [Unreleased]

### Changed
- **`money` 0.5.0-alpha.5 → 0.6.0-alpha.1（alpha，尚未實機驗證；維持「暫停提供」）：補齊單機版記帳本的所有功能、修掉盤點出來的 bug（不把 bug 搬過來）**：M1 帶進單機版 0.19.1——分配用的「這期收入」薪水入帳前用預計的＋其他收入（一筆退款不再把預計薪水蓋掉、誤報「分配比收入多」；薪水用系統代號 `salary` 找），提醒與週報、月檢討書寫出期別日期（「11/5–12/4 這期」、最後 3 天「下一期 M/D 開始」）而不是「這個月」；畫面「收入（薪水用預計的）」；手機 CSS 的靜態檢查（`tests/money/test_mobile_css.py`）。`test_notify`、`test_home`、`test_review` 裡「這個月」的字樣改成期別日期（刻意的用語變更，B12）。 M2 修資料正確性的 bug（每個都有先紅後綠的測試，`tests/money/engine/test_bugfix_{periods,cards,relink,ingest}.py`）：B01 起算日 16 以後還沒產生過的期名找不到（逐日找期名對得上的那一期）；B02 期名年份不合理（0000-01）讓程式當掉 → 白話錯誤；B03 信用卡繳款照日期先進先出分給最舊的帳單（以前舊帳單沒繳也顯示已繳）；B04 總額 0 或負的帳單不用繳、不再提醒；B05 同一張帳單分兩次繳同樣金額不再撞唯一鍵；B09 ingest 的交易明細收 `instrument`／`multiplier`（期貨選擇權）；B10 刪掉或撤銷「連著別的東西」的交易會解開連結（負債排程、帳單、信用卡帳單、帳單明細，都記 audit），程式自己的冪等鍵撞到刪掉的那筆會救回來（`transactions.create_or_revive`），所以還款、繳帳單、補差額、固定項目刪掉後都能再做（含 B06 補差額第二次改成更新同一筆、B07 固定項目刪掉後「記下到期的」真的記、B08 `replace` 取代刪掉的那筆）；B11／B26 系統類別不在（舊帳本）時不再當掉；B25 還款那筆建的時候就帶 `debt_id`（audit 才完整）。 M3 修其餘的 bug（`tests/money/engine/test_bugfix_misc.py`，17 條先紅後綠）：B13 改一筆跟新增用同一套檢查（店家、對象、信心值）；B14 搜尋字裡的 `%`、`_` 照字面找；B15 金額一律 .5 進位（新的 `engine/services/rounding.py`，每日額度、估算、報表、0050 尺度都用它）；B16 滾存一路算到起算那一期（以前只走 36 期，`test_rollover` 那條期望跟著改）；B17 撥額度只接預期的錯誤；B18 併格子沒紀錄時用期別起算日（不是寫死 5 號）；B19 5 年多以前、又比帳本最早一筆還早的日期要 `confirm=yes`（畫面會先問「年份沒打錯嗎」；`ingest` 用 `"confirm": true`；匯入 CSV 不用）；B20 轉帳改類別時用途跟著新類別；B21 推送文字的表情符號刻意保留，寫進 CONTRACT；B22 很久沒送的週報不再一次全送（週也套 10 天期限）；B24 記住店家（merchant_aliases）記 audit、撤銷那一批會還原。 M4 整本帳搬家：新指令 `book_export`（整本存成 .db，或 `kind=month` 一個月存成 CSV，都放在自己檔案資料夾的 `exports/`）、`book_import`（危險動作、只收本人；先 `dry_run=yes` 只檢查，換之前現在這本先封存到 `book/archive/`，要回去就匯入封存的檔）；畫面設定頁「帳本」卡多「從檔案換上整本」（給檔名，畫面不能上傳），也寫清楚下載的 CSV 匯不回來（以前畫面說「再用指令匯入」但沒有那個指令，B23）；畫面動作用掉第 40 格，CONTRACT 寫明之後新動作一律併進 `op=`。 M5 搬舊帳本：`book_import` 認得單機版的帳本（資料庫版本 36），在暫存副本上轉成這個工具的格式（新的 `engine/services/standalone_import.py`）——補類別的系統代號（對不上的補停用的）、兩個用途的內部代號換新（名字不變；舊代號只放雜湊）、期計畫／檢討／改動紀錄裡的代號一起換（撤銷舊批次不會寫回舊代號）、補幣別與時差、拿掉單機版雲端同步的狀態；轉換前後比對筆數、金額、帳戶餘額、每期計畫，總覽與每一期算得出來才換，任何一步不對就整個放棄、現在這本不動；收據檔照位置從 .db 旁邊的 `attachments/` 複製，缺的列出來；比較舊或比較新的版本回白話（`tests/money/engine/test_standalone_import.py`，含 R2：payload_hash 跟單機版算的一樣）。 M6：引擎已有、聊天叫不到的功能都接出來了——`balance op=history／reserves`、`card_statement op=list／reconcile`、`setting` 不給東西＝列出、`review_due op=list`（排程跑 `review_due` 時順便記撲滿現金層這一期）、`ingest schema=<種類>`、`pbook op=move`（畫面：倉 →「搬交易進來」）、`piggy_set op=mark`；新的聊天指令 `quick`、`lunch`（文字選單，每一行照抄就記好；工具裡沒有按鈕回呼）、`invest`、`piggy`（唯讀）。新的動作都併進既有指令的 `op=`，畫面動作還是 40 個；`tests/money/test_parity.py` 把單機版命令列的 141 個能力逐一對到這個工具並真的跑一次（雲端同步照擁有者決定不做）。 M7：儲存層的接縫（只整理、不改行為）——`engine/storage.py`（`BookStorage`／預設 `LocalSqliteStorage`；開關帳本、commit 之後、封存匯出、整本換掉都經它，整本換掉 `book_epoch` 加一）、`engine/tables.py`（每張表的主鍵、身分、要不要同步、有沒有 audit；跟撤銷的清單對照，寫入的表沒有 audit 要寫原因）。這一版不連網、不同步（擁有者決定），接縫留給之後。 M8：舊試算表與手記股票總帳的匯入（G16、G17）——`/money_import_statement` 認得 xlsx（照 zip 開頭認），新的 `engine/services/xlsxlite.py` 只用標準庫讀格子裡的值（不跑巨集；拒絕 DOCTYPE、檔案超過 5MB、解開超過 60MB、超過 40 萬格），`statements/workbook.py`（記帳、負債、資產、計畫、投資五段，`part=` 只匯某幾段，逐類核對合計，重跑不多）、`statements/stockbook.py`（照寫的數字、當沖進操盤歷史倉、最後一次歸零之後進今年的倉、逐檔核對）；表名、欄名、標籤全寫在描述檔，內建 `workbook_sample`、`stock_ledger_sample` 是假的範例版面；`tests/test_gates.py` 白名單加 `zipfile`、`xml`（只准 xlsxlite.py 用）；測試的 xlsx 由 `tests/money/xlsx_fake.py` 現做。 M9：手冊補 `skills/balance.md`、`bills.md`、`piggy.md`、`query.md`、`style.md`、`pitfalls.md`（指令名換成這個工具的；`pack.json` 的 `agent.skill.topics` 與 SKILL.md 總表跟著加）；排程寫成使用者自己打一次的 `/schedule_add`（README「每天自動」、`skills/review.md`、第一次使用的最後一步）；README 新增「跟單機版不一樣的地方」；ADR-0019、給 SYNOX 的需求單 R9（指令可以不回話、按鈕回呼、建議排程、給工具用的 AI 入口）；本機的記帳頁與入口頁卡片寫上 0.6.0 的改動（還沒發佈）。
- **`money` 暫停提供（使用者決定：記帳還有問題，先讓大家用比較安全的）**：入口頁「第一次用？先裝這三個」的記帳換成實測通過的吉他和弦；記帳卡片與說明頁拿掉下載、改寫「暫停提供：還在修，先別裝」；README、`catalog.json`、`docs/site-tools.json` 同步標示。工具本身沒改、不升版。
- **`video-notes` 自動找不讀環境變數、不查 PATH（0.1.0-alpha.4 內，同一個尚未發佈的升版）**：alpha.4 的自動找用了 `shutil.which`（PATH）、`os.environ`（`VIDEO_NOTES_HOME`、`LOCALAPPDATA`）與 `sys`，違反「叫別的程式的工具只用少數模組、不讀環境變數」（`tests/test_gates.py`）。現在只看固定的常見資料夾（Windows 用 `~\AppData\Local\Programs\VideoNotes`），作業系統用 `os` 判斷；放別處用 `/v2n_setup`。README、說明頁同步。
- **`notes` 0.1.3-alpha.1 → 0.2.0-alpha.1（alpha，尚未實機驗證）：「📒 隨手記」與「• 子彈筆記」合成一個「📓 子彈筆記」，指令一律 `/note…`**（使用者決定：兩個工具重疊、讓人混淆）。子彈筆記的模型（• 任務 ○ 事件 – 筆記、`/note_today`、`/note_month`、`/note_migrate` 按鈕、`/note_done`、`/note_col` 主題清單）加上隨手記的 `/note_find`（舊名 `/note_list` 照樣能打）、`/note_rm`、`/note_clear`（DANGER）；`/note <字>` 沒寫符號＝筆記。0.1.x 的資料由 `migrations.py`（`data_schema` 1）在載入前升上來；新增 `agent` 區塊（觸發字）、面板 `GET /today`、`category` 記錄與日記；`requires` 改 `synox >=0.2.2`、`sdk >=0.2.3,<0.3`。舊 `/bj` 的資料用 `/note_import` 搬（SDK 讀不到別的工具的資料）。
- **`bullet` 0.1.3-alpha.2 → 0.1.4-alpha.1（最後一版，alpha，尚未實機驗證）**：已合併到 `notes`。照樣能用、回覆多一行提示；新增 `/bj_export`（回幾則 `/note_import bj1 …`，整段貼回去就搬好）。`catalog.json`：「規劃」群組改列 `notes`，`bullet` 移到新的「舊版子彈筆記（只用來搬資料）」群組；下一次發佈後搬進 `legacy/`。
- **`video-notes` 0.1.0-alpha.3 → 0.1.0-alpha.4：自動找 Video Notes、任何前提沒過都帶你修**：建議裝在家目錄下的 `VideoNotes` 資料夾（Windows exe）或 `~/PersonalToolZoo`（原始碼）；沒設定時在常見位置＋PATH 找（只看不執行），`/v2n_setup program=auto` 或 AI 代填（確認卡）才存；沒設定、找不到、`--check` 沒過、工作因環境失敗時回作業系統對應的步驟、每項怎麼修、AI 三種選法與說明頁連結；新增 `/v2n_fix`（危險，Windows 叫 VideoNotes 補 ffmpeg／Deno）、`/v2n_setup ai=… model=…`；修「剛做完的工作被誤記成 SYNOX 重開過」的競態。說明頁加「裝在哪、怎麼裝」（`#install`）與「用哪個 AI」（`#ai`）兩段（`site-tools.json` 新欄位 `install`、`ai`）。在 Linux 上用真的 VideoNotes 原始碼＋真的 SYNOX 跑通過（AI 用本機假服務）；SYNOX 目前沒有給工具借用的 AI 接口。
- **下載連結指到發佈頁上現有的版本（`docs/released.json`）**：工具升版到上傳之間，`links.py` 原本把每頁連結改成 pack.json 的新版——發佈頁上還沒有那個檔，所以產生的頁沒重新產生、money／road 手寫頁也只好手動改回舊檔（`test_links`、`test_build_site` 因此紅）。現在 `docs/released.json` 記發佈頁 `index.json` 的版本（`links.py --released <index.json>` 產生，從 v0.6.0 發佈頁抄的），下載網址與 `<名字>-<版本>.synoxpack` 字樣照它；頁首 `<名字> · v` 照 pack.json（開發中）；產生的工具頁另寫「這一版 vX 還在開發，現在下載到的是 vY」。快照 tag 跟 `VERSION` 不同或沒有快照＝照 pack.json（舊行為）。RELEASING.md 步驟 e 加上傳完更新快照；重新產生 12 個工具頁、10 個手寫頁的版本字樣（待發佈，見 guitar 0.4.0 交接檔）。`test_links` 的「頁面只連 build 產生的檔」改成「發佈頁上有的或 build 產生的」（設計改了），新增快照的測試。
- **`video-notes` `program` 只收 VideoNotes，不分誰下的（0.1.0-alpha.3 內，同一個尚未發佈的升版）**：`/v2n_setup` 標危險（DANGER）後，AI 的呼叫是 SYNOX 先送確認卡、按 ✅ 才以「人按的」身分執行，工具裡「呼叫者是 AI 才檢查檔名」那段永遠跑不到——AI 能經確認卡把 `program` 設成任何 .exe／.py。現在 `program` 一律只收 `VideoNotes….exe`、`VideoNotes.py` 或資料夾（人打的也一樣）；說明頁的 `/v2n_setup` 標籤改成「危險」（`docs/site-tools.json` 原本寫 write，跟程式不一致）。測試的假 Video Notes 改名 `tests/fixtures/videonotes_fake/VideoNotes.py`，新增「AI 代填→確認卡→按了才存、不是 VideoNotes 按了也不收」的測試。
- **`money` 編號說明改對（0.5.0-alpha.5 內，同一個尚未發佈的升版）**：記帳的編號是 `t_` 開頭的一長串（不是 1、2、3），alpha.4 的說明卻寫「# 後面的數字」、缺編號時的提示還說「在每一行最後面」，小模型可能只抄一段或找錯地方；現在 AI 情境、缺編號提示都寫「`#` 後面 `t_` 開頭那一串，整串照抄」。`tests/money/test_ledger.py` 原本斷言 `#1 `（以為是流水號、從沒對過），改成檢查每行開頭 `#t_…`。
- **`course-teacher` 0.1.0-alpha.2 → 0.1.0-alpha.3（alpha，尚未實機驗證）：一般使用者用得起來、小模型叫得對**：盤點真的 SYNOX 逐一跑過每個指令後補的缺口。小模型（每輪 12 個工具）：AI 看得到的指令 14 → 12（`courses` 併進 `outline`、概念改在 `unit_add concepts=` 一起加，兩個指令只給人打），觸發字補背單字／學得怎樣／測驗／小考，SKILL.md 改成短表，給 AI 的結果拿掉空欄位、每個都在 600 字內。新功能：`/mentor_demo` 一鍵加 10 題示範課（內容是這個工具怎麼用；擁有者 2026-12-08 決定）、`/mentor_giveup` 與〔🤷 不會，看解答〕按鈕（只給本人，算答錯、紀錄標看過答案）、`/mentor` 說今天新學哪個單元與哪些單元還沒有題目、好幾門課時 `outline`／`stats` 列全部不報錯。修正：選項打亂後回饋的「正解：A」用的是出題時的字母、跟畫面不一樣，改成畫面上的字母。`tests/course_teacher/test_finish.py`；`test_callers`、`test_flow_v0`、`test_leak` 照新的指令清單改（刻意的設計變更）。
- **`todo` 0.1.3-alpha.1 → 0.2.0-alpha.1，`todoist` 下架併進來（維護者決定：同一個功能只留一個工具）**：同一組 `/todo` 指令，預設照舊存在這台電腦（不連網、伺服器版每人一份）；`/todo_set backend=todoist` 改讀寫自己的 Todoist（token 只走網頁「🔌 連接」＝`auth.fields`＋`pack.secret`，不經聊天，所以照 ADR-0006 第 4 節也開給成員，`access` 維持 `member`、`capabilities` 改 `["network"]`）。新增 `/todo_due` 改期、`/todo_tags`；清單每行編號在最前面；`/todo_rm` 改 DANGER；category「時間與待辦」。舊 todoist 使用者要重填一次 token（SDK 不准讀別的工具的保管箱）。`packs/todoist` 搬到 `legacy/todoist`（`tests/test_gates.py` 多 `MEMBER_CONNECT`、`CONNECT`／`SMOKE`／`catalog.json`／`sync_shared.py` 拿掉 todoist；Todoist 的測試搬進 `tests/test_todo.py`）。alpha，尚未實機驗證。
- **`road` 0.1.1-alpha.1 標「✓ 實測通過」（程式沒變）**：擁有者在真機用真實路況資料查 `/road 國1 北 林口 五股`（3 段、8.4 公里、約 9 分 17 秒），結果正確；`docs/site-tools.json` 加 `verified`，路況頁加實機對話與綠色狀態，入口頁路況卡片標綠。
- **`video-notes` 沒設定／找不到／檢查沒過時，回覆帶「第一次設定」說明頁連結**（0.1.0-alpha.3 內，同一個尚未發佈的升版）：不再只叫人打 `/v2n_setup program=…`；改成一句白話＋說明頁連結（網址來自 `pack.json` 的 `help_url`，連到頁上的 `#first-setup`）＋一行給進階的指令；SKILL.md 要 AI 把連結交給使用者、不要叫他自己打路徑。說明頁（`docs/site-tools.json` 新欄位 `setup`，`scripts/site_tool_template.html` 新增一段 `id="first-setup"`）加「第一次設定」四步（下載 Video Notes、`--check`、`/v2n_setup`、`/v2n_check`）。線上頁待發佈（見交接檔）。
- **小模型也找得到、AI 能設定**：實機回報（約 9k context 的本機模型）貼了 VideoNotes 路徑沒反應、貼 YouTube 網址說「做不到」。原因在我們：pack.json 沒有 `agent` 區塊（沒觸發字，工具被每輪 12 個的上限擠掉）、SKILL.md 沒有 frontmatter（技能索引是空的）、`setup` 不給 AI。現在：加 `agent`（觸發字影片／YouTube／筆記／摘要／VideoNotes…）、SKILL.md 改成短版附 frontmatter、各指令說明縮短並帶關鍵字、`setup` 讓 AI 代填 `program`（`callers` 加 `ai`、標危險＝一定先送確認卡；只收 VideoNotes 的 exe／VideoNotes.py／資料夾）、`/v2n_check` 回「目前選用的 AI」。對真的 VideoNotes v2.2.0-alpha.2 的 `--check` 實測過。
- **工具分類寫入 `pack.json`（`category`）**：照 `docs/CONTRIBUTING-TOOLS.md`「工具分類」七類，25 個工具各自寫入 `category`（claude-relay 不在總覽頁，先留空；diary、files、html-snap、road、speech、workday、workspace 原本的舊分類值改成七類名字）。因 pack.json 變了，沒有 `[Unreleased]` 改動的工具各升一個 alpha（stable 0.1.2 → 0.1.3-alpha.1，其餘 alpha.N → alpha.N+1；只補分類，行為不變、尚未實機驗證）；guitar 0.4.1-alpha.1、money 0.5.0-alpha.5、road 0.1.1-alpha.1 本來就是尚未發佈的升版，不再多升。入口頁卡片備註補「下一版 … 開發中」。
- **工具分類統一（文件）**：`docs/CONTRIBUTING-TOOLS.md` 新增「工具分類」＝總覽頁七個分類（記錄與日記、時間與待辦、錢、生活資訊、學習與興趣、檔案與電腦、接別的服務）當 `pack.json` `category` 唯一來源；各工具的 `category` 實際寫入要升 `version`，待下一次各工具發版時一起改。
- **`road` 0.1.0-alpha.1 → 0.1.1-alpha.1（alpha；基本查詢已實機，這版修正尚未實機驗證）：`/road_set` 先檢查值再存、各指令說明看得懂**：實機回報 `/road_set road 永和運動中心？` 竟然「改好了」；現在預設國道只收認得的國道（國1～國10、國1甲、國3甲、五楊、台61～台88，國道一號、中山高等寫法也行），其餘 provider／dir／unit／lines／events 錯了都回可以填什麼；`/road_set`、`/road_settings` 用白話說明每一項（做什麼、可填、例子），`/road_save`、`/road_rm`、`/road_eta` 不帶字會說明用法（常用路線是什麼、要金鑰怎麼設）；指令欄位改成不強制必填，讓這些說明真的出得來。`tests/test_road.py` 補案例。代測（真的 SYNOX＋假 HTTP）：8 項重測都照預期；修掉兩個舊測試抓到的字樣回歸（`/road_save` 回覆保留「存好了：名字」、provider 錯誤保留「只能是 auto、tdx、google」），存「起點 到 終點」的回覆不再括號套括號；README、SKILL.md 改寫成每個指令附一個例子與實際回覆。
- **`money` 0.5.0-alpha.4 → 0.5.0-alpha.5（**alpha，尚未實機驗證**）：明細點開一筆後，最下面的「刪掉」按鈕是一塊沒字的紅色、存摺那一行第二行字與餘額被切掉**：原因是 `.btn.danger` 只指定字色，共用樣式的紅底把紅字吃掉；現在底色、字色、框線一起寫死（亮／暗色都清楚，撲滿、規劃、設定的危險鈕一併修好），`.entry` 明確不限高、不裁切、金額欄不縮。只改 `style.css`。
- **發佈流程：新的 `scripts/release_merge.py`（不動任何工具版本、`VERSION`）**：build 每次全部重打包、沒改版的工具 sha256 也會變；這支把備份的舊 `index.json`、發佈頁現有檔、這次簽過的 `dist/` 合併成「只含改版工具檔＋合併後 `index.json`、tools zip、`SHA256SUMS`」的上傳包，同版本 sha256 不同／列了卻沒改版就拒絕，並印出上傳與 `pack_tags.py`／`git tag -s` 指令（不連網、不簽章）；`docs/RELEASING.md`、guitar 0.4.0 交接檔改用它，`tests/test_release_merge.py`。
- **`money` 0.5.0-alpha.3 → 0.5.0-alpha.4（**alpha，尚未實機驗證**）：小模型「列出今天記帳→隨機刪一筆」會說沒有列表工具、編造 `bj_rm`**：原因是 `money__list` 的編號在行尾、小模型整理成表就掉了，且對話被省略後舊編號不見；現在 `money__list` 每行開頭 `#編號`、結尾提示 `money__edit`／`money__rm`，list／rm 的 AI 情境說明改短改明，SKILL／record.md 補「刪前重新 list、隨機刪要請使用者挑」；AI 工具數不變（15）。`tests/money/engine/test_ai_guidance.py`、`test_ledger.py` 補案例。
- **`guitar` 0.4.0 → 0.4.1-alpha.1（尚未實機驗證）：AI 不再自己排六弦 TAB、和弦＋分散一次叫對工具**：實機回報 AI 回 Am 的六弦文字譜弦序讀反（e0 B2 G2 D1），是 AI 照「Am：x 0 2 2 1 0」這一行自己排的（工具的按法沒錯）；現在經 AI 呼叫或 channel 不收圖時，工具附排好的文字 TAB（第1弦在上、等寬）＋每根手指，一行按法標明「第6弦→第1弦」；`chord__arp` 的描述與 SKILL 寫明它也附和弦圖、同一句要和弦又要分散只叫它，SKILL 禁止自己寫 TAB／指法；arp 圖送不出去時改送文字版按法。`tests/test_guitar_diagrams.py` 補案例。
- **`money` 0.5.0-alpha.2 → 0.5.0-alpha.3（**alpha，尚未實機驗證**）：「可能重複」提示改準、選項都能執行**：以前只要同金額、同帳戶、差一天內就算重複（午餐 10,000 與「APPL 股票」10,000 被誤報），現在說明完全沒共同字或類別不同就不算；提醒寫出新舊編號與組號，並指明 `money__dedup`（keep_both／delete_newer／merge）與 `money__rm`（DANGER，先出確認卡）給 AI 叫，SKILL／record.md 補對照；`tests/money/engine/test_dedup.py`、`test_ledger.py` 補案例。
- **發佈流程：每個工具各自的版本 tag，`VERSION` 凍結（不動任何工具的版本）**：工具發佈＝升 `pack.json` 的 `version` ＋ 簽章 tag `<name>/v<version>` ＋ 原地更新現有目錄發佈頁；根目錄 `VERSION`（0.6.0）與 `v<VERSION>` tag 不動，只有工具庫本身的 index／打包／簽章格式變了才升；SDK 版本在 SYNOX（`requires.sdk`）；新的 `scripts/pack_tags.py` 列出這次要建的 tag、`--check` 驗 tag 指到發佈 commit、`--index` 擋「同名同版本 sha256 變了」；`docs/RELEASING.md`、`docs/CONTRIBUTING-TOOLS.md` 補規則，`tests/test_pack_tags.py`。
- **`guitar` 0.4.0-alpha.1 → 0.4.0（使用者已在真的環境實機驗證 0.4.0，確認能用）**：只拿掉 `-alpha.1` 後綴與 README 的「尚未實機驗證」說明，程式沒變；`stage` 仍是 `alpha`。公開頁與發佈檔仍是 v0.6.0 的 alpha.1，跟下一次發佈一起更新。
- **GitHub 帳號改名，連結改用新帳號名（不動任何工具的版本）**：`scripts/links.py` 的 `REPO_URL`、入口頁與衣櫃頁的樣板、`docs/site/*.html`、`docs/site-tools.json`、`README.md`、`docs/RELEASING.md` 裡 `github.com/<帳號>/…` 的網址都換成新帳號名，不再靠 GitHub 的舊名轉址（舊名被別人註冊後轉址就失效）。改到的頁重新蓋頁面版本；線上頁的 rev 不動，跟下一次發佈一起上線。已發佈的 v0.6.0 檔案與 `index.json` 不重做。工具內 README 連到其他 repo 的三處（`claude-resetter`、`usb-keys`、`video-notes`）要升工具版本，這次沒動。

### Added
- **發佈 `v0.6.0`（`VERSION` 0.5.0 → 0.6.0）**：新工具 `workday` 0.1.0-alpha.1（💼 要上班嗎，群組 `/workday`；尚未實機驗證）、`video-notes` 0.1.0-alpha.2；入口頁、每個工具頁、衣櫃頁、README 的下載連結改指 v0.6.0。
- **`video-notes` 0.1.0-alpha.1 → 0.1.0-alpha.2**：只把說明裡的範例換成一般的詞，功能沒變。
- **`workday` 0.1.0-alpha.1（新工具「💼 要上班嗎」；stage test、alpha，尚未實機驗證；`requires.sdk` `>=0.2.3,<0.3`；[ADR-0018](docs/adr/0018-workday-tool.md)）**：群組 `/workday`，17 個指令。某一天要不要上班，答案只有要上班／不用上班／不確定（查不到一律不確定）；「我」預設照政府辦公日曆（政府資料開放平臺資料集 14718，執行時抓、快取在自己的保管箱、會跟著官方更正），也能替伴侶、家人記固定每週、輪班循環、月班表、跨夜班、單日調整。照片班表由對話 AI 讀、交草稿，只有本人按〔存起來〕才存（`callers`）；AI 的其他小改動直接生效，回覆排出接下來 14 天。只連 `gov.tw` 底下的 https、自己檢查轉址、限制大小。`tests/test_gates.py`（`CONNECT`；多准 json，旁邊寫理由）、`test_access`、`test_build`（`SMOKE`）、`catalog.json`（「要上班嗎」群組）、`scripts/sync_shared.py`（`zhdate`）一起登記；給 SYNOX 的需求單 R8。發佈前審查補強：堵住反斜線繞過網址檢查、不退回比快取舊的日曆檔、`更新` 真的重抓、看不懂的標記一律不確定、預覽之後內容變了就不存、預覽一定寫上班或休、AI 的錯誤訊息不列別人、日期認得剛過的那一天與民國年。
- **發佈 `v0.5.0`（`VERSION` 0.4.0 → 0.5.0）**：新工具 `course-teacher` 0.1.0-alpha.1（🎓 自學家教，群組 `/mentor`；尚未實機驗證）、`diary` 0.2.0-alpha.2；入口頁、每個工具頁、衣櫃頁、README 的下載連結改指 v0.5.0。
- **`diary` 0.2.0-alpha.1 → 0.2.0-alpha.2**：只改工具裡的 README（照 0.2.0 的積木、組合、一天一篇、三個分頁重寫），程式沒變。
- **`course-teacher` 0.1.0-alpha.1（新工具「🎓 自學家教」；stage test、alpha，尚未實機驗證；`requires.sdk` `>=0.2.3,<0.3`、`requires.synox` `>=0.2.2`；[ADR-0017](docs/adr/0017-course-teacher.md) 改「已採用」）**：群組 `/mentor`。開課、單元、概念；出題（選擇、複選、是非、數值、短答、自評卡）交進來就跑確定性的檢查，全過直接進使用者自己的題庫（AI 出的標「AI 出題」），沒過留在草稿區附原因；一題一則帶按鈕作答、規則評分、答錯的本場最後再出一次；固定階梯的間隔複習（學習日凌晨 4 點分界）；`/mentor` 今天、`/mentor_stats` 進度、唯讀面板。交答案、自評、作保、設定、刪整門課只給本人（`callers`＋`ai=False`＋工具內再查一次）；AI 叫得到的指令經單一出口、跟目前這題有關的只來自 `ai_view`（外洩測試窮舉每個狀態）；AI 只能修自己出、還沒進過題庫的草稿。嚴格度工具／課／單元三層；類別鎖讀擁有者在「習慣與規則」設的 `courseteacher.lock`，只擋標了類別的內容，練習中途才鎖的也停；**伺服器版成員目前不受類別鎖保護**（SYNOX 只給擁有者自己的對話這個值；需求單 `docs/synox-requests/` R7、ADR-0017 第 7 節）。第一個從第一天就宣告 `data_schema` 的工具（`migrations.py`）。`tests/test_gates.py` 多一段這個工具的多檔檢查（多准 json、hashlib、unicodedata，旁邊寫理由）；`test_build`（SMOKE）、`test_isolation`（CASES）、`catalog.json`（「自學」群組）一起登記。
- **發佈 `v0.4.0`（`VERSION` 0.3.1 → 0.4.0）**：新工具 `files`、`weather`、`road`、`speech`、`html-snap`、`workspace`、`claude-resetter`（都是 0.1.0-alpha.1，尚未實機驗證）、`guitar` 0.4.0-alpha.1；入口頁、每個工具頁、衣櫃頁、README 的下載連結改指 v0.4.0。私人工具 `claude-relay` 不在發佈頁上。
- **`diary` 0.1.0-alpha.1 → 0.2.0-alpha.1（alpha，尚未實機驗證）**：ADR-0010 的積木／組合／一天一篇／三個分頁的完整畫面版（重建的內容在下面各行）；第一次打開會先把整本日記備份，再轉成新格式。
- **公開頁的同步標頭（工具庫本身的腳本，不動任何工具的版本）**：`docs/site/*.html` 每一頁 `<head>` 多了 `artifact-url`／`artifact-rev`／`artifact-lock` 三個 meta，正本在 `docs/artifacts.json`（每頁加 `rev`、`lock`；還沒發佈的產生頁登記在新的 `unpublished`）。產生的頁由樣板放、手寫頁由 `scripts/build_site.py` 換那一段，`build_site.py --check` 會擋對不上的；新的 `scripts/artifact_meta.py`（`show`／`compare`／`lock`／`release`／`bump`／`set-url`）給發佈線上頁的 session 上鎖、解鎖、第一次發佈登記網址，每次都重新蓋頁面版本。現有每一頁 rev＝`2026-12-02.0`（標頭在本機加上、還沒帶著標頭發佈過）。流程寫在 `docs/ARTIFACTS.md`；測試 `tests/test_artifact_meta.py`。
- **`claude-resetter` 0.1.0-alpha.1（新工具；stage test、alpha，尚未實機驗證；`requires.sdk` `>=0.2.3,<0.3`）**：把另外裝好的 ClaudeTimerResetter 接進 SYNOX，群組 `/resetter`，只給擁有者、只能私訊。`/resetter_usage` 看額度（不花錢）、`/resetter_refresh` 該刷新才刷新（約 $0.00025，人、AI、排程都能叫；`force=是` 與 `/resetter_setup` 只有本人）、`/resetter_check`。只宣告 `subprocess`：經 SYNOX 的 JobRunner 叫 resetter 的 `usage`、`ping`（`--json`），自己不讀 `~/.claude`、不連網、不碰檔。共用橋接層 `packs/_shared/resetterbridge.py` 由 `scripts/sync_shared.py` 複製進 `pack.py`。定時刷新用 SYNOX 內建的 `/schedule_add 08:40 /resetter_refresh`。
- **`claude-relay` 0.1.0-alpha.1（新的私人工具，`publish: false`、`stage: test`；alpha，尚未實機驗證）**：讓因為額度停住的 Claude Code 對話，在你本人＋手機驗證器授權（有期限、有次數）之後，被送一句固定的 `continue` 接著做（經使用者自己裝的 ClaudeTimerResetter，現在送或 `at=` 交給它的排程器；也能 `/schedule_add … /relay_continue …`）。只做低風險層：送的字與權限模式寫死、AI 與手機遠端不能續跑、每日上限、連續失敗自動凍結、`/relay_freeze` 一鍵停、稽核；任意文字與開新對話不做（[ADR-0016](docs/adr/0016-claude-relay-continue-only.md)）。`tests/test_gates.py` 多一段私人工具的登記，`tests/test_synox_integration.py` 的「全部一起載入」改比含私人工具的清單。
- **`html-snap` 0.1.0-alpha.1（新工具，`stage` alpha，**alpha（尚未在 SYNOX 實機驗證）**；[ADR-0015](docs/adr/0015-first-cli-tool-html-snap.md)）**：網頁轉長圖，工具庫第一個 kind=cli 工具（`runtime.python: "auto"`，T2）；`/snap`、`/snap_settings`、`/snap_set`、`/snap_status`、`/snap_list`；測試基礎設施補上 kind=cli 的最小支援。
- **`speech` 0.1.0-alpha.1（新工具，`stage` alpha，alpha（尚未實機驗證））**（[ADR-0013](docs/adr/0013-speech-tool.md)）：文字轉語音（`/speech`，音檔用 `send_document` 傳給你、存在自己的語音資料夾 `out/`）與語音轉文字（`/speech_stt`，語音資料夾 `inbox/` 的音檔 → text／srt／vtt），Azure Speech、OpenAI（tts-1＋whisper-1）、Google Cloud 三家都做，`/speech_settings`、`/speech_set` 分別選供應商、語言、聲音、語速、格式；金鑰走 `auth.fields`＋`pack.secret`、只給擁有者；三家都只對假 HTTP 測過（`tests/test_speech.py`）。
- **`road` 0.1.0-alpha.1（新工具，`stage` alpha，alpha（尚未實機驗證））**（[ADR-0014](docs/adr/0014-road-tool.md)）：台灣國道即時路況 `/road 國1 北 林口 五股`（高公局開放資料，免金鑰；XML／JSON／gzip 都讀）、事故施工 `/road_events`、起點到終點 `/road_eta`（TDX 或 Google Routes API，金鑰走 `auth.fields`＋`pack.secret`）、常用路線 `/road_save`／`/road_routes`、設定 `/road_settings`／`/road_set` 與唯讀設定面板；`access: owner`；`tests/test_road.py` 全用假 HTTP，`test_gates`（CONNECT、多准 zlib／json）、`test_access`、`test_build`（SMOKE）、`catalog.json`（「路況」群組）一起登記。
- **`weather` 0.1.0-alpha.1（新工具，`stage` alpha，alpha（尚未實機驗證））**：🌤️ 天氣與穿衣——`/wx` 現在天氣＋預報、`/wx_wear` 穿衣建議（體感、降雨、風、UV、溫差、活動類型）、`/wx_air` 空氣品質與紫外線、`/wx_typhoon` 人事總處停班停課（寬鬆解析，看不懂附原網址）；設定 `/wx_settings`／`/wx_set`（地點、體感、活動、縣市、天數）＋唯讀設定面板。資料 Open-Meteo（免金鑰），`access: owner`、`capabilities: ["network"]`；`tests/test_weather.py` 全用假 HTTP，`test_gates`／`test_access`（`CONNECT`）、`test_build`（`SMOKE`）、`catalog.json` 一起登記。
- **`files` 0.1.0-alpha.1（新工具，`stage` alpha，alpha（尚未實機驗證））**（[ADR-0012](docs/adr/0012-files-tool.md)）：在擁有者白名單的幾個資料夾（每個只讀或讀寫，只有本人能加減）裡找、搜內容、分段讀（回版本號）、寫新檔、覆寫／附加／取代一段字（要對得上版本號、先備份、可 dry-run）、搬移與刪除（先送預覽卡、按確定才做，刪除進工具自己的垃圾桶）、`/fs_undo` 退回、`/fs_stop` 緊急停止、`/fs_settings`／`/fs_set` 設定；路徑先解開再判斷、禁區優先於白名單、不執行任何程式；`test_gates`、`test_build`、`test_access`、`catalog.json` 一起登記。
- **`guitar` 0.3.0-alpha.1 → 0.4.0-alpha.1（只給圖＋調查資料集補齊和弦；仍是 alpha、尚未實機驗證）**：會回和弦的指令只給和弦圖，圖說只有名稱＋「開放／橫按／簡易」，按法文字、每根手指、組成音說明、提醒、💡 都拿掉（AI 呼叫或 channel 不收圖時才給一行按法）；`/chord_info`＝全部按法一張圖、`/chord_tones`＝每條弦下面寫音的圖、`/chord_all <根音> 更多`＝延伸和弦、`/chord_key` 附圖。按法資料改由 `scripts/guitar_chords.py` 從 `docs/research/20261125-guitar-chord-voicings.json`（780 和弦、逐弦驗算）＋0.3 手抄按法產生：新增 11、m11、13、7b9、7#9、7b5、7#5、6/9、maj7#11、maj13、9sus4（不再當 7sus4）、省略音 14 種（`C(omit3)`＝C5、`Cadd9(omit3)`＝Csus2）、斜線和弦 240＋；最低音不是根音的簡易按法改歸斜線和弦（Bm/F#、B/F#、Bb/F、Cm/G、Bm/D、G/D）；大橫按改用食指橫按的手指；橫按壓過不彈的弦的按法不收；搜尋排出來的按法圖片只給前 2 條。面板卡片只剩圖＋短標籤，`/data` 帶全部資料（`shown`、`tier`、斜線 `common`）。
- **`diary`（0.1.0-alpha）：把安全網動作掛進畫面（Gate 3）**：`undo`／`rm`（DANGER）／`text_replace`／`restore`／`undelete` 現在是畫面動作（`appwire.py`＋`pack.json`，每個＝同名、同程度的指令）。② 編輯頁首多了「↶ 還原」（看 `meta.undo`）與「換字」modal（範圍 block／entry／source，可先試算、超過 5 處擋）；② 最近的日記每列多了「🗑 刪掉這一天」（DANGER，進垃圾桶）；③ 新增「救回」分區＝垃圾桶 `undelete`＋逐天歷史版本 `restore`。沒動 render／選單 parity，也沒改指令語意。`setup_init` 這一階段仍只在聊天（CONTRACT §8.2 已標）。測試：`tests/test_diary_app.py` 動作集快照補上新動作、安全網 smoke（rm→trash→undelete 來回）。
- **`diary`（0.1.0-alpha）：就地預覽（`app/js/preview.js`＋`app/css/preview.css`，Phase 3D）**：② 編輯分頁的右欄與 ① 隨手寫分頁用它把一天畫成「排好的那一頁」——4 版型（letter／ledger／manuscript／postcard）× 5 紙色、每一塊的墨水色、左緣帶編號，盡量貼近 `export` 的樣子。勾選題只畫選到的、沒選到的收進「＋N」展開；AI 整理過的塊標「AI 整理」＋「顯示原文」（走 `show_source`）。CSP 決策：沒有讀會回整頁 HTML、`innerHTML` 又被禁，所以用畫面既有的讀（`show`／`blocks`／`vocab`）在前端用 DOM 自畫（紙色／結構 port 自 `engine/document.py`＝FDJW `core/{document,themes}.js`，富文字用 `DOMParser` 對齊 `engine/richtext.py`）；沒有動 `appwire.py`／`pack.json`／render、沒有新增任何讀。PNG 退回 DOM 預覽（kit-first CSP 下無可用的 html→canvas）。決策與限制記在 `docs/design/diary-ui/20261125-preview-csp.md`；新測試 `tests/test_diary_app_preview.py`（N 選 2 只畫選到的、讀的路徑攤出選到的 id 與全部選項）。
- **`diary`（0.1.0-alpha）：③ 積木與設定分頁＋web.app 再掛 11 個動作**（`vocab_add`／`vocab_rm`／`block_save`／`block_delete`（DANGER）／`block_restore`／`tpl_save`／`tpl_rm`（DANGER）／`tpl_restore`／`settings_set`／`backup`／`backup_restore`（DANGER））：詞彙、積木庫、組合庫、設定與備份；手機入口上刪除類按鈕停用。

### Fixed
- **`diary`（0.1.0-alpha）：Gate 3 兩個確認的 bug（只動畫面分頁，engine render 一字未改）**：① 隨手寫以前一律用 `template:"jot"` 送 `compose`，把一句話補到已經在別的組合（例如 day-review）底下的日子時，會觸發 `switch_entry` 把那一天重新鋪版（打亂積木順序、蓋掉 `template_id`／`closing_label`）；現在只在「還沒有任何積木的全新一天」才帶 `template`，否則只接在後面（`jot.js` 先讀 `show` 判斷）。就地預覽的結語抬頭以前寫死「給主的話」，現在讀這一篇組合真正的 `closing_label`（`preview.js` 的 `(entry && entry.closing_label) || 預設`）——`show` 不帶這個欄位，所以 label 全在前端從 `templates`／`template` 讀補上（① 走 `loadForDay`、② 走 `editor.js`，順便救活了編輯頁本來就沒顯示的結語區），沒有動 bridge。回歸：`tests/test_diary_app.py`（jot 追加不重鋪）、`tests/test_diary_app_preview.py`（preview.js 原始碼斷言＋`template` 讀帶 `closing_label`）。
- **`diary`（0.1.0-alpha）：修掉積木實例跨組合相撞的資料毀損（Gate 2 P0）**：同一天分多次、用不同組合寫（或遷移時同一天多篇併成一篇）時，共用的積木 id（`notes-list` 在 jot 與 free-bullets、`thanks-list` 在 4 個組合、`prayer-list` 在 3 個）會讓 `put`／`overwrite`／`show`／`export` 打到別次寫入的那一塊，無聲蓋寫或讀不到。
  現在每一塊實例記下它來自哪個組合（`inst["tpl"]`，畫圖不看它、不影響輸出與逐位元組 parity），定址改成「這個組合的第 k 個某積木 → 這一篇裡 `tpl==該組合` 的第 k 個（照文件順序）」；新寫入與遷移一致（同一天 jot 再 free-bullets＝兩塊獨立的 `notes-list`）。
  匯入同一天多篇改走 §4.4 的 `merge_day`（不再 `instances.extend`），不再產生重複的 `(block, n)`、也不再掉第二篇的結語。遷移前也多備份一份設定檔（`diary.backup-<槽>-setup`，§4.1 第 2 點）。同一天重複用同一個組合：兩塊都留著、第一塊可定址（judge 認可的邊界）。
  render／選單逐位元組 parity 一字未改。回歸測試：`tests/test_diary_merge_addressing.py`。

### Added
- **`diary`（0.1.0-alpha）：① 隨手寫分頁（`app/js/jot.js`、`app/css/jot.css`，Phase 3B）**：大輸入框＋「＋ ＞ ＃」一鍵插入、右側打字就更新的分段與建議（畫面自己用規則算，不叫 AI、不把日記放在讀的網址上）；「存成今天的原文」＝`compose`（接在今天原文後面）、「交給 AI 整理」＝`compose` 標 pending（不叫模型）、可看已存原文（`show_source`）。只用已掛上的讀寫，沒動 `appwire.py`／`pack.json`／render。
- **`diary`（0.1.0-alpha）：② 編輯分頁，並把積木編輯那一批掛上 `web.app`（Phase 3，仍是 alpha、尚未實機驗證）**：`bridge/appwire.py`＋`pack.json` 把 Phase 3A 的動作（`compose`／`answer_set`／`text_replace`／`undo`／`block_add`／`block_rm`（DANGER）／`block_move`／`block_repeat`／`color_set`／`emoji_set`／`theme_set`／`layout_set`）與讀（`show_source`／`preview`／`blocks`／`vocab`）掛成同名、同程度的畫面動作／讀，並把畫面專用的 `meta` 補上指令維護的 `write_seq`、`pending`、`undo`（CONTRACT 8）。② 編輯分頁（`app/js/editor.js`＋`app/css/editor.css`）：左挑組合（`switch`，答案不會不見）／版型／紙色／最近的日記，中一塊一塊填（筆色、清單加減、積木加／刪／搬／重複），右用 `preview` 的資料自己畫出帶編號的一頁；桌機三欄、≤820px 四分頁；只經 `SynoxApp.read/act`、不自己連線、不嵌別的頁。render／選單逐位元組 parity 與既有指令行為一字未改；新測試在 `tests/test_diary_app.py`（meta 擴充、compose→answer_set→preview／show_source 端對端）。
- **`diary`（0.1.0-alpha）：積木編輯指令（Phase 3A，仍是 alpha、尚未實機驗證）**：在 schema 2 的積木實例上加 15 個互動編輯指令（CONTRACT 5–7，都吃 `date`＝today／yesterday／YYYY-MM-DD，可補寫昨天、凌晨換日）：`compose`（照 `＋ ＞ ＃` 格式與關鍵字規則把原文切段、放進今天這一篇；純規則、不呼叫模型；`pending=yes` 標成等 AI 整理）、`answer_set`、`rewrite`（AI 整理一塊、標「AI 整理」、作者原本的留在 `original`、原文不動）、`text_replace`（block／entry／source；超過 5 處拒絕、`dry` 試算）、`undo`（最近 20 次寫入、可連按）、`block_add`／`block_rm`（DANGER）／`block_move`／`block_repeat`、`color_set`／`emoji_set`／`theme_set`／`layout_set`、`show_source`、`preview`（畫面專用）。編號定址（①②③…⑳、`(21)`、`積木id#第幾個`、`closing`、`②的第二行`）、每次改動後重列編號、人名聽錯自動更正（原文不換）、危險程度寫死在指令上（`block_rm` 等為 DANGER，由 SYNOX 送確認卡）。新引擎層：`engine/segment.py`（純切段）＋`engine/book.py` 的實例增刪搬移／定址／undo／擺放。render／選單逐位元組 parity 與既有行為測試一字未改；新測試 `tests/test_diary_edit.py`。畫面（web.app）的動作／讀還沒掛（留給 2C/3B/3C/3D）。
- **`diary`（0.1.0-alpha）：主檔換成「一天一篇、積木實例」的 schema 2，第一次打開時遷移（Phase 2A live，仍是 alpha、尚未實機驗證）**：
  主檔的日記從「一天、一個題組一篇、扁平答案」（schema 1）換成**一天一篇、裡面是排好順序的積木實例**（CONTRACT 2.3）。
  一天就是一篇，分多次、用不同組合寫都組裝進今天這一篇；舊寫法（`put` 給題組＋舊題目 id）照凍結對照表 `v1.json` 定址到對的積木。
  **第一次打開就遷移**（§4.1）：先整本備份（手動等級、名字帶 `before-blocks`）再轉，備份寫不進去就不轉、維持 schema 1；只轉一次（schema 2 就跳過）；
  確定性、可逆（靠那份備份）。同一天的好幾篇併成一篇（§4.4，什麼都不丟：其他篇的結語變 `note`、舊編號進 `entry_alias`）；題組已刪或形狀不對的降成純文字（§4.5）。
  既有指令改吃實例、行為不變：`put`／`put_ai`／`overwrite`（合併邏輯經「扁平 view ↔ 積木」轉接重用）、`show`／`list`／`export`／`image_prompt`（畫圖走 `entry_to_document`）、
  `switch`（照新組合排、原本的積木留著、換回去就出現）、`history`／`restore`（歷史版本存整篇的 row；舊格式版本還原時才轉）、`tidy`、`backup_restore`（還原舊格式備份後馬上再轉）、`export_all`／`import`（匯出入實例；匯入舊格式照 §4 轉）。
  日期可指定、可補寫過去（`put`／`jot` 的 `date` 收 today／yesterday／YYYY-MM-DD，照 `day_start_hour` 換日）；細緻的日期挑選 UI 指令留給 3A。
  **render／選單逐位元組 parity 一字未改**（`test_renders_match_the_original`、`test_suggest_and_categories…`、`test_original_templates…` 原封不動）；
  只改了寫入行為測試（`test_diary.py` 的扁平／一天多篇斷言、`test_diary_parity.py` 的 write 測試、`test_tidy` 的空篇建構）成一天一篇的模型。遷移與來回安全網：`tests/test_diary_migrate_open.py`、`scripts/diary_migrate_check.py`（改成積木模型）。**還沒做**（3A）：`compose`、`block_add`／`rm`／`move`／`repeat`、`answer_set`、`text_replace`、`rewrite`、`undo`、`color_set`、`emoji_set`、`show_source`、編號定址。
- **`diary`（0.1.0-alpha）：改寫給 AI 的手冊成情境式，並加上 `pack.json` 的 `agent` 區塊**：`SKILL.md` 改成一頁情境總表（常用 12 工具、`＋ ＞ ＃` 輸入格式、折進 10 條鐵則、隱私），細節拆成 `skills/` 九章（write／edit／danger／blocks／fill／source／output／dates／legacy，照 CONTRACT 第 10 節）；`agent` 區塊（`index`／`triggers`／`topics`／`provides`）讓 SYNOX 只在對話談到日記時載入。指令名一律對 CONTRACT 第 7 節，未實作的新指令由 Phase 2／3 補。
- **`diary`（0.1.0-alpha）：加上共用詞彙表（`content/vocab.json`、`engine/vocab.py`）與 `vocab`／`vocab_add`／`vocab_rm` 指令**（Phase 2 基礎建設；仍是 alpha、尚未實機驗證；版本是否要升由發佈時一併決定）：
  從內建 41 個題組挖出大家共用的字——17 個步驟（跟 `FLOW_TOKENS` 同一份，各帶預設積木）、4 個反思層級、8 組共用選項組（含 `yes_no`，各有穩定 id）、51 個心情、62 個標籤、內建六色墨水、題組用到的圖示，外加一個初始為空、使用者可加的 `people`。
  `engine/vocab.py` 純標準函式庫（載入、驗證、合併、`{"set": id}` 的檢查與解析機制），不碰檔案、不碰保管箱；使用者自己加／藏的存在 `diary.setup` 的 `vocab`（經 Book）。積木（Phase 2 的 2A）會把選項接成 `{"set": …}` 再照這份檢查。不動既有題組內容與輸出（逐字 parity 不變）。
- **`diary`（0.1.0-alpha）：積木／組合／實例的資料模型、內建內容、遷移邏輯（Phase 2A，仍是 alpha、尚未實機驗證）**：
  把寫死在 41 個題組裡的 135 個段落拆成 **127 個積木**（117 一對一、18 併成 7、外加 `note`／`quote`／`kept` 三個通用），題組改寫成 **41 個組合**（新格式：積木清單＋每用一次的覆寫＋整篇設定；選單、分類、`suggest` 原樣不變），凍結對照表 `content/migrate/v1.json` 記每個段落→積木、題目 id 改名、選項 id 對照（涵蓋 135 段落／379 題，一題不漏）。共用選項接成 `{"set": …}` 引用 2B 的詞彙表（33 題、8 組）。
  `engine/blocks.py`：積木／組合的載入、驗證（`{"set": id}` 走 2B 的 vocab hooks）、**展開回舊題組形狀**（`Content.templates()` 透明展開，所以 `build_document`／版型／卡片／`suggest` 完全不用改），以及 `entry_to_document`——**畫圖直接吃實例清單**。`engine/convert.py`：舊日記（schema 1，一天多篇、扁平答案）→ 新模型（一天一篇、積木實例）的確定性轉換（§4.3）、同一天多篇併成一篇（§4.4）、題組已刪／形狀不對降成純文字（§4.5）。
  **逐位元組 parity**：內建 41 組合展開後的輸出與 0.1.0 逐位元組相同（`tests/test_diary_parity.py` 期望值一字未改）；另證實例畫法（`entry_to_document`）與扁平畫法 4 版型 × 多紙色逐位元組相同（`tests/test_diary_blocks.py`）。產生器 `scripts/gen_diary_blocks.py`（不發佈）從快照自動產生積木／組合／對照表並自我驗證。**尚未接上**：主檔存成實例（schema 2）、第一次打開時遷移、既有指令改吃實例（等擁有者點頭改寫 write-behavior 測試後再做）。
- **`diary`（0.1.0-alpha）：積木庫指令 `blocks`（讀）／`block_save`／`block_delete`（DANGER）／`block_restore`（Phase 2A live，仍是 alpha）**：
  只碰 `diary.setup` 的 `blocks`／`hidden_blocks`，不碰日記主檔、不動一天一篇模型，所以 `test_diary.py`／`test_diary_parity.py` 的期望值一字未改。
  `blocks` 列出內建＋自己做的積木（可照 step／tag／關鍵字／只看自己做的篩，給 id＝看那一塊每一題）；`block_save` 存一塊自己的積木（整塊 JSON，`{"set": id}` 走 vocab 檢查），或 `from=` 複製一塊（內建的也行）成自己的；`block_delete` 刪自己的積木（內建的＝藏起來；還有日記或組合在用要 `force=yes`）；`block_restore` 把內建積木放回或還原成內建版本。建在 2A 的 `engine/blocks` 驗證原語上，供後續與 3A 的積木編輯指令使用。
- **`diary`（0.1.0-alpha）：加上日記畫面（`web.app`）的外殼**（仍是 alpha、尚未實機驗證；版本是否要升由發佈時一併決定）：三個大分頁（隨手寫／編輯／積木與設定）的骨架、
  深連結路由（`#jot`、`#editor`、`#blocks/…`）、設計稿 `docs/design/diary-ui/tokens.md` 的樣式變數；入口頁第一個 script 是共用元件 `/_synox/kit.js`。
  `web.app` 只宣告現在就有的指令（讀：`meta`、`settings`、`list`、`templates`…；動作：`title`、`switch`），新的 22 個指令是 Phase 2／3。
  畫面的讀與動作掛在新的 `bridge/appwire.py`（`pack.py` 一行呼叫）。分頁內容是佔位，Phase 2／3 再做。
- **發佈 `v0.3.1`（`VERSION` 0.3.0 → 0.3.1）與 `scripts/sign_dist.py`**：簽 `dist/` 裡每個 `.synoxpack`（`synox-sdk sign`，別名＝簽過那一份的複本）、
  每個都 `verify` 要是 official，再用**簽過的檔**重算 `index.json` 每筆 `sha256`／`size`、`SHA256SUMS`、`tools-<VERSION>.zip`／`tools.zip`，最後做一致性檢查；
  全有或全無（先在暫存資料夾做、全過才換進 `dist/`）；密語只從 `SYNOX_PACK_KEY_PASSWORD` 拿。`--check` 上傳前再驗一次。發佈順序見 `docs/RELEASING.md`。
  入口頁、每個工具頁、衣櫃頁、README 的下載連結改指 v0.3.1（衣櫃頁的「GitHub Release vX」字樣也由 `links.py` 跟著換了）。
- **`guitar` 0.2.0-alpha.1 → 0.3.0-alpha.1（和弦圖；仍是 alpha、尚未實機驗證；要 SYNOX SDK 0.2.5 以上，`requires.sdk` `>=0.2.5,<0.3`、`requires.synox` `>=0.2.1`）**：
  **先給圖**：`/chord` 預設回和弦圖（圖片，經 `kit.send_image`）＋名稱＋一行按法；每根手指、組成音、提醒改成按「📖 說明」、最後加 `說明`、或 `/chord_info`。
  一個和弦可以用 `‹ 上一個`／`下一個 ›` 在同一則訊息裡翻其他按法（`kit.edit_image`；Telegram 改送新的一張）；好幾個（`D/F# Bb F Gm Cm`）排成同一張圖、每個有「換按法」。
  經 AI 呼叫的一律不出按鈕（預設按法的圖＋文字）。圖是自己畫的 SVG＋PNG（不靠外部套件，同一個和弦每次一模一樣；SVG 過得了 SYNOX 的白名單）。
  新指令：`/chord_info`、`/chord_alt`、`/chord_easy`（最好按的按法）、`/chord_tones`（組成音與音程、每條弦的音）、`/chord_all`（一個根音的常用和弦）、
  `/chord_basic`（入門 8 個）、`/chord_change`（換和弦每根手指怎麼動）、`/chord_strum`（節奏刷法）、`/chord_prog`（調的常見進行＋圖）。
  分散和弦 TAB 放等寬區塊（純文字時包 ```），說明一行一個記號，弦標 `e(1)`…`E(6)`。

### Fixed
- **`guitar` 0.3.0-alpha.1**：`/chord_arp F major 7` 以前回 F 大三和弦——拼出來的名稱（`F major 7`、`Fmajor7`、`FM7`、`Fmaj 7`、`Δ7`、minor／min、dominant、
  diminished、augmented、suspended、全形字、`♯`／`♭`／`＃`）都認得了；看不懂的會說哪個字看不懂、列出相近的名字，不再默默改成別的和弦。
  資料對照「吉他和弦全書」：補簡易 Bm `x x 0 4 3 2`、一指 G `x x 0 0 0 3`（都標「低音 D」）；簡易 B／Bb／Cm 的提醒寫明最低音不是根音；
  A 型 add9／madd9（要跨 5 格）拿掉；A 型 dim7 改成常見的 `x 3 4 2 4 x`（2-3-1-4）、m7b5 1-3-2-4；自動排的手指照格數給（差 3 格用小指），
  滑到第 0 格的手型不再把橫按的手指放在空弦上，還是要撐開 4 格的會標「要撐開」。
- **衣櫃 `costume-l-blocks`（格格）1.0.0 → 1.0.1**：開場吉祥物底下那排綠色小格（載入條）跑到畫面最左邊、看起來沒走完。品牌頁用
  `translateX(-50%)` 把它置中（自己寬度的一半）；搬進 SVG 之後百分比改成照整張畫面算（480 的一半），整條被推到最左邊。改成實際的半寬
  `-28.5px`，回到吉祥物正下方。時間也調整：原本第 6 格 0.9s 才亮、0.95s 整條就收掉，滿格只露約 40ms；現在每格提早 120ms 開始，
  0.78s 走滿、吉祥物 0.85s 長完，滿格留到字標開始掉下來（1.04s）才收。其他外觀不動。`build_costumes.py` 的 `CSS_FIXUPS` 多一組 L；
  `check` 多擋「SVG 裡用百分比 translate 定位」這種寫法。
- **衣櫃的 `.synoxpack` 在哪台電腦打都一樣**：zip 裡「哪個系統做的」原本照執行的電腦寫（Windows＝0、Linux＝3），同樣的內容在 Windows
  打出來的 sha256 跟發佈頁上（Linux 打的）不一樣。固定寫 Unix 之後，沒改內容的 23 套在本機打出來跟發佈頁上的 1.0.0 一模一樣，
  只有真的有改的 E、L、W 不一樣。（工具的 `.synoxpack` 是 SYNOX 的 `zip_pack` 打的，不在這次範圍。）
- **衣櫃 `costume-e-cursor` 1.0.0 → 1.0.1、`costume-w-pixel` 1.0.0 → 1.0.1**：E 的開場打完字少了最後的「X」。原因是「時間到才出現」寫成
  `1ms steps(1) 延遲 both`：第 5 個字的延遲是 `calc(.35s + 4 * .17s)`，播完時進度算成 0.99999999999989 而不是 1，`steps(1)` 往下取整成 0，
  X 就一直停在透明（瀏覽器實測）。改成整段藏起來、時間＝要等多久、fill `none`，播完就是字原本的樣子。W 開機畫面的三行字是同一種寫法（目前沒出事），一起改。
  `build_costumes.py` 加 `CSS_FIXUPS`（extract 之後照表換，重跑不會退回去）與 `VERSIONS`；`check` 多擋「幾 ms 的 steps() 又停在終點」這種寫法。
- **衣櫃公開頁（`docs/site/wardrobe.html`）的開場與「↻ 重播開場」**：產生頁面時把規則限定在卡片裡的那一步，會把 G–Z 自己的規則
  `[data-slot][data-slot] …` 兩個 `[data-slot]` 都換掉，變成一條都對不到——G–Z 的開場在公開頁上根本沒播（W 的開機字一直蓋在字標上），
  按重播當然沒反應。改成只換第一個。重播改成「先把那個開場的動畫全關、讓瀏覽器算一次、再放回去」（不靠 `cloneNode`）；
  播到該結束的時間還沒播完（分頁在背景、瀏覽器沒在畫）就直接跳到終點；系統開了「減少動態效果」就不播、畫面是終態。
  `tests/test_wardrobe.py` 守這幾點（只改公開頁，`.synoxpack` 不受影響）。
- **`money` 0.3.0 → 0.3.1**（SYNOX 獨立安全審查第 1 輪）：金額欄位改用 SYNOX 的 `kit.amount`（大於 0、最多兩位小數、不超過十億；預算與上限另外收 0＝拿掉）；`nan`、`inf` 這類不是一般數字的值一律擋下（以前會讓記一筆出錯、讓預算存成 NaN 之後每筆都壞）。
- **`calendar` 0.1.2**（ADR-0006 T5、P1）：`/cal_ics` 的檔名改成每次不同（`export-<時間>-<亂數>.ics`），同一個人同時匯出兩次
  不會互相蓋、互相刪；匯出前先清掉這個人資料夾裡留下的舊匯出檔（舊版的 `export.ics`、10 分鐘以前的）。
- **`google-calendar` 0.1.1 → 0.1.2**（ADR-0006 C1、P5）：`/gcal_setup`、`/gcal_code`、`/gcal_token` 打的 client secret、授權碼、
  refresh token 原本整串印在 `[ROUTE]` log（兩種模式都中）；`install` 改成對這三個叫 `kit.redact_in_logs`。
  `/gcal_status` 改成 `ai=False`（跟另外三個外部工具一樣，SKILL 改成請使用者自己打）。測試加一條 S6（log 裡沒有那些值）。
- **網頁面板改成 SYNOX 現在的網址寫法：`todo`、`calendar`、`bullet` 0.1.2 → 0.1.3-alpha.1，`money` 0.5.0-alpha.1 → 0.5.0-alpha.2，`guitar` 0.2.0-alpha.1 → 0.2.0-alpha.2**（**alpha，尚未實機驗證**）：SYNOX 從 ADR 0028 §5 起把工具的 `panel.html` 隔開（`<iframe sandbox="allow-scripts">`，面板沒有 cookie），舊的 `fetch("/api/packs/<name>/<route>", {credentials: …})` 從面板打會 401，5 個面板都讀不到資料。改成相對網址 `fetch("api/<route>")`（每個面板只改這一行）。`tests/test_gates.py` 的 M5（`panel_problems`）反過來：只收相對網址，抓 `/api/packs/`、`credentials`、`fetch` 的第二個參數、`document.cookie`、`window.open` 這類隔開之後本來就做不到的；`tests/test_synox_integration.py` 用真的 SYNOX 走一次「拿票 → 開面板 → 相對網址讀得到 JSON、舊網址讀不到」。HANDOFF.md 多一節 3.6（面板的寫法與範例），拿掉「新工具先不要做面板」。

### Added
- **私人工具（`"publish": false`）**：pack.json 寫 `"publish": false` 的工具只在自己電腦打包（`scripts/build.py <名字>` → `dist/private/`），
  不進 `index.json`、`tools.zip`、`SHA256SUMS`、下載連結、公開頁，`catalog.json` 也不能列它；工具庫的公開規矩（`tests/test_gates.py` 等）
  只管公開的工具，私人工具由自己的測試管。寫錯型別（`"no"`、`0`）一律當私人並報錯。說明在 docs/CONTRIBUTING-TOOLS.md「私人工具」，
  測試 `tests/test_private_packs.py`。
- **`video-notes` 0.1.0-alpha.1（新工具，🔧 test，尚未實機驗證）**：`/v2n <網址>` 把影片交給使用者電腦上另外裝好的 Video Notes
  （它的命令列 `--json`）做筆記；`/v2n_status`、`/v2n_get`、`/v2n_list`、`/v2n_combine`（AI 叫的一律先送確認卡）、`/v2n_cancel`、
  `/v2n_check`、`/v2n_setup`（只有本人）；附工具畫面。不附 Whisper／yt-dlp／AI 套件；只給擁有者；宣告 `subprocess`、`filesystem:any`。
  工作結果只存保管箱，執行中的輸出讀完就刪。建議群組「影片筆記」。只對假的 Video Notes 測過（`tests/test_video_notes.py`）。
- **`usb-keys` 0.1.0-alpha.1（新工具，`stage` alpha；**尚未實機驗證**，只用假隨身碟測過）**：把很多支隨身碟登記成鑰匙、選一把鎖訊息或檔案。
  加密與驗證隨身碟全部交給 usbtether 0.3.0（`requires.pip` 釘版本＋sha256；
  SYNOX 不替 kind=python 的工具裝套件，README 寫怎麼自己裝；沒裝時每個指令都說怎麼裝，不會壞）。AI 只能 `/usb_keys`、`/usb_drives`、
  `/usb_lock`、`/usb_unlock_check`；解開、登記、重新登記、撤銷、密碼上鎖、資料夾設定都是 `ai=False`＋`callers: human`。
  密碼只收工具畫面（`web.app`）來的，聊天裡打的一律拒、那幾個指令不進 log；撤銷／重新登記要再打一次名字或「覆蓋」，而且一定要先用手機驗證器解鎖（`stepup`），畫面另有危險確認。
  解開的訊息只在工具畫面上顯示；聊天裡的 `/usb_unlock` 只解開檔案、只回「資料夾編號/檔名」。
  檔案只限擁有者設定的資料夾、不刪原檔、不覆蓋已有的檔。聊天裡打的指令丟 `app.tasks`（讀隨身碟要 2 秒左右）。
  `tests/test_usb_keys.py`（usbtether 的 `InMemoryProbe`＋暫存資料夾；沒裝 usbtether 時那幾條跳過）；`catalog.json` 多一個建議群組「USB 鑰匙」。
- **`projects` 0.1.0-alpha.1（新工具，`stage` alpha；**尚未實機驗證**，試過之後才發 0.1.0）**：專案追蹤——每個專案「停在哪、為什麼停、回來先做什麼」。
  從一個本機使用的個人管家的專案管理搬來並通用化（不帶任何個人資料）。指令 `/proj`、`/proj_list`、`/proj_show`、`/proj_update`、`/proj_pause`、`/proj_resume`、
  `/proj_scan`、`/proj_rm`（危險，先進回收區、`/proj_restore` 可復原）、`/proj_reorder`、`/proj_reason_add`、`/proj_reason_retire`；另附完整網頁畫面（清單、依狀態與原因篩選、
  🧊 冷掉的（程式掃資料夾量的）、🔖 說好回來看的、一鍵暫停／回來、自訂暫停原因、編輯）。資料存保管箱（每人一份）。
  會**只讀**使用者自己填的資料夾（修改時間、`.git/logs/HEAD` 最後一行的時間；不呼叫 git），所以宣告 `filesystem:any`、`access: owner`。
  沒搬：用檔案總管／VS Code／終端機開專案（要開別的程式）、`${VAR}` 路徑變數、資料夾挑選視窗、批次修搬家路徑、方向（人生目標）欄位與週檢的串接。
  完全獨立；跨工具的連結 SYNOX 目前沒有選用機制，只留一個出口 `due_back`（`provides: projects.due_back`）。`tests/test_projects.py`；`tests/test_gates.py` 多認 `OWNER_LOCAL`。
- **`habits` 0.1.0-alpha.1（新，alpha，尚未實機驗證）**：里程碑與習慣，移植自較早的一套個人工具。習慣（每天、每週、每月、每 N 天、一期幾次、一期幾分鐘；打卡、跳過、加碼、暫停、這期夠了、釘選、承諾期三道確認）與有期限的旅程（錯過插一格休息、後面順延；心情與筆記）；附完整網頁畫面，資料存保管箱。跟其他工具的連動只留空的掛鉤（`engine/links.py`），沒裝別的工具也完整可用。
- **`calendar` 0.1.2 → 0.2.0-alpha.1**（**alpha，尚未實機驗證**）：行事曆擴充，從一個本機使用多年的行事曆程式通用化而來（只留通用的部分：沒有提醒排程、伴侶班表、放假日曆、習慣／旅程／專案）。
  行程有開始與結束、可以跨日、每週重複（只動某一次＝拆出一筆）、撞時間會報告（可說「兩個都留」）、狀態（完成了／這次沒做／取消了）；唯讀的月曆總覽；
  簡化的今日清單（卡片、重要程度、沒做完的過了午夜順延到今天）與「今天最重要的一件事」；新指令 `/cal_edit`、`/cal_status`、`/cal_keep`、`/cal_clash`、`/cal_month`、
  `/cal_task`、`/cal_tasks`、`/cal_done`、`/cal_task_edit`、`/cal_task_rm`、`/cal_focus`；`.ics` 匯出多了重複規則。
  **附完整網頁畫面**（`web.app`：月曆、這一天、接下來；`python.package`，要有支援多檔工具與工具服務的 SYNOX）。**0.1.2 的資料自動升級**（編號不變，下一次寫入才存成新格式）。
  月曆上顯示別的工具的項目只留一個空的掛勾（`pack.link_sources`），沒有來源也不會出錯。
- **`calendar` 面板修正（同版）**：舊面板顯示「讀不到（Failed to fetch）」——它用 `fetch("/api/packs/calendar/today", {credentials: …})`，
  但 SYNOX 的面板在沒有 `allow-same-origin` 的隔開 iframe 裡跑（沒有 cookie、碰不到 `/api/`），只准相對網址；改成 `fetch("api/today")`，面板也多了今天的清單。
- **`index.json` 與公開頁帶作者標的警告（pack.json 的 `warnings`，SYNOX ADR 0041）**：`build.py` 把整理過的警告抄進 `index.json` 那一筆
  （`line` 後面；規則跟 SYNOX 的 `packwarn` 一樣，`scripts/pack_warnings.py`），SYNOX 工具庫清單在安裝前就看得到；清單上的只是預告，
  安裝時仍由簽過的 pack.json 重新檢查、逐條確認。寫壞的不讓打包失敗，換成 `malformed_warning` 並印「⚠️ 注意」。入口頁卡片與產生的工具頁
  用紅框顯示；帶警告的工具標題、徽章不准有「官方」。沒寫 `warnings` 的工具，`index.json` 與頁面一字不差。
  真機驗證清單：`docs/testing/wardrobe-and-index-checklist.md`（衣櫃頁開場、重播、下載；工具庫列表的警告；全部勾完才算過關）。
- **衣櫃的顏色變數清單 [`docs/costume-token-usage.md`](docs/costume-token-usage.md)**（`python scripts/build_costumes.py tokens --write`；`--json` 給程式讀）：
  每一套 theme.css 與 slot SVG 用到哪些 `var(--…)`（核心 token、吉祥物 token、進階 token、自己在 `:root` 宣告的 `--th-`、規則裡的區域變數），
  哪裡不經變數寫死顏色（吉祥物與 App 圖示的刻意配色另外標出）。給 SYNOX 核心做「套用前缺漏檢查」用；26 套都沒有用到核心沒有的變數。
  測試守住：清單是最新的、每一套只用核心或自己提供的變數、抄的 token 名字跟 SYNOX 的合約一樣。
- **`workspace` 0.1.0-alpha.1（新工具，`stage` alpha，**alpha（尚未實機驗證）**）**（[ADR-0009](docs/adr/0009-workspace-tool.md) v0）：
  讓 SYNOX 在你指定的**一個工作區資料夾**裡看資料夾（`/ws`）、讀文字檔（`/ws_read`）、樹狀圖（`/ws_tree`）、用名字找（`/ws_find`），
  以及用內建範本建新專案（`/ws_new empty|python-cli <名字>`：先送一張列出完整檔案清單的確認卡，按了才建）、建資料夾（`/ws_mkdir`）。
  **固定菜單、不執行任何程式**：不開別的程式、不動態執行、不連網；使用者給的路徑只經 `resolve()` 一個入口
  （擋 `..`、絕對路徑、磁碟機代號、`:`、`%`、`~`、全形與長得像的斜線和點、控制字元、保留名稱、結尾空白或點、`-` 開頭，路上有連結一律拒，
  解開後再確認還在工作區、名字沒被換成別名），再比對禁區（`.git`、`.ssh`、`.env`、金鑰、`AppData`、瀏覽器資料…）。
  只建新東西（不覆蓋、不刪、不改），不建可執行的副檔名；`root`／`new`／`mkdir` 只給本人（`callers`、`kit.require_human()`、`ai=False`）；
  `access: owner`、`capabilities: ["filesystem:any"]`（安裝報告會標紅，這是對的）。每個改動記一行稽核（不記內容）。
  `tests/test_workspace.py`：ADR 第 4 節攻擊清單逐項（被拒、tmp 底下一個位元組都沒變）、先建 junction 再寫入、確認卡發出後才換成 junction、
  工作區本身被換成 junction、硬連結、原始碼掃描；`test_gates`（`ALLOWED_CAPS`、`OWNER_LOCAL`、`SCAN_SEES`）、`test_build`（`SMOKE`）、
  `test_access`（擁有者專用＋真的 SYNOX 裡 AI 叫不到寫入指令）一起補上；`catalog.json` 多一個「電腦工作區」群組。
- **`money` 0.4.0-alpha.1 → 0.5.0-alpha.1**（**alpha，尚未實機驗證**；[ADR-0008](docs/adr/0008-money-statements-and-review-writer.md)）：補上原本那套記帳程式還沒搬的功能。
  **對帳單匯入** `/money_import_statement`（成交明細、期貨選擇權日報表、已實現損益；網頁存的 html 或 CSV）：照寫的數字記、全部核對、重匯不會多；
  格式全部寫在「格式描述檔」（JSON），程式只是通用的讀取器＋三個 adapter，內建幾份範例描述檔（不帶任何券商名），使用者可以在自己的 `formats/` 放自己的；
  `/money_formats` 列出能用的與壞掉的。**寫檢討的 AI** 改成注入的提供者介面：`/money_review_run` 請接上的 AI 寫，
  SYNOX 現在沒有給工具用的 AI 入口，所以預設回 `llm_unavailable`、什麼都不寫（AI 助理照舊用 `report` → `review_save`）。
  不搬：兩個只適合一份私人試算表版面、又要第三方 xlsx 套件的匯入（通用的 CSV 匯入本來就有）。`requires.pip` 仍是空的。
- **`guitar` 0.1.0-alpha.1 → 0.2.0-alpha.1（小節譜；仍是 alpha、尚未實機驗證）**：新指令 `/chord_chart`，把和弦進行排成一格一小節的譜（每行 4 小節，可改）：認得 `| C | G D/F# | Am | F |`、`C G Am F`（一個和弦一小節）、`C / / / G / / /`（照拍子）、`Am . . G`／`Am:3`（拍數）、`[主歌]`／`前奏：`、`%`、`N.C.`、`(x2)`、`|: :|`、Key／Capo／4/4／♩ 資訊行、和弦在上歌詞在下（歌詞照欄位分到小節）、`[C]` 夾在歌詞裡；也收 AI 看譜的照片填的小節譜 JSON（格式見 README，含照片上和弦位置 `image.marks`）。第一行可以先寫移法（`+2`、`G→A`），不貼＝用上次的譜。最後一份小節譜存在保管箱（每人一份），`GET /data` 多一個 `chart`。面板多一個「小節譜」分頁（格子、和弦圖、移調、Capo、每行幾小節、複製、列印、選照片把和弦標在照片上；照片只在頁面記憶體裡）。另有獨立樣板 `docs/guitar/chart_template.html`（不連網，換掉 `chart-data` 那段 JSON 就是一份新譜；`scripts/guitar_template.py` 從 panel.html 同步）。
  聊天指令會把換行併成空白（整份譜變一行），所以移法和譜在同一行也認得（`到 Eb {…}`、`G 到 A …`）；一行的譜改成「像和弦的字都移」並在回覆說明，要保留排版用面板。
- **`guitar` 0.1.0-alpha.1（新工具，`stage` alpha；**尚未實機驗證**，試過之後才發 0.1.0）**：把「吉他和弦全書」做成工具。`/chord`（查按法，一次可以好幾個）、`/chord_tp`（貼一份譜直接移調：`+2`、`-3`、`G→A`、`到 A`；和弦行與 `[C]` 夾在歌詞裡都認得，移調後和弦盡量留在原本那一欄；升降記號照新調寫；不貼譜＝用上次那份）、`/chord_capo`（夾幾格、用哪組手型最好彈）、`/chord_arp`（分散和弦 TAB）、`/chord_key`（一個調的和弦與常見進行）。網頁面板 `panel.html`（即時移調、capo 選擇、和弦圖、查和弦、分散和弦），資料走 `GET /api/packs/guitar/data`。只存最後一次貼的譜（保管箱、每人一份）；不連網、不碰檔案。`tests/test_guitar.py` 逐弦檢查每個按法的組成音；`catalog.json` 多一個建議群組「音樂」。
- **`google-sheets` 0.1.0-alpha.1（新工具，`stage` alpha；**尚未實機驗證**，試過之後才發 0.1.0）**：Google 試算表**只加列**（[ADR-0005](docs/adr/0005-google-sheets-append-only.md)）。`/gsheet_new`、`/gsheet_list`、`/gsheet_use`、`/gsheet_read`、`/gsheet`（預覽）、`/gsheet_void`（加一列作廢標記）、`/gsheet_ok`（本人打確認碼才寫，AI 不行）；裝置碼登入、權限只有 `drive.file`、`values.append` 用 RAW＋INSERT_ROWS、每列有 id 不會重複寫。只對假的 Google 測過（`tests/test_gsheet.py`），還沒在真帳號上試。共用的 Google 登入程式放 `packs/_shared/googleauth.py`（`scripts/sync_shared.py` 也管它）；`catalog.json` 的「接外面的服務」多這一個。
- **`money` 0.3.1 → 0.4.0-alpha.1**（**alpha，尚未實機驗證**：只在自動測試裡跑過，還沒在真的 SYNOX／Telegram 上試過；試過之後才發 0.4.0。記帳整個重做，[ADR-0004](docs/adr/0004-money-remake.md)；`stage` 仍是 alpha）：從一個本機使用多年的記帳程式通用化而來，
  去掉所有個人資料與寫死的設定。六個分頁（總覽、明細、規劃、設定、檢討、撲滿）、固定項目、每一格預算與滾存、信用卡與分期、負債、借貸、
  餘額核對、水電帳單、收據附檔、每週與每月檢討（由 SYNOX 的 AI 讀 `report` 後照手冊寫、`review_save` 存回）、第一次使用的三步引導、CSV 匯出匯入。
  撲滿（投資、倉、跟基準比）只在開了投資的帳本顯示；不含券商對帳單匯入；目前只支援整數幣別。
  幣別、小數位數、時區、起算日、類別與帳戶都可自訂。工具改成多個檔（`python.package`，要有支援多檔工具的 SYNOX），
  帳本是每人一個 SQLite 檔（**沒有加密**，README 照實寫；日後加密只動 `bridge/session.py`）。
  舊指令照樣能打；從 0.3.x 升級時第一次打開會把舊資料轉進新帳本（一批寫入、可撤銷，原本那份另存不刪）。升級報告會出現「執行方式改了」紅字。
- **`diary` 0.1.0-alpha.1（新工具，`stage` alpha；**尚未實機驗證**，試過之後才發 0.1.0）**：維護者自己的每日日記程式 1:1 搬成 SYNOX 工具：題組（原本 21 個＋新設計 20 個，
  其中 12 個內建但預設不出現）、分類與挑題組的規則、寫入的合併規則（AI 整理一律標明、附原文）、歷史版本、垃圾桶、整本備份、
  匯出匯入（格式名稱 `synox.diary.export`，其他跟原本的「匯出全部」一樣；原本程式匯出的舊檔照樣匯得進來）、四種版型的 HTML 與日記本卡片 SVG。資料在保管箱、伺服器版每人一份。
  `tests/test_diary_parity.py` 拿原本程式錄下的輸出逐字比對（`scripts/dump_diary_parity.py` 產生 `tests/fixtures/diary_parity.json`）。
  `tests/test_gates.py` 多一條 diary 的規矩（可以用的標準函式庫、只在三個地方開檔）；`catalog.json` 多一個建議群組「日記」。
- **入口頁改成產生的**：`scripts/build_site.py`（`build.py` 全部打包時也跑；`--check`、`--list-republish [--since <git 版本>]`）從每個工具的
  `pack.json`（＋選填的 `site` 區塊、`docs/site-tools.json`）產生 `docs/site/index.html`，加一個 `packs/<名字>/` 就多一張卡片、不用改 HTML；
  沒有手寫說明頁的工具產生一頁簡單的（標「說明頁還沒寫」），手寫的 9 頁不動。樣板分開給設計改：`scripts/site_index_template.html`、
  `scripts/site_tool_template.html`（版面沒變；衣櫃按鈕改連線上衣櫃頁）。線上頁網址登記在 `docs/artifacts.json`。
  `index.json` 每個工具多 `line`（卡片上的一句話）。測試 `tests/test_build_site.py`（假的新工具會出現在入口頁與 index.json、連結對）。
- 文件：`docs/README.md`（索引）、`docs/CONTRIBUTING-TOOLS.md`（新增工具從頭到尾）、`docs/ARTIFACTS.md`（線上頁）；`docs/RELEASING.md` 最上面加流程圖與檢查清單。
- **`money` 0.2.0 → 0.3.0**（[ADR-0003](docs/adr/0003-tool-apps-and-money-app.md)；`stage` 仍是 alpha）：附完整的網頁畫面「記帳本」（SYNOX 的工具服務：
  總覽、帳目、類別、預算；畫面只走 SYNOX 的共用元件）；新指令 `/money_edit`（改一筆）；匯出 `entries_csv`（個人版、下載前提醒沒有加密；
  多人共用的 SYNOX 沒有匯出；加密匯出還沒做）。`pack.py` 拆成模組層的核心函式（指令與畫面同一份邏輯），舊指令的回覆一個字都沒變。
  `requires.sdk` → `>=0.2.3,<0.3`（要有工具服務的 SYNOX）。從 0.2.0 升級時 SYNOX 的升級報告會出現紅字「新加了完整的網頁畫面」、每個動作、「畫面多了匯出」——這是預期的。
  資料格式不變（`schema` 2），退回 0.2.0 讀得懂。
  畫面宣告 `"remote": true`：可以從手機用（SYNOX 的手機入口，ADR 0026；要擁有者另外打開；手機上不能刪、不能匯出）。
- `scripts/build.py`：`index.json` 每筆多 `"app": true/false`（目錄頁標「有完整畫面」）。
- 測試：`tests/test_money_app.py`（同一件事兩條路結果一樣、欄位訊息一樣、讀、匯出、伺服器版隔離）、`tests/test_apps_common.py`
  （每個有畫面的官方工具：畫面程式不自己連線、入口先載 SYNOX 的共用元件、說明不印畫面的網址）。
- **SYNOX 衣櫃**（`wardrobe`）：品牌提案的 26 個系列（A–Z）做成 26 套外觀 `costume-<字母>-<名字>` 1.0.0（kind=`theme`）：
  淺色／深色 token、吉祥物 4 種狀態、開場動畫、字標、App 圖示，只有 SVG＋CSS、不帶程式、不附字型。
  `scripts/build_costumes.py`（extract／check／pack／page）、`tests/test_costumes.py`（不帶程式的規則、7 個 slot、token、大小、雜湊）、
  公開頁 `docs/site/wardrobe.html`（從 `docs/site/index.html` 與 README 連過去）。
  `scripts/build.py` 沒指定工具名時一起打包、列進 `index.json`（`kind: "theme"`、`category: "衣櫃／外觀"`、`collections.wardrobe`）。
- **下載連結永遠是最新版**（[docs/RELEASING.md](docs/RELEASING.md)）：`scripts/links.py` 是網址的唯一來源（版本只看 `pack.json`／`VERSION`；
  `LINK_MODE` = `tag`（現在，v0.2.0 是 pre-release）或 `latest`（標成 Latest 之後））。`scripts/build.py` 全部打包時 dist/ 多了
  不帶版本的別名 `<name>.synoxpack`、`tools-<VERSION>.zip`／`tools.zip`、`SHA256SUMS`，打完自動改寫 README 與 `docs/site/*.html` 的連結。
  衣櫃頁改連發佈頁（不再連 repo 分支裡的 `docs/site/packs/`，那份拿掉了）。`tests/test_links.py` 擋過期連結。
- [ADR-0006](docs/adr/0006-personal-and-server-mode.md)（2026-11-13，提議中）：個人版與伺服器（多人）版——九個工具的審查結果、
  工具的「多人契約」、`pack.json`／`install`／面板的入口標準、接外面服務的工具在伺服器版維持只給擁有者的政策、測試要求與實作待辦。
  只有文件，沒有改任何工具（待辦裡最優先的是 google-calendar 的密鑰會進 `[ROUTE]` log）。README 加上指向它的說明。

### Changed
- **多人契約也套到 `money` 0.4.0 與 `diary`**（ADR-0006 合進來時補的）：M3、M4 改成看工具裡每個 `.py`（money 是多檔工具），個別准的模組層級呼叫列在 `tests/test_gates.py` 的 `M4_EXTRA_CALLS`，每條寫理由、用不到了測試會擋；`diary` 的四個字元表改成 `frozenset`、設定的預設值改由 `pref_defaults()` 每次回新的（原本 `dict(PREF_DEFAULTS)` 會讓大家共用同一個 `palette` list）；`money` 拿掉 `if hasattr(pack, "web_route")`；`tests/test_access.py` 每打一個指令先清掉陌生人當天的配額（money、diary 的指令超過 30 個），只准本人打的指令（`ai=False`）算看得到；`tests/test_isolation.py` 的 money 照 0.4.0 的帳本位置檢查（沒有加密，不檢查密文）。
- **宣告補齊**（ADR-0006 T1，C4、C5；不改行為，SYNOX 讀到的值跟原本的預設值一樣）：`calendar`、`todo`、`bullet` 0.1.1 → **0.1.2**
  明寫 `"surfaces": ["dm"]`、`"data": "user"`；`notes` 0.1.1 → **0.1.2** 明寫 `"capabilities": []`（`money` 0.4.0 本來就寫了 `["filesystem:own"]`）。
- **`todoist` 0.1.1 → 0.1.2**（ADR-0006 T1、C3）：`auth.fields` 改成物件（`{name, ask, secret}`，跟 notion 一樣），
  `python -m synox connect todoist` 從此能用（存在 `key="auth"`）；程式先認 connect 存的、再認 `/todoist_token` 存的（舊的 token 照樣能用），
  `/todoist_token` 存新的時清掉 connect 那份（最後設的算數），`/todoist_logout` 兩份都清。
- `scripts/build.py`：`access`、`surfaces`、`data`、`storage`、`capabilities` 沒明寫就不打包（ADR-0006 入口標準）；
  `tests/test_gates.py` 加 `test_declares_scope`，`ALLOWED_CAPS` 不再把「沒寫」當期待值。
- 測試（ADR-0006 T2；不改工具）：`tests/test_isolation.py` 改用真的 SYNOX，本機五個工具（多了 notes、money）跑伺服器版
  兩個成員＋擁有者（S1 讀的指令、S2 落地檔、S3 面板）與個人版（S5）；新的 `tests/test_access.py` 九個工具的權限（S4：
  個人版陌生人、伺服器版訪客、成員對 `access: owner`、`policy.decide(via=AI)`）；notion、apple-reminders、google-calendar
  各加一條 token 每人一份（S7）；calendar 加匯出檔不留東西（S8）。`tests/conftest.py` 的假 pack 伺服器版 `path()`／`path_of(None)`
  跟真的一樣丟 `PackPathError`（P7）。
- `tests/test_gates.py` 加多人契約的靜態檢查（ADR-0006 T3；不改工具）：M3 `chat_id` 不准當 `store.of`／`path_of`／`secret` 的參數或 dict 的鍵；
  M4 模組層級不准有空容器、會被改的表、共用物件、`global`、拿常數表淺拷貝（`X = None` 的測試掛勾暫列 todoist `HTTP`、
  google-calendar `transport`，T5 拿掉）；M5 `panel.html` 不准 `innerHTML`、`localStorage`、外部網址，`fetch` 只打自己宣告的
  `/api/packs/<名字>/<route>`。每個檢查都有一條「故意寫錯一定抓得到」的測試。
- 小修（ADR-0006 T5；不改資料格式。這一輪還沒發佈，T1／T4 已經升過版的工具不再另外升）：
  `todoist`、`google-calendar` 模組層級的 `HTTP`／`transport` 改成 `def new_session()`（跟 notion、apple-reminders 一樣；
  測試改成換函式，P6），`tests/test_gates.py` 的暫時白名單拿掉；`calendar`、`todo`、`bullet`、`money` 拿掉
  `if hasattr(pack, "web_route")`（`requires.synox >=0.2` 一定有，C9）。
- 文件（ADR-0006 T6）：本機五個工具的 README 寫明伺服器版每人一份、伺服器的管理者解得開、改模式不會自己搬舊資料；
  外部四個的 README 寫明伺服器版只有擁有者用得到（ADR-0006 第 4 節）。ADR-0006 的 T1～T6 標成已完成。
  `notion`、`apple-reminders` 只改了 README（會打包進 .synoxpack），版本 0.1.1 → **0.1.2**。

## [0.2.0] - 2026-11-13

### Added
- **`money` 0.1.1 → 0.2.0**（2026-11-13，[ADR-0002](docs/adr/0002-money-general-version.md)；`stage` 仍是 alpha、`requires.sdk` 不變）：
  資料第 2 版（`schema: 2`，每筆有編號、種類、日期；0.1.x 的資料讀的時候自己轉）；收入 `/money_in` 與轉帳 `/money_transfer`
  （存錢、投資、還款、繳卡費不算「這個月花了」、不吃預算）；自己的類別 `/money_cats`、`/money_cat_add`、`/money_cat_rm`；
  選配範本 `/money_template`（基本、帳單、存錢與投資、捐贈、收入；預設不載、載兩次不重複）；沒給或打的不是類別名時用關鍵字猜類別；
  `/money_undo`、`/money_rm`；`/money_list` 篩選；`/money_cap` 單一類別每月上限；付款方式標籤 `account=`、補記 `date=`。
  退回 0.1.1 資料不會壞，但收入與轉帳會被當成花費。
- 工具庫成立（2026-11-12，ADR-0001）：從 SYNOX 搬來 `money`、`notes`、`remind`，從 SYNOXPacks 搬來 `calendar`、`todo`、`bullet`
  （來源對照 [docs/sources.md](docs/sources.md)）。
- 六個工具都宣告 `requires.synox: ">=0.2"`、`requires.sdk: ">=0.2,<0.3"`，版本 0.1.0 → **0.1.1**。
- `scripts/build.py`：打包成 `dist/<name>-<version>.synoxpack`＋`dist/index.json`（雜湊、SDK 範圍、建議群組）；`catalog.json` 建議群組。
- 測試：六個工具的第 1、2 關、SDK 範圍、打包、空的 SYNOX 一個一個裝。
- 從 SYNOX 主程式的 `connectors/` 搬來 `notion`、`todoist`、`google-calendar`、`apple-reminders`（2026-11-12，維護者決定），
  連同測試；宣告 `requires.synox`／`requires.sdk`，版本 0.1.0 → **0.1.1**，`publisher` 改成 `SYNOX_Libs`。
  `catalog.json` 新建議組合 `connect`（接外面的服務）。SYNOX 主程式從此一個工具都不帶。
- **穩定度 `stage`**：9 個工具都標 `"stage": "alpha"`（維護者決定：所有工具先標為測試版本）；`scripts/build.py` 要求每個工具明寫、
  `index.json` 帶 `stage`；README「穩定度」寫各級的意思與升級條件。（同一輪還沒發佈，所以 `version` 不再另外升。）
- `scripts/public_check.py`：公開版檢查（本機路徑、使用者名稱、email、token、私人資料檔、測試用的真實 id），測試每次都跑。
  掃到並修掉 3 處本機路徑（ADR-0001、`docs/mcp-audit-2026-11.md`）。

### Changed
- `scripts/sync_shared.py`：`zhdate` 也同步到 `google-calendar`、`todoist`。
- README：寫明工具庫是「工具的統一管理處」、SYNOX 主程式本身沒有內建工具；要含 `stage` 的 SYNOX（`feat/connectors-to-libs` 之後）。

### Removed
- `remind` 下架（2026-11-12，維護者決定）：提醒回到 SYNOX 核心當系統指令（「⏰ 提醒（系統）」，`/remind_*` 不變、資料不用搬）。
  檔案搬到 [legacy/remind/](legacy/README.md)（含原本的測試）；`catalog.json` 的 `starter` 改成 `notes`、`todo`。

### Fixed
- `calendar` 0.1.1：`/cal_ics` 的暫存檔改寫在使用者自己的資料夾（原本寫在全部人共用的 `data/packs/calendar/`）。
