# handoff：可以直接交給開發 agent 的工作單

這個資料夾放**交辦單**：一個任務一份，假設接手的人什麼都沒有（一個全新的 Linux 容器、沒有對話紀錄），只讀那一份＋這個 repo 就能開工。
repo 的通用入門是 [../HANDOFF.md](../HANDOFF.md)（從 clone 到開 PR、規矩）；這裡的每一份都以它為前提。

## 格式

檔名 `YYYYMMDD-HHMMSS-<slug>.md`，固定六段：

| 段 | 內容 |
|---|---|
| [狀態] | 待做／進行中（做到哪）／卡住；開工的前提 |
| [前情提要] | 為什麼要做、之前決定了什麼、相關的文件 |
| [任務] | 逐條要做的；明寫**不要做**的 |
| [安裝流程與環境確認] | 從零開始的指令；開工前先記測試基準 |
| [驗證清單集] | 給驗證者在合併前逐項做：每項有指令與預期結果；有一項沒過就不准合併 |
| [交回] | 做完回報什麼；怎麼收尾 |

這個 repo 是公開的：交辦單裡不放任何私人資訊（真名、信箱、本機路徑、原話、私人專案名、密鑰）；例子用假資料。

## 現在有的

### 排程板（`planner`；設計 [../design/20261123-planner-design.md](../design/20261123-planner-design.md)、決定 [../adr/0011-planner-tool.md](../adr/0011-planner-tool.md)）

| 順序 | 交辦單 | 狀態 | 前置 |
|---|---|---|---|
| 1 | [Phase 1：資料層、聊天指令、測試](20261123-154301-planner-phase1-data-and-commands.md) | 待做 | 設計合進 `main` |
| 2 | [Phase 2：完整的網頁畫面（看板、清單、今日）](20261123-154302-planner-phase2-web-app.md) | 待做 | Phase 1 合進 `main` |
| 3 | [Phase 3：月曆、重複、紀錄串、提醒、匯入匯出](20261123-154303-planner-phase3-calendar-reminders-import-export.md) | 待做 | Phase 2 合進 `main` |

一次只派一份；前一份驗收合併之後才派下一份。

### 線上頁（v0.6.0）

| 交辦單 | 狀態 | 前置 |
|---|---|---|
| [26 頁更新＋workday 首次發佈](20261204-120000-site-pages-v0.6.0.md) | 待做 | 能編輯這些頁的 claude.ai 帳號 |

### [open-questions/](open-questions/)：要維護者決定的題目（一件一檔）

檔頭有狀態（待決定／已決定）。固定內容：問題一句話、脈絡、選項表（標建議）、驗收、不要做的事。**沒回＝照建議做**；開發的人開工前看一遍。

| # | 題目 | 建議 |
|---|---|---|
| 1 | [新做一個工具，還是擴充既有的](open-questions/20261123-154501-new-pack-or-extend.md) | 新工具 `planner` |
| 2 | [`todo` 與行事曆今日清單之後怎麼辦](open-questions/20261123-154502-todo-and-today-list-future.md) | 都留著；今日清單凍結 |
| 3 | [家人之間要不要共用](open-questions/20261123-154503-family-sharing-scope.md) | 先每人一份 |
| 4 | [SYNOX 還沒有提醒介面之前，提醒怎麼做](open-questions/20261123-154504-reminders-before-synox-api.md) | 早報＋附一行 `/remind_add` |
| 5 | [名字與指令](open-questions/20261123-154505-name-and-command.md) | `planner`、`/plan`、「排程板」 |
| 6 | [GitHub 帳號改名後，下載連結要不要改成新名字](open-questions/20261204-120100-github-username-in-links.md) | 改成新名字，SYNOX 開需求單 |
| 7 | [workday 的三個小決定（AI 直接改、結果給誰看、週末遇到國定假日）](open-questions/20261204-120200-workday-ai-edits-and-weekend-holiday.md) | 1 維持、2 工具自己送、3 回不確定 |

### [synox-requests/](synox-requests/)：需要 SYNOX（另一個 repo）配合的事（一件一檔）

這個 repo 不改 SYNOX。這些是給 SYNOX 維護線的需求單；**每一張都不擋排程板的 MVP**。SYNOX 做了之後，把那一張的狀態改成「已提供」並寫上介面的名字。

| # | 需求 | 擋住什麼 |
|---|---|---|
| S1 | [工具之間唯讀的資料讀取](synox-requests/20261123-154401-cross-tool-reads.md) | 月曆同時看到行事曆、習慣、專案 |
| S2 | [給工具用的提醒介面](synox-requests/20261123-154402-pack-reminders.md) | 提醒跟著項目改時間、完成、刪除 |
| S3 | [工具畫面的匯出多收 `.ics`](synox-requests/20261123-154403-app-export-types.md) | 畫面直接下載 `.ics`（行事曆現在那顆按鈕會失敗） |
| S4 | [工具畫面上傳檔案](synox-requests/20261123-154404-app-file-import.md) | 在畫面上匯入 |
| S5 | [共用元件與外觀](synox-requests/20261123-154405-kit-components-and-theme.md) | 拖曳、月曆格不用各寫一份；工具畫面跟著外觀包換色 |
| S6 | [家人共用的資料](synox-requests/20261123-154406-shared-household-data.md) | 全家共用的看板 |
