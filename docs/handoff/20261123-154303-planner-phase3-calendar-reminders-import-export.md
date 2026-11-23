# 交辦：排程板 Phase 3——月曆、重複、紀錄串、提醒、匯入匯出

## [狀態]

**待做，前置還沒完成。** 要先有 Phase 1（資料與指令）與 Phase 2（完整畫面，`packs/planner` 0.2.0-alpha.1）合進 `main`。

- 開工的前提（都要成立，不成立就停下來回報）：`test -d packs/planner/app/js/views` 與 `test -f tests/test_planner_app.py`。
- 開工前看 `docs/handoff/open-questions/`：「已決定」的照決定；「待決定」的照檔裡標的建議。這一階段特別相關的是
  「`todo` 與今日清單之後怎麼辦」（決定任務第 9 點做不做）與「SYNOX 還沒有提醒介面之前，提醒怎麼做」（決定任務第 5、6 點）。
- 開工前看 `docs/handoff/synox-requests/` 每一張的狀態：如果某一項 SYNOX 已經做了（檔頭寫「已提供」並附介面的名字），把它列進回報，
  **但不要自己擴大範圍去接**——接新介面是另一張工作單。

## [前情提要]

- 這個 repo 是 SYNOX 的工具庫（公開）。入口文件 `docs/HANDOFF.md`（**先讀完**）。
- 排程板的設計：`docs/design/20261123-planner-design.md`（下面寫「設計 §N」）；決定：`docs/adr/0011-planner-tool.md`；畫面：`docs/design/planner/screens.md`（第 3 節月曆、第 5 節細節）。
- 為什麼這樣分工（已查證的限制）：
  - SYNOX 的工具不能讀別的工具的資料 → 跟行事曆之間先靠檔案（`.ics`）單向搬。
  - SYNOX 沒有給工具用的提醒介面（通知分流 ADR 0040 還是提案）→ 不自己排程；做「早報」指令給使用者自己掛在 SYNOX 的排程上，另外附一行可以照打的 `/remind_add`。
  - 工具畫面的匯出只收 CSV、畫面不能上傳檔案 → `.ics`／JSON 的匯出與所有匯入都走聊天指令＋這個人自己的資料夾。
- 可以照抄的現成做法：`packs/calendar/engine/ics.py`（`.ics` 的跳脫與折行）、`packs/calendar/pack.py` 的 `/cal_ics`（在自己的資料夾寫暫存檔 → `api.send_document` → 馬上刪；檔名不固定；先清掉舊的）、
  `packs/calendar/engine/weekdays.py`（「二四」「週末」「一到五」的解析）、`packs/calendar/engine/links.py`（別的工具的日期項目的列格式）、
  `packs/diary` 的 `/diary_import`（把檔放進自己的資料夾再打指令）。**只照抄做法，不 import 它們；要共用的程式放 `packs/_shared/` 用 `scripts/sync_shared.py` 複製。**

## [任務]

### 要做

1. **`pack.json`**：`version` → `0.3.0-alpha.1`；`capabilities` → `["filesystem:own"]`（匯入匯出的暫存檔）；`callers` 加 `"import": ["human"], "export": ["human"]`；
   `web.app.reads` 加 `month`；`web.app.actions` 加 `note`、`note_rm`、`repeat`（都是 `WRITE`）；`provides` 加 `planner.dated`；`agent.promises` 不寫（這個工具自己不排定任何事）。
   `data_schema.version` **維持 1**（這一階段用的欄位 Phase 1 就留好了）；如果發現非改資料形狀不可：停下來回報，不要自己升版。
2. **紀錄串**（設計 §4、§6）：`/plan_note <編號> <文字>`、`/plan_note_rm <編號> <第幾則>`；每則記時間與是誰寫的（`kit.caller()` 是 AI＝`ai`，否則 `me`）；上限 200 則、每則 1000 字。
   `/plan_show` 與畫面的細節顯示它。
