# course-teacher 開發紀錄

規劃在 [PLAN.md](PLAN.md)；設計決定在 [ADR-0017](../adr/0017-course-teacher.md)。格式見 PLAN 第 22.2 節：**新的在最上面**，每一筆寫
誰（不寫真名）、分支與 commit、做了什麼、決定、驗證、沒驗證的、待決問題的變化、下一步。
小決定寫進最下面的「決定表」（D-編號）；改到安全邊界、資料格式、對外合約、AI 行為規則的另寫 ADR。

---

## 2026-12-08｜完成度｜盤點、小模型、示範課、看解答（0.1.0-alpha.3）

- **誰**：Claude（雲端 session，worktree；多 agent 分工裡的 course-teacher）
- **分支／commit**：從 `claude/friendly-rubin-3g3vl4` 開的 worktree 分支（commit 見 git log；沒有推送、沒有合併）
- **盤點**：ADR 與 PLAN 7.1 的 v0 範圍都有做；用真的 SYNOX（`host_bot`＋假 AI）逐一跑過每個指令。找到的缺口：
  - 小模型：AI 看得到 14 個指令、SYNOX 對本機模型每輪只給 12 個；觸發字命中時 14 個同分、照順序砍掉最後兩個（`stats`、`stop`）。
    「我學得怎樣」「背單字」「先停」沒有觸發字、也沒挑到任何 `mentor__`。工具說明加起來約 6300 字。
  - 不會的題只能〔跳過〕，看不到解答（ADR #2 本來就列了 `giveup`）。
  - `/mentor` 只給題數，不說今天學哪個單元；課有單元沒題目時不提示要請 AI 出題；好幾門課時 `outline`／`stats` 沒指定課會報錯。
  - **bug**：選項打亂後，回饋與作答結束後給 AI 的「正解：A」是出題時的字母，跟本人畫面上的字母不一樣。
- **做了什麼**：AI 工具 14 → 12（`courses` 併進 `outline`、`unit_add concepts=`）；觸發字 12 個；SKILL.md 改短表（1.5k 字）；
  q_edit 欄位說明縮短；給 AI 的 JSON 拿掉空欄位、`outline`／`stats` 精簡（每個結果 < 600 字）；`/mentor_giveup`＋按鈕（只給本人，
  算 again、`assist: peeked`）；`/mentor` 的今天新學與沒題目的單元、給 AI 的 `no_items`／`next`；`/mentor_demo` 示範課；正解字母照畫面。
- **決定**：D-016 示範課（擁有者在協作看板回答：內建一門約 10 題的小課，內容說明這個工具怎麼用）。D-017 AI 工具上限 12。
- **驗證**：`tests/course_teacher` 全過（含新的 `test_finish.py`：`max_tools=12` 的假 AI 下 8 句常見說法都拿到全部 12 個工具）；
  `synox.sdk check` 可以裝；`test_gates`、`test_build`、`test_isolation`、`test_synox_integration` 過。`test_links` 的 3 條失敗是分支上既有的
  （其他工具升版、頁面還沒重新產生），跟這個工具無關。
- **沒驗證的**：沒在真的本機小模型上跑（只用 SYNOX 的挑工具邏輯＋假 AI 驗）；沒實機。

## 2026-12-02｜審查｜兩裁決者審查 v0 後的修正（仍是 0.1.0-alpha.1）

