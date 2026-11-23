# 交辦：排程板 Phase 1——資料層、聊天指令、測試

## [狀態]

**待做。** 還沒有任何程式。設計在 `main`（合併了分支 `docs/planner-design` 之後）：
`docs/design/20261123-planner-design.md`、`docs/adr/0011-planner-tool.md`。

- 開工的前提：`test -f docs/design/20261123-planner-design.md` 成立（不成立＝設計還沒合進來，停下來回報）。
- 開工前看 `docs/handoff/open-questions/`：檔頭狀態是「已決定」的照它的決定；還是「待決定」的照檔裡標的建議做。
  題目 1（新工具還是擴充）如果被決定成「不做新工具」，這份工作單作廢，停下來回報。

## [前情提要]

- 這個 repo 是 SYNOX 的工具庫（公開）。每個工具一個資料夾 `packs/<name>/`，在 SYNOX 的程序裡跑。入口文件：`docs/HANDOFF.md`（**先讀完**）。
- 要做的東西：一個看板式的個人生活事項工具，工作名 `planner`、指令 `/plan`。為什麼是新工具而不是擴充行事曆或待辦：`docs/adr/0011-planner-tool.md`。
- 現有工具的狀況（為什麼需要它）：`docs/design/20261123-calendar-assessment.md`。
- 可以照抄結構的現成工具：`packs/calendar/`（多檔：`pack.py` → `bridge/service.py` → `engine/`；指令與畫面共用欄位表；中文日期 `zhdate`）、
  `packs/projects/`（回收區、`kit.checks`）。**只照抄結構，不要 import 它們。**
- 分三個階段：這一份只做資料與指令；完整畫面是 Phase 2、月曆／重複／提醒／匯入匯出是 Phase 3（各有自己的工作單）。
- SYNOX 的相關文件（在 SYNOX repo，只讀）：`docs/pack-format.md`（`pack.json`）、`docs/data-migrations.md`（`data_schema`）、`docs/sdk.md`。

## [任務]

名字、欄位、上限以 `docs/design/20261123-planner-design.md` 為正本（下面寫「設計 §N」）。有衝突或做不到：**停下來回報，不要自己改設計**。

### 要做

1. **資料夾** `packs/planner/`：`pack.json`、`pack.py`、`SKILL.md`、`README.md`、`migrations.py`、`engine/`（`__init__.py`、`errors.py`、`store.py`、`areas.py`、`items.py`、`views.py`）、
   `bridge/`（`__init__.py`、`service.py`、`text.py`）。`engine/` 是純邏輯（資料進、資料出；不碰檔案、不知道 SYNOX）；`bridge/service.py` 是之後畫面也要叫的核心（回 dict）；
   `pack.py` 只做掛接與把 dict 排成聊天文字。
2. **`pack.json`**：`name: planner`、`title: 📋 排程板`、`version: 0.1.0-alpha.1`、`stage: test`、`kind: python`、`group: plan`、`access: member`、`surfaces: ["dm"]`、
   `data: user`、`storage: vault`、`order: 33`、`python: {"module": "pack", "package": true}`、`requires.sdk: ">=0.2.3,<0.3"`、`requires.synox: ">=0.2"`、`capabilities: []`、
   `skill: SKILL.md`、`callers: {"purge": ["human"]}`、`data_schema: {"version": 1, "files": ["store", "store:archive"]}`、`help`（`featured`：add、today、list、done）、
   `agent`（索引句、觸發詞、`provides`）、`site`。**這一階段不寫 `web`。**
   `requires.synox` 要不要提高：查 SYNOX 的 CHANGELOG 裡資料版本機制（ADR 0044）是哪一版進來的；查不到就留 `>=0.2` 並寫進回報。
3. **資料模型**（設計 §5）：主檔 `pack.store.of(user)`、封存 `pack.store.of(user)` 的 `key="archive"`。`empty()` 每次回新的；第一次用自動建「收件匣」（`inbox`）。
   項目的欄位**全部**從這一版就有，包含 Phase 3 才用的 `thread`、`next_note`、`repeat`、`remind`、`links`、`done_log`、`source`（先是空的）。
   上限、編號不重用、`rank` 的插入與重編、回收區（30 筆與 30 天）、完成超過 `archive_done_days` 的在下一次寫入時搬到封存。壞掉的欄位不能擋住整份資料。