3. **重複**（設計 §5、§10.2）：`engine/repeat.py`（純函式）＋`/plan_repeat <編號> <規則> [until=] [after=plan|done]`。
   規則：每 N 天、每 N 週的哪幾天、每月幾號（含「最後一天」；31 號遇到小月＝月底）、每年（2/29 遇到平年＝2/28）；`none`＝不重複。
   **做完才產生下一次**：`/plan_done` 一個重複的項目＝`done_log` 記一筆（留最近 60 筆）、檢查清單重設、日期推到下一次、狀態回到待辦、編號不變；超過 `until` 就真的完成。
   逾期好幾次的只有一筆，卡片上寫「已經晚 N 次」。
4. **月曆**：`/plan_month [YYYY-MM]`、讀 `month`、`app/js/views/month.js`（照 `screens.md` 第 3 節）：排在那天的、到期的（旗子）、重複項目未來的幾次（讀的時候算，最多看到月底，淡色、點不到）。
   電腦可以把項目拖到別天（送 `edit date=`）；手機是「格子只畫點＋下面這一天的清單」。一格最多 4 筆。
5. **提醒**（設計 §10.1；不自己排程）：
   - `/plan_remind <編號> [lead=30]`：把「提前幾分鐘」記在項目的 `remind`，回覆給一行可以照打的 `/remind_add <時間> <標題> date=<日期>`。項目沒有時間就說要先排時間。
   - `/plan_digest [quiet=yes]`：早報＝逾期、今天排的、三天內到期、今日焦點；`quiet=yes` 而且沒有東西時**一個字都不回**。README 寫怎麼掛：`/schedule_add 08:00 /plan_digest quiet=yes`。
   - `SKILL.md` 加：使用者說「提醒我」→ 先確認項目有時間，再用系統的 `remind__add`；不要說排程板會自己響。
   - **不要**寫任何對 `pack.remind`、`pack.notify` 的呼叫：那些介面還沒定案。
6. **匯出**（設計 §9.3）：`/plan_export [csv|ics|json]`（預設 `csv`；只收本人）：在 `pack.path_of(user, …)` 寫暫存檔 → `api.send_document` → `finally` 刪掉；檔名帶時間與亂數；
   匯出前先清掉這個人資料夾裡 10 分鐘以上的舊匯出檔；回覆先講「檔案沒有加密」。CSV 用 `kit.csv_bytes`。`.ics`：有日子的→`VEVENT`、只有期限的→`VTODO`、重複→`RRULE`、浮動時間。
   JSON＝主檔與封存兩份原樣（含 `schema`）。
7. **匯入**（設計 §9.2）：`/plan_import [檔名] [kind=ics|csv|todo|backup] [mode=preview|merge]`（只收本人）。不帶檔名＝說明要把檔放在哪個資料夾、裡面現在有哪些檔。
   預設 `mode=preview`：只回「會加 N 筆、跳過 M 筆（已經匯過）、看不懂 K 筆（列出前 5 筆的原因）」；`mode=merge` 才寫入，寫完刪掉那個檔。
   用 `source` 認出匯過的；不改、不刪既有的項目；`backup` 只能匯進空的排程板。上限 2 MB、5000 筆。**檔案只當文字讀**：自己寫的解析（標準函式庫），不執行任何東西、不跟著檔裡的路徑或網址走。
   `.ics`：`VEVENT`／`VTODO`；`RRULE` 只認每天／每週／每月（`BYMONTHDAY`）／每年，其他＝不重複並列進報告；帶時區的時間換成這台電腦的當地時間並在報告說一聲。
8. **給別的工具讀的出口**：讀 `dated`（`from`、`to`）→ `[{date, text, done, at, id}]`，格式照 `packs/calendar/engine/links.py` 開頭寫的那一份；`pack.json` 的 `provides: ["planner.dated"]`。
   現在沒有任何工具會來讀（SYNOX 還沒有那個機制）；它也是月曆檢視自己用的同一份資料。
9. **`todo` 加一個匯出指令**（唯一准動的別的工具；只增不改）：`/todo_export`（只收本人）送一個 CSV（欄位：文字、到期日、到期時間、重要度、標籤、完成、完成時間），
   做法同第 6 點。`todo` 的 `version` → `0.1.4-alpha.1`、`capabilities` → `["filesystem:own"]`、`tests/test_todo.py` 加測試、`tests/test_gates.py` 的表跟著改、README 與 CHANGELOG 各一行。
   排程板的 `kind=todo` 匯入吃的就是這個檔。**如果「`todo` 與今日清單之後怎麼辦」那一題被決定成不動 `todo`：這一點跳過，`kind=todo` 也不做，寫進回報。**