- **誰**：Claude（本機 session，worktree；裁判角色）
- **分支／commit**：`fix/course-teacher-review`（從 `feat/course-teacher-v0`；commit 見 git log；沒有推送、沒有合併）
- **審查**：兩位裁決者各從一個角度只讀不改（A：安全、隔離、外洩；B：正確性、資料安全、測試、文件），裁判逐條核對後修。
- **修了什麼**：
  - 外洩（A1、A5、A8）：AI 能用 `q_edit` 把練習中或本人出的題改成草稿、再從 `drafts` 讀答案，也能中途換答案。
    現在 AI 只能改「答案是 AI 寫的、從來沒進過題庫、不在進行中的練習裡」的草稿（`items.ai_may_edit`）；草稿區給 AI 看只有這種附答案；
    去重的雜湊不再含答案（不然照抄題目、換著猜答案就能從「重複」試出答案）。`test_leak.py` 加兩條。
  - 練習中途才上的鎖（A4、A7）：按鈕每次重讀 `pack.prefs`；作答、翻面、自評、下一題都檢查鎖；`concept_add` 也檢查。
  - 評分（B1～B4）：`10^-3`、`10⁻³`、`1/-2`、`½` 讀對；`1,5`、`2x10`、`5-3` 這種只讀得懂一半的算「看不懂、再寫一次」；
    短答保留數字前的負號、數字中的小數點與分數線；筆誤容忍只給 6 個字母以上的拼音文字；選項是數字時，打數字＝選那個數字的選項。
  - 存檔（B5）：主檔先寫；讀到不是文件的東西拒絕，不當成空的再蓋回去。
  - 場次（B6、B8）：上一題剛結束 3 秒內又來一模一樣的打字答案＝重送，不拿去評下一題；刪題不再動 queue（會錯位、跳題）；
    刪掉或改回草稿的目前這一題會直接換下一題，〔繼續〕也會。
  - 文件（B7、B9～B11、A2、A3）：`course_rm` 講清楚紀錄怎麼處理；README 加「v0 對題目做哪些檢查」（`check` 不是真的獨立解題、
    沒有教材逐字核對＝v0.5）；ADR 的狀態名照實作、`test_lint` 的 quote 標 v0.5；README／ADR 明寫類別鎖只擋標了類別的內容、
    **伺服器版成員目前不受保護**；新增 SYNOX 需求單 R7（`docs/synox-requests/20261202-r7-owner-set-pref-for-members.md`，對應 PLAN R13）。
- **決定**：D-014、D-015（決定表）。
- **沒修、交給擁有者決定**：伺服器版類別鎖的語意（現在照預設：維持 per-prefs、文件照實寫、開 R7）；誰可以設、拿掉 `cat`；
  AI 能不能在題目開著時叫 `next`／`stop`／`quiz`（PLAN 第 9 節表是「全」）。
- **驗證**：見這次的 commit 與回報（tests/course_teacher 全過、閘門、全套測試）。
- **沒驗證的**：全部只在自動測試裡，還沒實機（HumanTestList 加了一條）。

## 2026-12-02｜v0｜packs/course-teacher 0.1.0-alpha.1

- **誰**：Claude（本機 session，worktree）
- **分支／commit**：`feat/course-teacher-v0`（commit 見 git log；沒有推送、沒有合併）
- **做了什麼**：
  - engine（純函式）：評分（choice／multi／tf／num／text／self）、lint（v0 子集）、作答狀態機與 `ai_view`、固定階梯、每日計畫（上限、時間預算、穿插）、
    統計與 v0 精熟、嚴格度分層、類別鎖、`migrations.py`（`migrate_0_to_1`）。
  - bridge＋`pack.py`：群組 `mentor` 的 19 個指令、`mt:` 按鈕（綁在只給本人的 `ans` 上）、面板 `GET /today`；
    AI 叫得到的指令經單一出口，經 AI 時多送一行精簡 JSON（D-013）。
  - 登記：`tests/test_gates.py`（自己的多檔檢查）、`test_build.py`（SMOKE）、`test_isolation.py`（CASES）、`catalog.json`（「自學」）、
    README 工具表、CHANGELOG、`docs/site/`（`build_site.py` 產生）、VerifyList、HumanTestList。