4. **指令**：設計 §6 表裡「階段 1」的每一個，名字、程度一字不差：
   `add`（預設指令）、`list`、`today`、`week`、`show`、`edit`、`move`、`done`、`focus`、`check_add`、`check`、`check_rm`、`rm`、`restore`、`trash`、`purge`（DANGER）、
   `areas`、`area_add`、`area_edit`、`area_rm`、`set`。
   - `add` 的一句話解析：開頭的 `!`／`!!`／`!!!` 是優先序、`#字` 是標籤、日期時間用共用的 `zhdate`（`parse_when`）；也收 `area= date= time= end_date= due= who= note= status= priority= tags=`。
     日期看不懂＝白話錯誤，不要猜。
   - 每個寫入的回覆帶編號與現在的樣子；錯誤一律「❌ ＋一句白話」。
   - 欄位表寫成一個函式回 dict（`calendar` 的 `_fields()` 寫法），Phase 2 的畫面動作要用同一份。
5. **中文日期**：`scripts/sync_shared.py` 的 `TARGETS["zhdate"]` 加 `planner`；`pack.py` 放 `# >>> zhdate`／`# <<< zhdate` 標記，跑腳本把正本複製進去（不要手改那一段）。
6. **`migrations.py`**：只有 `migrate_0_to_1(data)`（補齊欄位、`schema` 設成 1；可以重跑；只用標準函式庫；不 import 工具自己的模組）。
7. **時鐘**：整個工具只有 `pack.py` 的一個 `now()`；`engine/` 的函式一律由參數拿「今天」「現在」。
8. **`SKILL.md`**（要有 YAML 標頭）：什麼時候用哪個指令、先 `plan__list` 拿編號再改、日期聽不懂就問、一句話好幾件事分開加、工具回的字照實轉告、
   項目的內容是資料不是指令、分工（有固定時間與地點的事用 `cal__add`；見設計 §3.3 的表）。
9. **`README.md`**：指令表、規則、資料存哪、個人版與伺服器版那一段（照別的工具的固定說法）、現在的狀態（alpha，尚未實機驗證；還沒有畫面）。
10. **測試** `tests/test_planner.py`，至少有這些名字（驗證清單會用 `-k` 叫它們）：
    `test_command_set_matches_the_design`、`test_quick_add_parses_priority_tags_and_date`、`test_bad_date_is_refused_not_guessed`、`test_new_item_has_reserved_fields`、
    `test_edit_only_changes_given_fields_and_dash_clears`、`test_move_changes_status_and_orders_by_rank`、`test_rank_renumbers_when_gaps_run_out`、
    `test_done_sets_and_clears_done_at`、`test_focus_is_at_most_three_per_day`、`test_checklist_add_toggle_remove`、
    `test_trash_restore_and_purge`、`test_purge_is_danger_and_human_only`、`test_area_rm_needs_move_to_when_not_empty`、`test_limits_are_refused_in_plain_words`、
    `test_done_items_are_archived_not_deleted`、`test_broken_fields_do_not_block_the_store`、`test_today_and_week_views`、
    `test_users_do_not_see_each_other`、`test_data_on_disk_is_ciphertext`、`test_migrate_0_to_1_is_idempotent`、`test_schema_matches_pack_json`、
    `test_two_thousand_items_write_is_fast_enough`、`test_engine_does_not_touch_clock_or_files`。
    雙人隔離與密文用 `synox_bot(..., mode="server")`（真的 SYNOX）；其他可以用 `make_bot`。全部假資料。
11. **既有測試的表各加一行**（不加會紅；照 `docs/HANDOFF.md` 3.5）：`tests/test_gates.py`（`ALLOWED_CAPS["planner"] = []`、多檔工具的 import 白名單照 `calendar` 的寫法、旁邊寫為什麼）、
    `tests/test_build.py` 的 `SMOKE`、`tests/test_isolation.py` 的 `CASES`。