10. **測試**：`tests/test_planner_repeat.py`（表格式：每種規則 × 月底、閏年、跨年、`until`、`after=done`；`test_done_rolls_to_next_and_keeps_id`、`test_overdue_repeat_is_one_item`）、
    `tests/test_planner_io.py`（`test_export_then_import_roundtrip_is_identical`、`test_import_twice_adds_nothing`、`test_import_preview_writes_nothing`、`test_import_never_changes_existing_items`、
    `test_ics_from_calendar_pack_imports`（用 `calendar` 的匯出函式產生假資料的 `.ics` 當輸入檔；不 import 進工具裡，只在測試用）、`test_ics_unknown_rrule_is_reported_not_guessed`、
    `test_ics_with_timezone_is_converted_and_reported`、`test_broken_file_is_refused_in_plain_words`、`test_too_big_file_is_refused`、`test_export_leaves_no_file_behind`、
    `test_import_export_are_human_only`、`test_csv_formula_cells_are_neutralised`）、
    `tests/test_planner.py` 加（`test_notes_thread_records_who_wrote`、`test_digest_is_silent_when_quiet_and_empty`、`test_digest_via_real_synox_schedule_caller`（用真的 SYNOX、來源是排程時照樣能讀）、
    `test_remind_hint_line_matches_system_command`、`test_month_view_shows_planned_due_and_ghosts`、`test_dated_read_matches_calendar_link_row_shape`）、
    `tests/test_planner_app.py` 加 `month`、`note`、`repeat` 的對等測試（Phase 2 那條迴圈會自動涵蓋新的動作，確認它真的跑到）。
11. **文件與清單**：`packs/planner/README.md`（重複的寫法表、早報怎麼掛、匯入匯出的步驟與「沒有加密」的提醒、跟行事曆的分工）、`SKILL.md`、`CHANGELOG.md`、`scripts/build_site.py`；
    `HumanTestList.md`：把排程板匯出的 `.ics` 匯進一個外面的日曆 app 看重複對不對；把行事曆 `/cal_ics` 的檔匯進排程板；在真的 SYNOX 掛早報、隔天早上有沒有收到、沒東西時有沒有安靜；
    `/remind_add` 那一行照打能不能用。`VerifyList.json`：`planner-repeat-tests`、`planner-io-tests`。

### 不要做

- 不自己排程、不發通知、不開背景工作；不寫對還沒定案的 SYNOX 介面的呼叫。
- 不做跟行事曆的雙向同步、不讀行事曆的資料檔、不 import 行事曆的模組。
- 不動 `packs/calendar`（它有自己在查的問題；它的畫面匯出 `.ics` 會失敗的事已經記在評估裡，**不是這張工作單的事**）。除了第 9 點的 `todo`，別的工具都不動。
- 不做時間軸、每個領域自己的欄、復原上一步、家人共用（v2）。
- 不在畫面上做上傳與 `.ics`／JSON 下載（SYNOX 不收）；畫面的匯出還是只有 CSV。
- 匯入不執行檔案內容、不連網、不讀這個人資料夾以外的路徑；檔名只收純檔名（有 `/`、`\`、`..` 的拒絕）。
- 不改 SYNOX、不改 `VERSION`、不 commit `dist/`、不簽章、不發版、不合併。不啟動真的 SYNOX、不開埠。
- 不放真的資料；測試用的 `.ics`／CSV 全部自己編（假的行程名、假的日期）。

## [安裝流程與環境確認]

需要 Python 3.11 以上、`git`；`node` 建議有。不需要任何祕密、token、金鑰。

```bash
python3 --version; node --version
mkdir -p ~/work && cd ~/work
git clone <這個 repo 的網址> SYNOX_Libs             # 已經有就跳過
SYNOX_URL=$(git -C SYNOX_Libs remote get-url origin | sed 's#SYNOX_Libs\(\.git\)\?$#SYNOX.git#')
git clone --branch dev "$SYNOX_URL" SYNOX          # SYNOX 只讀
python3 -m venv SYNOX/.venv
SYNOX/.venv/bin/pip install -e "./SYNOX[dev]"
export SYNOX_HOME="$PWD/SYNOX" SYNOX_SRC="$PWD/SYNOX/src" PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
PY="$SYNOX_HOME/.venv/bin/python"