- **v0 驗收（PLAN 7.1）**：
  - A0.1 ✅ `test_flow_v0.py::test_scenarios_1_to_3_end_to_end`（真的 SYNOX＋假 AI 劇本；6 種題型、按鈕與 `/mentor_ans`、統計數字）
  - A0.2 ✅ `test_grade.py`；A0.3 ✅ `test_sched_ladder.py`；A0.4 ✅ `test_callers.py`；A0.5 ✅ `test_leak.py`（含「故意漏」一定抓到）
  - A0.6 ✅ `tests/test_isolation.py` 的 CASES（伺服器版雙人＋擁有者、落地密文、面板）
  - A0.7 ✅ `test_lint.py`；A0.9 ✅ 既有閘門（`panel_problems`、整合測試的面板票）；A0.10 ✅ `test_migrations.py`
  - A0.8 ⚠️ 只記錄：5000 題、2 萬筆紀錄（記憶體裡的 JSON，不含保管箱加密）開一場約 166 ms、交一題約 235 ms，比 PLAN 的 150 ms 目標慢；
    主要花在整份讀寫 `store:log`（2 萬筆）與 `store:items`。之後可以把每日彙總跟原始紀錄分開、或交題時不讀題庫全文（R8 之前的優化）。
  - A0.11 ✅ `test_strictness.py`＋`test_flow_v0.py`；A0.12 ✅ `test_lock.py`＋`test_flow_v0.py`（個人版，經真的 `pack.prefs`）；A0.13 ✅
- **決定**：沿用 D-009～D-013。另外：選項打亂用（場次、題號）的 SHA-256 排序，不用 `random`；`test_gates` 只多准 `json`、`hashlib`、`unicodedata`。
  按鈕回呼拿不到 `pack.prefs`（要擁有者的使用者物件），所以每次指令把看到的鎖存進這個人的主檔（`locks`），按鈕用那一份。
  `pack.json` 的 `help` 不寫預設指令 `today`（＝`/mentor`）：公開頁產生器（`scripts/build_site.py` 的 `slash`）只把 `add` 或跟群組同名的指令當成 `/<群組>`，
  寫了會在公開頁列出不存在的 `/mentor_today`；`site.example` 另外寫。
- **驗證**（Windows、SYNOX `main` 0.2.2-alpha.4／SDK 0.2.5）：全部測試 **2892 passed、15 skipped、0 failed**（開工前基準 2718 passed、15 skipped；多的 174 條是這個工具的）；
  `tests/course_teacher`＋`test_gates`＋`test_synox_integration`＋`test_isolation` 430 passed；`test_build`、`test_access`、`test_links`、`test_site_pages`、`test_build_site`、`test_public_check` 203 passed；
  `synox.sdk check packs/course-teacher` 結束碼 0（「✅ 可以裝」）；`scripts/build.py --check`、`scripts/public_check.py` 乾淨。
- **沒驗證的**：沒在真的 SYNOX／Telegram／Discord／網頁上試過（HumanTestList 6 項）；伺服器版的類別鎖（R13，已知缺口）。
- **待決問題的變化**：無新增；R13 等擁有者決定。
- **下一步**：實機走 HumanTestList；之後 v0.5（信心、三層提示、放棄、錯題回報、來源與逐字核對）。

---

## 2026-12-02｜決定｜待決問題回答、ADR-0017 改「已採用」

