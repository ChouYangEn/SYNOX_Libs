# course-teacher 開發紀錄

規劃在 [PLAN.md](PLAN.md)；設計決定在 [ADR-0017](../adr/0017-course-teacher.md)。格式見 PLAN 第 22.2 節：**新的在最上面**，每一筆寫
誰（不寫真名）、分支與 commit、做了什麼、決定、驗證、沒驗證的、待決問題的變化、下一步。
小決定寫進最下面的「決定表」（D-編號）；改到安全邊界、資料格式、對外合約、AI 行為規則的另寫 ADR。

---

## 2026-12-02｜整合｜規劃合進 main、ADR 改號 0017

- **誰**：Claude（本機 session，整合分支）
- **分支／commit**：`chore/integrate-relay`（`--no-ff` 合併 `claude/magical-dijkstra-wbqww7`；改號與這一筆在合併後的下一個 commit）
- **做了什麼**：
  - 把規劃（PLAN、這份 LOG、ADR）合進 `main` 的整合分支；沒有程式、沒有 pack。
  - `main` 上 ADR-0010 已經是日記積木（0011～0016 也都用掉了），所以這份 ADR 從 `0010-course-teacher.md` 改號成
    [`0017-course-teacher.md`](../adr/0017-course-teacher.md)；PLAN、這份 LOG、ADR 自己的引用一起改。
  - `docs/README.md` 的 ADR 索引補上 0016、0017，並多一行指到這個資料夾（上一筆說還沒加的索引，這次補了）。
- **決定**：ADR-0017 狀態維持「**提議**」，不改內容。
- **驗證**：工具庫的連結與公開頁檢查（`tests/test_links.py`、`tests/test_site_pages.py`）、`scripts/public_check.py`、`scripts/build.py --check`。
- **沒驗證的**：同上一筆——設計都還沒寫成程式。
- **待決問題的變化**：沒有變；等擁有者回答 PLAN 第 20 節的待決問題（先 Q1～Q5）。
- **下一步**：擁有者回答之後，維護者照答案把 ADR-0017 改成「已採用」或修改，再開 `feat/course-teacher-v0`（照上一筆的「下一步」）。

---

## 2026-12-01｜規劃｜docs/course-teacher（PLAN 第一版、ADR-0017 提議）

- **誰**：Claude（雲端 session）
- **分支／commit**：`claude/magical-dijkstra-wbqww7`（commit 見 git log；這一筆跟文件同一個 commit）
- **做了什麼**：
  - 再找一次「之前做過的 course-teacher」：本機兩個 repo 的所有分支與 commit 訊息、檔名都沒有 `course`、`teacher`、`tutor` 相關的工作
    （SYNOX 只有跟新手教學 `/tutorial` 有關的 commit，跟這個工具無關）；GitHub 上的 PR 搜尋在這個 session 不能用（GraphQL 被擋），
    以使用者「兩個 repo 的所有分支與 PR 都找不到」為準，**從零開始**。
  - 讀了工具庫的 AGENTS.md、HANDOFF、CONTRIBUTING-TOOLS、ADR-0001～0009、`packs/video-notes`、`packs/habits`、`packs/guitar`、`packs/bullet`（按鈕）；
    SYNOX 的 `docs/sdk.md`、`pack-format.md`、`tool-apps.md`、`tutorials-engine.md`、`data-migrations.md`、ADR 0034、0040、0044，
    以及程式 `packs/loader.py`（`Pack`、`PackStore`）、`agent/capture.py`、`guard/inputs.py`、`datastore/packdata.py`。
  - 查證會影響設計的事實（PLAN 第 1 節 F1～F15）：工具沒有叫 AI 的介面；AI 呼叫時純文字交給 AI、帶按鈕的訊息直接給人（AI 只拿到前 300 字）；
    欄位 2000 字／20 個；`data_schema` 只收固定的 store key；`path_of` 的檔不加密；`test_gates.py` 的 import 白名單。
  - 用網路簡要查證學習科學依據：FSRS（DSR 模型、FSRS-6 21 個參數、目標記憶率 0.9）、Bloom 2-sigma 沒被重現（家教約 0.33～0.37 SD）、
    Bastani 等 2025（沒防護的 AI：練習 +48%、考試 −17%；有防護的家教沒傷害）、Kestin 等 2025（一次一步的 AI 家教增益約兩倍）、
    MIT「Your brain on ChatGPT」預印本（54 人、初步）、Khanmigo 的經驗（AI 判斷對錯會錯、學生不愛被一直反問）。來源列在 PLAN 附錄 C。
  - 寫了 `docs/course-teacher/PLAN.md`（完整規劃）、這份 LOG、`docs/adr/0017-course-teacher.md`（狀態「提議」）。