cd ~/work/SYNOX_Libs
test -d packs/planner/app/js/views && test -f tests/test_planner_app.py && echo "前置 ok"
grep -n '"add"' "$SYNOX_HOME/src/synox/schedule/commands.py" | head -3     # 系統的 /remind_add、/schedule_add 還在（指令名與欄位照這個檔寫）
grep -rn "def notify\|def remind" "$SYNOX_HOME/src/synox/packs/loader.py"  # 記下來：有輸出＝SYNOX 可能已經有給工具的介面，寫進回報（照樣不要自己去接）
git config user.email                                                     # 要是 GitHub 的 noreply 位址
git fetch origin
git switch -c feat/planner-month-io origin/main    # 本機 worktree：git worktree add ../SYNOX_Libs-wt/planner-month-io -b feat/planner-month-io origin/main
"$PY" -m pytest -q 2>&1 | tail -5                  # 基準
"$PY" -m pytest -q tests/test_planner.py tests/test_planner_app.py tests/test_todo.py 2>&1 | tail -2    # 要全綠
"$PY" scripts/public_check.py; "$PY" scripts/build.py --check              # 基準：結束碼都是 0
```

- Windows 的寫法見 `docs/HANDOFF.md` 5.8。用 worktree 時一定要設 `SYNOX_HOME` 與 `SYNOX_SRC`。
- 測試要寫檔的地方一律用 pytest 的 `tmp_path`（真的 SYNOX 的 fixture 會把資料放在那裡），不要碰系統暫存資料夾。

## [驗證清單集]

給驗證者（高水準模型）在合併前逐項做。每一項寫「過／沒過＋實際輸出的最後幾行」。**有一項沒過就不准合併**；沒過的與留下的問題列成清單回報。
在 repo 根目錄、交件的分支上跑；`BASE=origin/main`。指令裡的 `|` 就是管線。

1. **SYNOX 裝得進去（兩個工具）**
   ```bash
   "$PY" -m synox.sdk check packs/planner; echo "exit=$?"; "$PY" -m synox.sdk check packs/todo; echo "exit=$?"
   ```
   預期：兩個都「✅ 可以裝」、`exit=0`；planner 的報告看得到「寫自己的檔案」這個能力。
2. **宣告的值**
   ```bash
   "$PY" -c "import json;m=json.load(open('packs/planner/pack.json',encoding='utf-8'));a=m['web']['app'];print(m['version'],m['capabilities'],m['data_schema']['version'],sorted(m['callers']),m.get('provides'),'month' in a['reads'],[a['actions'].get(k) for k in ('note','note_rm','repeat')],a['exports'])"
   ```
   預期：`0.3.0-alpha.1 ['filesystem:own'] 1 ['export', 'import', 'purge'] ['planner.dated'] True ['WRITE', 'WRITE', 'WRITE'] ['items_csv']`
3. **資料版本沒有偷偷改**
   ```bash
   grep -n "^def migrate_" packs/planner/migrations.py; "$PY" -m pytest -q tests/test_planner.py -k "schema_matches or migrate_0_to_1"
   ```
   預期：只有 `migrate_0_to_1`；`2 passed`。
4. **前兩個階段的測試照樣過、期望沒被改**
   ```bash
   git diff $BASE...HEAD -- tests/test_planner.py tests/test_planner_app.py | grep -E "^-\s*(assert|def test_)" | head; "$PY" -m pytest -q tests/test_planner.py tests/test_planner_app.py 2>&1 | tail -2
   ```
   預期：`grep` 沒有輸出（沒有刪掉或改掉既有的斷言）；全部 passed。
5. **重複規則**
   ```bash
   "$PY" -m pytest -q tests/test_planner_repeat.py 2>&1 | tail -2
   ```
   預期：全部 passed、≥ 20 條（表格式展開後）。打開測試確認有：每月 31 號遇到小月、2/29 遇到平年、跨年、`until` 當天、`after=done`。
6. **做完才產生下一次**
   ```bash
   "$PY" -m pytest -q tests/test_planner_repeat.py -k "rolls_to_next_and_keeps_id or overdue_repeat_is_one_item"
   ```
   預期：`2 passed`。
7. **匯出再匯入資料不變、重複匯入不會變兩份**
   ```bash
   "$PY" -m pytest -q tests/test_planner_io.py -k "roundtrip_is_identical or import_twice_adds_nothing or preview_writes_nothing or never_changes_existing"
   ```
   預期：`4 passed`。
8. **`.ics` 的邊界**
   ```bash
   "$PY" -m pytest -q tests/test_planner_io.py -k "ics_"
   ```
   預期：三條都 passed（行事曆匯出的檔匯得進來、看不懂的規則有報告、帶時區的有換算並報告）。
9. **匯入是安全的**
   ```bash
   "$PY" -m pytest -q tests/test_planner_io.py -k "broken_file or too_big or human_only"
   grep -rnE "\b(eval\(|exec\(|__import__|importlib|subprocess|pickle|socket|requests|urllib|open\()" packs/planner | grep -v "^packs/planner/pack.py"
   ```
   預期：`3 passed`；`grep` 沒有輸出（讀寫檔只在 `pack.py`，`engine/` 只處理文字）。
10. **讀寫檔只在自己的資料夾**
    ```bash
    grep -n "open(\|os\.\(remove\|listdir\|path\)" packs/planner/pack.py; grep -c "path_of(user" packs/planner/pack.py; grep -n "tempfile\|gettempdir\|pack\.path(" packs/planner/pack.py
    ```
    預期：每一個 `open(`／`os.remove` 的路徑都來自 `pack.path_of(user, …)`（人工對一遍）；第三個 `grep` 沒有輸出。
11. **匯出不留檔、CSV 防公式**
    ```bash
    "$PY" -m pytest -q tests/test_planner_io.py -k "leaves_no_file_behind or formula_cells"
    ```
    預期：`2 passed`。
12. **早報與提醒**
    ```bash
    "$PY" -m pytest -q tests/test_planner.py -k "digest_is_silent or digest_via_real_synox or remind_hint_line"
    grep -rn "pack\.remind\|pack\.notify\|synox\.schedule\|synox\.notify" packs/planner
    ```
    預期：`3 passed`；`grep` 沒有輸出（沒有碰還沒定案或不在合約裡的介面）。
13. **紀錄串、月曆、出口**
    ```bash
    "$PY" -m pytest -q tests/test_planner.py -k "notes_thread or month_view_shows or dated_read_matches"
    ```
    預期：`3 passed`。
14. **畫面的新動作有對等測試**
    ```bash
    "$PY" -m pytest -q tests/test_planner_app.py -k "every_action_matches" -v 2>&1 | tail -3; "$PY" -m pytest -q tests/test_apps_common.py -k planner
    ```
    預期：passed；打開測試確認迴圈涵蓋 `note`、`note_rm`、`repeat`。
15. **月曆畫面的規則**
    ```bash
    test -f packs/planner/app/js/views/month.js && echo ok
    grep -rnE "fetch\(|XMLHttpRequest|setInterval|innerHTML|localStorage|sessionStorage|https?://" packs/planner/app
    "$PY" -m pytest -q tests/test_planner_app.py -k "app_files_follow or only_uses_tokens or app_js_parses"
    ```
    預期：`ok`；`grep` 沒有輸出；測試 passed（沒有 `node` 時 JS 語法那條 skipped，要寫進回報）。
16. **`todo` 只增不改**
    ```bash
    git diff $BASE...HEAD -- tests/test_todo.py | grep -E "^-\s*(assert|def test_)" | head; "$PY" -m pytest -q tests/test_todo.py 2>&1 | tail -2
    "$PY" -c "import json;m=json.load(open('packs/todo/pack.json',encoding='utf-8'));print(m['version'],m['capabilities'])"
    ```
    預期：`grep` 沒有輸出；全部 passed；印出 `0.1.4-alpha.1 ['filesystem:own']`。（這一點被決定跳過時：`git diff --stat $BASE...HEAD -- packs/todo` 沒有輸出，並在回報裡寫明。）
17. **沒動別的工具（尤其行事曆）與發佈用的檔**
    ```bash
    git diff --stat $BASE...HEAD -- packs ':!packs/planner' ':!packs/todo'; git diff --name-only $BASE...HEAD | grep -E "^(VERSION|dist/|scripts/links\.py)"
    ```
    預期：都沒有輸出。
18. **全套測試沒有比基準多壞**
    ```bash
    "$PY" -m pytest -q 2>&1 | tail -3
    ```
    預期：failed ≤ 基準；passed ≥ 基準＋新增的。
19. **repo 的規定、隱私、共用程式、公開頁**
    ```bash
    "$PY" scripts/build.py --check; echo "exit=$?"; "$PY" scripts/public_check.py; echo "exit=$?"; "$PY" scripts/sync_shared.py --check; echo "exit=$?"; "$PY" scripts/build_site.py --check; echo "exit=$?"
    ```
    預期：四個都是 `exit=0`。
20. **測試資料是假的**
    ```bash
    ls tests/fixtures | grep -i planner; grep -rnE "@[a-z0-9-]+\.(com|tw|net)" tests/test_planner_io.py tests/fixtures 2>/dev/null | grep -v "example\."
    ```
    預期：測試用的檔案名看得出是編的；第二個沒有輸出。人工打開一個測試用的 `.ics`：行程名、日期都是編的。
21. **沒有半成品、commit 乾淨**
    ```bash
    grep -rnE "TODO|FIXME|XXX|NotImplemented|console\.log" packs/planner packs/todo tests/test_planner_repeat.py tests/test_planner_io.py
    git log $BASE..HEAD --format='%ae %ce' | sort -u
    git log $BASE..HEAD --format=%B | grep -nE "Users[\\/]|/home/|@[a-z0-9-]+\.(com|net|org|tw)" | grep -v "noreply"
    ```
    預期：第一個沒有輸出；第二個只有 noreply 位址；第三個沒有輸出。人工再看一次 commit 訊息。
22. **說明與待測清單**
    ```bash
    grep -n "schedule_add\|沒有加密\|plan_import" packs/planner/README.md | head -5; grep -c "remind__add" packs/planner/SKILL.md
    grep -n "planner-repeat-tests\|planner-io-tests" VerifyList.json; grep -c "排程板\|planner" HumanTestList.md
    ```
    預期：README 有早報怎麼掛、匯出沒有加密的提醒、匯入的步驟；`SKILL.md` 有「提醒我 → `remind__add`」；兩份清單都有新的項目。
23. **對照設計** 人工：拿設計 §6 表裡「階段 3」的每個指令，在 `"$PY" -m pytest -q tests/test_planner.py -k command_set_matches_the_design` 那條測試的名單裡找到它，並確認程度一樣。
    預期：`note`、`note_rm`、`repeat`、`month`、`remind`、`digest`、`export`、`import` 都在；測試 passed。

## [交回]

回報（PR 說明或給主 session 的訊息）：

1. 分支名與每個 commit（雜湊＋一行說明）。
2. 測試：基準與交件時的數字（passed／skipped／failed）、skipped 的原因；兩個工具 `synox.sdk check` 的最後幾行；`public_check.py` 的結果。
3. 驗證清單 1–23 逐項的結果。
4. `.ics` 支援到哪、哪些寫法看不懂（列出來）；重複規則跟設計不一樣的地方。
5. 環境確認那一步看到的事：SYNOX 有沒有出現給工具用的提醒或通知介面。
6. 第 9 點（`todo` 的匯出）做了還是照決定跳過。
7. 寫進 `HumanTestList.md` 的真機驗收清單。
8. 要維護者決定的事（一件一題、附選項與建議）。

收尾：只 commit 在自己的分支。**本機 worktree：不推送、不合併**，主 session 驗收後 `git merge --no-ff` 並收掉 worktree。
**雲端 session：push 自己的分支、對 `main` 開 PR**，不合併。都不發版、不簽章、不改 `VERSION`。