- **誰**：Claude（本機 session，`feat/course-teacher-v0`）
- **分支／commit**：`feat/course-teacher-v0`（這一筆跟 ADR、PLAN 的改動同一個 commit）
- **做了什麼**：
  - 待決問題 Q1～Q22 全部決定（PLAN 第 20 節）；ADR-0017 改「已採用」並把決定寫進第 3 節（#2、#5、#12～#15）與第 7 節。
  - PLAN 全文的群組從 `learn` 改成 `mentor`（`/mentor`、`/mentor_<指令>`、AI 工具 `mentor__<指令>`、按鈕前綴 `mt:`）。
  - Q2 的說法改掉「上架」：題庫是每個人自己的，過檢查的 AI 題直接進自己的題庫、標 `origin: ai`；沒過的留在草稿區附原因；`approve` 只剩「本人替草稿作保」。
  - v0 範圍加兩項（PLAN 7.1 第 11、12 項，驗收 A0.11～A0.13）：嚴格度分層（單元 ＞ 課 ＞ 工具預設）、類別鎖。
  - 重查第 1 節的事實時發現 F3 要更正：`ai` 結構化欄位只在 kind=cli 的信封；kind=python 經 AI 呼叫時 AI 拿到的是送回聊天的純文字。改成「AI 叫得到的指令一律經 bridge 的單一出口、跟目前這題有關的只來自 `ai_view`」。
  - 查到 SYNOX 給 kind=python 的介面沒有「擁有者設一次、伺服器版每個成員都讀得到」的設定：類別鎖在個人版可以照設計做（`pack.prefs` 的 `courseteacher.lock`），伺服器版成員拿到預設值（沒鎖）。寫進 ADR-0017 第 7 節與 PLAN 第 21 節 R13。
- **決定**：D-009～D-013（下面的決定表）；ADR-0017 #12～#15。
- **驗證**：只改文件；`scripts/public_check.py`、連結檢查在 v0 的程式 commit 一起跑。
- **沒驗證的**：類別鎖的伺服器版缺口要 SYNOX 核心配合（R13），等擁有者決定。
- **待決問題的變化**：Q1～Q22 全部「已決定」；新增 SYNOX 配合項 R13。
- **下一步**：照 PLAN 7.1 做 v0：先 engine 的純函式與測試，再 bridge 與指令，最後面板。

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
| D-009 | 2026-12-02 | 群組 `mentor`；按鈕前綴 `mt:`；群組名只寫在 `pack.json`，程式用 `pack.group` | Q1；發佈前還可能改名 | ADR-0017 #12、PLAN 第 9.1 節 |
| D-010 | 2026-12-02 | 過檢查的 AI 題直接進這個人自己的題庫（`origin: ai`）；沒過留草稿附原因；`approve` 只能蓋過 `check_mismatch`、`no_check`、`stem_has_answer` | Q2：題庫在本機、每人一份，沒有發佈 | ADR-0017 #5、PLAN 第 7.1、9.2 節 |
| D-011 | 2026-12-02 | 嚴格度預設 `normal`，單元 ＞ 課 ＞ 工具預設；只有本人能改 | Q3 | ADR-0017 #13、PLAN 第 8.3 節 |
| D-012 | 2026-12-02 | 類別鎖：`cat` 標籤＋`agent.prefs` 的 `courseteacher.lock`；鎖住＝不能建、不能出題、不能練習；伺服器版要 R13 | Q5；不自己做權限系統 | ADR-0017 #14、PLAN 第 16.2、21 節 |
| D-013 | 2026-12-02 | kind=python 沒有 `ai` 欄位：AI 叫得到的指令經單一出口送字，跟目前這題有關的只來自 `ai_view`，經 AI 時附一行精簡 JSON | F3 更正 | PLAN 第 1、10 節 |
| D-014 | 2026-12-02 | AI 的 `q_edit` 只能改自己寫答案、沒進過題庫、不在練習裡的草稿；去重不含答案 | 審查 A1／A5：堵住「改成草稿再讀答案」「換 check 試答案」「照抄題目猜答案」 | ADR-0017 #5、`items.ai_may_edit` |
| D-015 | 2026-12-02 | 選項是數字的選擇題，打數字＝選項原文；看不懂的數字一律請再寫一次 | 審查 B1、B4：寧可多問一次，不要悄悄判錯 | `engine/grade.py` |
| D-016 | 2026-12-08 | `/mentor_demo` 示範課：10 題、內容是這個工具怎麼用，走一般加題的路 | 擁有者在協作看板決定 | `bridge/demo.py` |
| D-017 | 2026-12-08 | AI 看得到的指令最多 12 個（`courses`、`concept_add`、`demo` 只給人打） | SYNOX 對本機模型每輪 12 個工具 | `bridge/commands.py`、`test_finish.py` |
