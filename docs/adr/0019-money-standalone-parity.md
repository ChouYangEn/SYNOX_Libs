# ADR-0019：記帳 0.6.0——單機版記帳本的功能全部搬進工具、盤點出來的 bug 不搬

- 狀態：**已實作**（記帳 0.6.0-alpha.1，alpha；只在自動測試的假資料上跑過，維持「暫停提供」）。
- 範圍：`packs/money`（0.5.0-alpha.5 → 0.6.0-alpha.1）。延伸 [ADR-0004](0004-money-remake.md)、[ADR-0008](0008-money-statements-and-review-writer.md)；
  **取代** ADR-0008 缺口表裡 `importer.py`、`stockimport.py` 兩列的「不搬」（改成：搬，但版面全在描述檔、不用第三方套件）。
- 細節（指令名、欄位、op）在 `packs/money/CONTRACT.md`；使用者看得到的差異在 `packs/money/README.md`「跟單機版不一樣的地方」。

## 背景

維護者本機的單機版記帳本（網站＋命令列＋Telegram 助理）在 0.5.0 之後又長了不少功能，也被盤點出 26 個 bug。
擁有者要這個工具成為記帳功能的**正本**：單機版有的都要有，bug 不准搬過來，每個 bug 要有先紅後綠的測試。

## 決定

1. **逐項對照、真的跑一次**：`tests/money/test_parity.py` 把單機版命令列的 141 個能力逐一對到工具的指令、畫面讀取或手冊，
   並在假帳本上真的跑；雲端同步標「不做」（見第 5 點）。新增的能力不開新分頁、不加畫面動作（40 個已滿），
   一律併進既有指令的 `op=`（`balance op=history|reserves`、`card_statement op=list|reconcile`、`review_due op=list`、
   `pbook op=move`、`piggy_set op=mark`、`ingest schema=`）；只給人打的唯讀指令另開（`quick`、`lunch`、`invest`、`piggy`）。
   給 AI 的工具數量不變。
2. **bug 修在工具裡、不照搬**（B01–B26）：每個都有測試（`tests/money/engine/test_bugfix_*.py` 等），修法會讓數字跟單機版不同的
   （信用卡繳款先進先出、.5 一律進位、滾存算到第一期…）寫進 README。刻意的用語變更（B12「這個月」→ 期別日期）在 commit 註明。
3. **整本帳搬家**：`book_export`／`book_import`（危險動作、只收本人、先試算、換之前封存）；`book_import` 認得單機版帳本，
   在暫存副本上轉換（系統類別代號、兩個用途代號、期計畫與改動紀錄裡的代號），轉換前後比對筆數、金額、餘額、每期計畫，
   任何一步不對就放棄、現在這本不動。
4. **xlsx 匯入不用第三方套件**：`engine/services/xlsxlite.py` 只用 `zipfile`＋`xml.etree` 讀格子裡的值（拒絕 DOCTYPE、
   限制檔案與解開後大小、格子數）；舊試算表（五段）與股票總帳是兩個 adapter，表名、欄名、標籤全在描述檔，
   內建的是假的範例版面。`tests/test_gates.py` 的白名單只准 `xlsxlite.py` 用 `zipfile`、`xml`。
5. **不連網、不同步，但留接縫**（擁有者決定）：`access` 維持 member、`requires.pip` 維持空的。帳本的開關、commit 之後、
   封存匯出、整本換掉都經 `engine/storage.py` 的 `BookStorage`（預設 `LocalSqliteStorage`），整本換掉時 `book_epoch` 加一；
   `engine/tables.py` 列出每張表的主鍵、身分、要不要同步、有沒有 audit（測試對照撤銷清單）。`book_epoch` 沒有加 migration：
   第一次換帳本時才寫進 meta（少一個 migration，既有帳本不用升級）。
6. **手冊補齊**：`skills/` 補 balance、bills、piggy、query、style、pitfalls 六個主題；排程寫成使用者自己打一次的 `/schedule_add`。

## 刻意不搬

- 單機版的網站（`api/`）、命令列（`cli/`）、重啟腳本：由 SYNOX 的指令與畫面取代。
- 雲端同步（`sync *`）：這一版不做（第 5 點）。
- 擁有者自己的類別清單：工具只帶通用版的起始類別。
- 單機版靠外部程式的部分（叫 Claude 的腳本、送通知的程式）：改成注入的提供者與 `/money_review_due` 的回覆。

## 需要 SYNOX 的（不擋這一版，見 `docs/synox-requests/` R9）

指令可以不回話（午餐提醒不用問的日子現在得回一句）、指令的按鈕回呼（快速記帳現在是文字選單）、
工具宣告建議排程（現在請使用者自己打 `/schedule_add`）、給工具用的 AI 入口（`/money_review_run` 才能全自動）。

## 後果

- 工具多了約 3,000 行、測試多了約 2,500 行；版本 0.6.0-alpha.1，沒實機試過之前維持 alpha 與「暫停提供」。
- 之後單機版改了什麼，照 `test_parity.py` 的對照表補；這個工具是正本，差異寫在 README。
