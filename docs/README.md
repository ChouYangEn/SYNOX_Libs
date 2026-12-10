# docs：工具庫的文件從這裡找

| 我要… | 看 |
|---|---|
| **第一次來**（外部開發者、雲端 session、AI agent）：這個 repo 是什麼、從 clone 到開 PR、規矩、已知落差 | [HANDOFF.md](HANDOFF.md)（給 AI 的精簡版：[../AGENTS.md](../AGENTS.md)） |
| 新增或修改一個工具（資料夾、pack.json、`help` 區塊、測試、版本規則、打包、會出現在哪、SYNOX 怎麼拿到） | [CONTRIBUTING-TOOLS.md](CONTRIBUTING-TOOLS.md) |
| 發佈：打包 → 測試 → 合併 → 上傳 GitHub 發佈頁 → 重新發佈線上頁 → 之後切 Latest | [RELEASING.md](RELEASING.md)（最上面有流程圖與檢查清單） |
| 線上頁（claude.ai Artifact）：每一頁的本機檔與網址、怎麼更新、頁尾的頁面版本、為什麼 `.synoxpack` 不能放那裡 | [ARTIFACTS.md](ARTIFACTS.md)（網址的正本：[artifacts.json](artifacts.json)） |
| 改入口頁的版面或文案（給設計的人） | 樣板 [`scripts/site_index_template.html`](../scripts/site_index_template.html)；卡片的字 [site-tools.json](site-tools.json)；改完 `python scripts/build_site.py` |
| 為什麼這樣設計 | [adr/](adr/)（0001 工具庫與 SDK 依賴、0002 記帳通用版、0003 工具畫面、0004 記帳重做、0005 Google 試算表只加列、0006 個人版與伺服器版、0007 吉他一首歌的流程、0008 記帳對帳單與寫檢討、0009 工作區工具、0010 日記積木、0011 排程板〔提案〕、0012 檔案工具 files、0013 語音工具 speech、0014 路況工具 road、0015 第一個 kind=cli 工具 html-snap、0016 對話接力只送 continue、0017 自學家教 course-teacher、0018 要上班嗎 workday〔部分已採用、其餘提議〕、0019 記帳搬完單機版） |
| 真機人工驗證（衣櫃頁在各瀏覽器的開場動畫、下載；工具庫列表顯示警告）：全部勾完才算過關 | [testing/wardrobe-and-index-checklist.md](testing/wardrobe-and-index-checklist.md) |
| 日記畫面的設計（三個分頁的線框圖、每個按鈕叫哪個指令、元件清單、樣式對照、手機怎麼排；討論稿） | [design/diary-ui/](design/diary-ui/README.md) |
| 自學家教工具 course-teacher 的完整規劃與開發紀錄（ADR-0017 已採用；v0 開發中） | [course-teacher/PLAN.md](course-teacher/PLAN.md)、[LOG.md](course-teacher/LOG.md) |
| 每個檔從哪裡搬來 | [sources.md](sources.md) |
| MCP 工具的審查紀錄 | [mcp-audit-2026-11.md](mcp-audit-2026-11.md) |
| 使用者怎麼裝、穩定度、衣櫃、找 SYNOX 的順序、公開版檢查 | [../README.md](../README.md) |
| 行事曆現在做得怎麼樣、拿來安排生活事項還缺什麼（打分表、已知問題） | [design/20261123-calendar-assessment.md](design/20261123-calendar-assessment.md) |
| 排程板（看板式的生活事項工具 `planner`）：產品設計、資料模型、指令表、分階段（討論稿）；為什麼是新工具 | [design/20261123-planner-design.md](design/20261123-planner-design.md)、[adr/0011-planner-tool.md](adr/0011-planner-tool.md) |
| 排程板畫面的線框圖（看板、清單、月曆、今日；假資料）與每個控制項叫哪個指令 | [design/planner/](design/planner/README.md) |
| 要上班嗎（`workday`：今天要不要上班；政府辦公日曆上網抓、自己與重要的人的班表、照片班表由 AI 讀而只有本人能存）：資料來源與規則的調查、產品設計（資料模型、指令表、測試計畫、驗收標準、待決題目；v0 的工具在 [packs/workday](../packs/workday/README.md)） | [research/20261202-taiwan-workday.md](research/20261202-taiwan-workday.md)、[design/20261202-workday-design.md](design/20261202-workday-design.md)、[adr/0018-workday-tool.md](adr/0018-workday-tool.md) |
| 可以直接交給開發 agent 的工作單（六段格式、驗證清單）、要維護者決定的題目、給 SYNOX 的需求單 | [handoff/](handoff/README.md) |

會產生東西的腳本（都在 `scripts/`，都可以 `--check` 只檢查）：

| 腳本 | 產生 | 檢查 |
|---|---|---|
| `build.py` | `dist/`（每個工具與外觀的 `.synoxpack`、別名、`tools-<VERSION>.zip`、`index.json`、`SHA256SUMS`）；全部打包時也跑下面兩支 | `build.py --check` |
| `build_site.py` | `docs/site/index.html`（入口頁）＋沒有手寫頁的工具的 `docs/site/<名字>.html`；`--list-republish` 列出本機檔 → 線上網址 | `build_site.py --check` |
| `links.py` | 改寫 README 與 `docs/site/*.html` 的下載連結與版本字樣 | `links.py --check` |
| `build_costumes.py page` | `docs/site/wardrobe.html`（衣櫃頁） | `build_costumes.py check`（外觀包本身） |
| `build_costumes.py tokens --write` | [costume-token-usage.md](costume-token-usage.md)（每套用到的顏色變數、寫死的顏色；給 SYNOX 套用前的缺漏檢查；`--json` 給程式讀） | `tests/test_costumes.py` |
| `site_stamp.py [檔名]` | 頁尾的頁面版本 | `tests/test_site_pages.py` |
| `artifact_meta.py show／compare／lock／release／bump／set-url` | 每一頁 `<head>` 的同步標頭（artifact-url／rev／lock；正本 `docs/artifacts.json`）：發佈時上鎖、解鎖、第一次發佈登記網址 | `tests/test_artifact_meta.py`、`build_site.py --check` |