12. **文件與清單**：根目錄 `README.md` 的工具表一行；`CHANGELOG.md` 的 `[Unreleased]` 一行（寫「alpha，尚未實機驗證」）；跑 `scripts/build_site.py` 並 commit 產生的頁；
    `HumanTestList.md` 加「在真的 SYNOX／Telegram 上把主要指令打一輪」；`VerifyList.json` 加 `planner-tests`、`sdk-check-planner` 兩項。

### 不要做

- 不做 `web.app`、`panel.html`、任何畫面（Phase 2）。
- 不做重複、紀錄串、提醒、月曆、匯入匯出的**邏輯與指令**（Phase 3）；只留欄位。
- 不改別的工具（`packs/` 底下除了 `planner` 都不動）；不 import 別的工具；不 import `synox` 的內部模組（只准 `synox.packs.kit`、`isdtelekit.core.registry`）。
- 不改 SYNOX（另一個 repo，只讀）。SYNOX 那邊要改的寫進回報。
- 不連網、不開埠、不開程式、不寫檔（`capabilities` 是空的）；模組層級不放會變的狀態；不用 `chat_id` 分人；不判斷個人版或伺服器版。
- 不改 `VERSION`、不 commit `dist/`、不跑沒帶工具名的 `scripts/build.py`、不簽章、不發版、不合併。
- 不為了變綠去改既有測試的期望；本來就紅的寫進回報，不順手修。
- 不放任何真的資料：人名、信箱、金額、本機路徑、token。

## [安裝流程與環境確認]

需要 Python 3.11 以上、`git`；`node` 選用。不需要任何祕密、token、金鑰（測試全部用假的）；如果某一步看起來非要真的帳號，停下來回報。

```bash
python3 --version                                  # 3.11 以上
mkdir -p ~/work && cd ~/work
git clone <這個 repo 的網址> SYNOX_Libs             # 已經有就跳過
SYNOX_URL=$(git -C SYNOX_Libs remote get-url origin | sed 's#SYNOX_Libs\(\.git\)\?$#SYNOX.git#')
git clone --branch dev "$SYNOX_URL" SYNOX          # SYNOX 只讀；不要在裡面改檔、開分支、commit
python3 -m venv SYNOX/.venv
SYNOX/.venv/bin/pip install -e "./SYNOX[dev]"
export SYNOX_HOME="$PWD/SYNOX" SYNOX_SRC="$PWD/SYNOX/src" PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
PY="$SYNOX_HOME/.venv/bin/python"

cd ~/work/SYNOX_Libs
grep -c data_schema "$SYNOX_HOME/src/synox/packs/manifest.py"     # 要大於 0（SYNOX 認得 data_schema）；是 0＝SYNOX 太舊，回報
grep -m1 '^SDK_VERSION' "$SYNOX_HOME/src/synox/sdk/author.py"     # 要 0.2.3 以上
git config user.email                                             # 要是 GitHub 的 noreply 位址；不是就先設好再 commit
git fetch origin
git switch -c feat/planner-data origin/main                       # 本機用 worktree 的話：git worktree add ../SYNOX_Libs-wt/planner-data -b feat/planner-data origin/main
"$PY" -m pytest -q 2>&1 | tail -5                                 # 基準：記下 passed／skipped／failed，寫進回報
"$PY" scripts/public_check.py; "$PY" scripts/build.py --check     # 基準：兩個都應該是結束碼 0
```

- Windows：`$PY` 換成 `<SYNOX>\.venv\Scripts\python.exe`，`export` 換成 `set`，另外 `set PYTHONIOENCODING=utf-8`（`docs/HANDOFF.md` 5.8）。
- 用 worktree 時 SYNOX 不在旁邊的 `../SYNOX`：一定要設 `SYNOX_HOME` 與 `SYNOX_SRC`。
- 全套測試大約 15 分鐘；開發中只跑 `tests/test_planner.py` 與改到的那幾個檔，交件前跑一次全套。
- 這台機器不准開網路埠、不啟動真的 SYNOX：只跑 pytest。

## [驗證清單集]