- **決定**：D-001～D-008（下面的決定表）；ADR-0017 記主要的 12 條。
- **驗證**：`python3 scripts/public_check.py`（隱私檢查，只用標準函式庫）：直接跑會把整個 repo 的「Claude」一字都報成使用者名稱
  （這個容器的 git `user.name` 剛好是 Claude，是產品名，不是人名；既有的 154 處都是這個）；不讀這個容器的 git 設定再跑
  （`GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null`）＝「乾淨」、結束碼 0；
  SYNOX 的 `.venv` 在這個容器沒有建，所以沒跑 `pytest`、`synox.sdk check`、`build.py --check`（這次只有文件，沒有程式與 pack）。
- **沒驗證的**：全部設計都還沒寫成程式；學習科學的引用是摘要層級，等研究組的完整報告對照（PLAN 第 4 節的表）。
  `docs/README.md` 的 ADR 索引還沒加 0009、0010（這次任務只准寫這三個檔，留給下一次）。
- **待決問題的變化**：新增 Q1～Q22（PLAN 第 20 節），前五題：群組名、AI 出題要不要逐題人核、「不直接給答案」的嚴格度預設、v0 排程、未成年學生。
- **下一步**：使用者回答 Q1～Q5 → 維護者把 ADR-0017 改成「已採用」或修改 → 開 `feat/course-teacher-v0`：先寫 engine 的純函式與測試
  （評分、lint、狀態機與 `ai_view`、階梯排程、遷移），再接 bridge 與指令，最後面板；開工前建好 SYNOX 的 `.venv`、跑一次全部測試記基準。

---

## 決定表

| 編號 | 日期 | 決定 | 理由 | 影響 |
|---|---|---|---|---|
| D-001 | 2026-12-01 | 視為從零開始，工具名 `course-teacher`、顯示名「🎓 自學家教」 | 找不到之前的工作；名稱照需求 | PLAN 全文 |
| D-002 | 2026-12-01 | 工具不叫 AI；出題、家教、自由作答評分由對話 AI 經指令交進來 | SDK 沒有介面（F1）；把會錯的與不能錯的分開 | ADR-0017 #1 |
| D-003 | 2026-12-01 | 作答、自評、放棄、看答案、核准、設定只給本人（`callers`） | 防認知卸載要有硬邊界 | ADR-0017 #2 |
| D-004 | 2026-12-01 | 給 AI 的結果只由 `ai_view` 產生，作答結束前不含答案 | 單一出口好測；外洩測試 | ADR-0017 #3、PLAN 第 10 節 |
| D-005 | 2026-12-01 | 固定 7 份 store 文件、第一版就宣告 `data_schema`；不用 `path_of` | F6、F7、F8 | PLAN 第 8 節 |
| D-006 | 2026-12-01 | 短答不收正規表示式；算式剖析器自己寫、不用 `eval` | ReDoS、閘門 | PLAN 第 11 節 |
| D-007 | 2026-12-01 | 只有無協助的作答算精熟證據；評量題與練習題分開 | 練習分數≠真的會（Bastani 2025） | PLAN 第 12.5、18 節 |
| D-008 | 2026-12-01 | 跟 video-notes 互通靠 AI 搬或交換格式，不 import、不用 `requires.packs` | 工具庫規矩 | PLAN 第 15 節 |