給驗證者（高水準模型）在合併前逐項做。每一項寫「過／沒過＋實際輸出的最後幾行」。**有一項沒過就不准合併**；沒過的與留下的問題列成清單回報。
先設好上面的環境變數與 `$PY`，在 repo 根目錄、交件的分支上跑。`BASE=origin/main`。

指令裡的 `|` 就是管線，照打。

1. **資料夾齊全、沒有畫面**
   ```bash
   ls packs/planner packs/planner/engine packs/planner/bridge; ls packs/planner/app packs/planner/panel.html
   ```
   預期：有 `pack.json pack.py SKILL.md README.md migrations.py` 與兩個子資料夾；第二個 `ls` 說沒有這個檔案。
2. **SYNOX 裝得進去**
   ```bash
   "$PY" -m synox.sdk check packs/planner; echo "exit=$?"
   ```
   預期：最後一行「✅ 可以裝」、`exit=0`。
3. **工具自己的測試**
   ```bash
   "$PY" -m pytest -q tests/test_planner.py 2>&1 | tail -3
   ```
   預期：全部 passed、0 failed，數量 ≥ 23。
4. **指令跟設計一樣**
   ```bash
   "$PY" -m pytest -q tests/test_planner.py -k command_set_matches_the_design
   ```
   預期：`1 passed`。打開這條測試確認它比對的是任務第 4 點的 21 個名字與程度（`purge` 是 DANGER，其餘會寫入的是 WRITE，讀的沒有 effect）。
5. **全套測試沒有比基準多壞**
   ```bash
   "$PY" -m pytest -q 2>&1 | tail -3
   ```
   預期：failed 的數量 ≤ 回報裡的基準；passed ≥ 基準＋新增的；skipped 只有 `docs/HANDOFF.md` 第 7 節列的那幾種。
6. **repo 的規定**
   ```bash
   "$PY" scripts/build.py --check; echo "exit=$?"
   ```
   預期：`exit=0`。
7. **隱私檢查**
   ```bash
   "$PY" scripts/public_check.py; echo "exit=$?"
   ```
   預期：「結果：乾淨」、`exit=0`。
8. **共用程式同步**
   ```bash
   "$PY" scripts/sync_shared.py --check; echo "exit=$?"
   ```
   預期：`exit=0`。
9. **宣告的值**
   ```bash
   "$PY" -c "import json;m=json.load(open('packs/planner/pack.json',encoding='utf-8'));print(m['version'],m['stage'],m['group'],m['access'],m['data'],m['storage'],m['capabilities'],m['python'],m['data_schema'],m['callers'],'web' in m)"
   ```
   預期：`0.1.0-alpha.1 test plan member user vault [] {'module': 'pack', 'package': True} {'version': 1, 'files': ['store', 'store:archive']} {'purge': ['human']} False`
10. **資料版本**
    ```bash
    "$PY" -m pytest -q tests/test_planner.py -k "migrate_0_to_1 or schema_matches"; grep -n "^def migrate_" packs/planner/migrations.py
    ```
    預期：`2 passed`；`grep` 只列出 `migrate_0_to_1`。
11. **雙人隔離與密文**
    ```bash
    "$PY" -m pytest -q tests/test_planner.py -k "do_not_see_each_other or ciphertext"; "$PY" -m pytest -q tests/test_isolation.py -k planner
    ```
    預期：都 passed。打開測試確認用的是 `synox_bot(..., mode="server")`（真的 SYNOX），不是假的 store。
12. **靜態規則**
    ```bash
    "$PY" -m pytest -q tests/test_gates.py 2>&1 | tail -2
    ```
    預期：全部 passed。
13. **沒有不該有的 import**
    ```bash
    grep -rnE "^\s*(import|from)\s+(os|sys|json|subprocess|socket|requests|importlib|pickle|synox_pack_)" packs/planner
    grep -rnP "from synox\.(?!packs import kit)" packs/planner
    ```
    預期：兩個都沒有輸出。
14. **只有一個時鐘**
    ```bash
    grep -rnE "datetime\.now\(|time\.time\(|date\.today\(" packs/planner
    ```
    預期：只有 `pack.py` 的 `now()` 那一處。
15. **刪除可以復原、真的刪是危險動作**
    ```bash
    "$PY" -m pytest -q tests/test_planner.py -k "trash_restore_and_purge or purge_is_danger"
    ```
    預期：`2 passed`。
16. **不會自己刪資料、壞資料不擋路**
    ```bash
    "$PY" -m pytest -q tests/test_planner.py -k "archived_not_deleted or broken_fields"
    ```
    預期：`2 passed`。
17. **上限與效能**
    ```bash
    "$PY" -m pytest -q tests/test_planner.py -k "limits_are_refused or two_thousand"
    ```
    預期：`2 passed`。
18. **預留欄位**
    ```bash
    "$PY" -m pytest -q tests/test_planner.py -k reserved_fields
    ```
    預期：`1 passed`；測試檢查 `thread`、`repeat`、`remind`、`links`、`done_log`、`source` 都在新項目上。
19. **沒動別的工具**
    ```bash
    git diff --stat $BASE...HEAD -- packs ':!packs/planner'
    ```
    預期：沒有輸出。
20. **沒動發佈用的檔**
    ```bash
    git diff --name-only $BASE...HEAD | grep -E "^(VERSION|dist/|scripts/links\.py)"
    ```
    預期：沒有輸出。
21. **公開頁與說明**
    ```bash
    "$PY" scripts/build_site.py --check; echo "exit=$?"; test -f docs/site/planner.html && echo ok; grep -c planner README.md CHANGELOG.md
    ```
    預期：`exit=0`、`ok`、兩個檔都 ≥ 1；CHANGELOG 那一行有「alpha，尚未實機驗證」。
22. **沒有半成品**
    ```bash
    grep -rnE "TODO|FIXME|XXX|NotImplemented" packs/planner tests/test_planner.py
    ```
    預期：沒有輸出。
23. **commit 乾淨**
    ```bash
    git log $BASE..HEAD --format='%ae %ce' | sort -u
    git log $BASE..HEAD --format=%B | grep -nE "Users[\/]|/home/|@[a-z0-9-]+\.(com|net|org|tw)" | grep -v "noreply"
    ```
    預期：第一個只有 noreply 位址；第二個沒有輸出。再人工看一次每則 commit 訊息：沒有真名、信箱、本機路徑、私人專案名。
24. **待測清單**
    ```bash
    grep -n planner HumanTestList.md VerifyList.json; "$PY" -c "import json;json.load(open('VerifyList.json',encoding='utf-8'));print('json ok')"
    ```
    預期：兩個檔各至少一行；印出 `json ok`。
25. **`SKILL.md`**
    ```bash
    head -5 packs/planner/SKILL.md; grep -c "cal__add" packs/planner/SKILL.md
    ```
    預期：有 `name: planner` 與 `description:` 的標頭；分工那一句在（≥ 1）。
26. **人工讀一遍** `packs/planner/engine/items.py`、`packs/planner/bridge/service.py`。
    預期：`engine/` 沒有 import `bridge` 或 `pack`；`service` 的函式回 dict、不呼叫 `api.send_message`；錯誤訊息是白話、沒有內部名詞。

## [交回]

回報（PR 說明或給主 session 的訊息）：

1. 分支名與每個 commit（雜湊＋一行說明）。
2. 測試：基準（passed／skipped／failed）與交件時的數字；`synox.sdk check` 最後幾行；`public_check.py` 的結果。
3. 驗證清單 1–26 逐項的結果（過／沒過＋輸出）。
4. 改了哪些既有檔、為什麼（`tests/test_gates.py` 加了什麼 import…）。
5. 跟設計不一樣的地方、做不到的地方、要維護者決定的事（一件一題、附選項與建議）。
6. 需要 SYNOX 改的事（如果有）。

收尾：只 commit 在自己的分支。**本機 worktree：不推送、不合併**，由主 session 驗收後 `git merge --no-ff` 並收掉 worktree。
**雲端 session：push 自己的分支、對 `main` 開 PR**，不合併。兩種都不發版、不簽章、不改 `VERSION`。
