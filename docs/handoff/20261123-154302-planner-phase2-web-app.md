# 交辦：排程板 Phase 2——完整的網頁畫面（看板、清單、今日）

## [狀態]

**待做，前置還沒完成。** 要先有 Phase 1（`packs/planner` 0.1.0-alpha.1：資料層與聊天指令）合進 `main`。

- 開工的前提（兩條都要成立，不成立就停下來回報）：
  `test -f packs/planner/bridge/service.py` 與 `test -f docs/design/planner/screens.md`。
- 開工前看 `docs/handoff/open-questions/`：「已決定」的照決定；「待決定」的照檔裡標的建議。
- 開工前問維護者一件事：**行事曆與記帳的完整畫面曾經有「打不開」的紀錄，查出原因了沒有？** 有結論＝照結論避開同樣的原因並寫進回報；
  還沒有結論也可以開工，但回報裡要寫「這個風險還在、排程板的畫面可能一樣中」。

## [前情提要]

- 這個 repo 是 SYNOX 的工具庫（公開）。入口文件 `docs/HANDOFF.md`（**先讀完**，尤其 3.4 多檔工具、3.6 面板、第 6 節規則）。
- 排程板是看板式的個人生活事項工具。設計：`docs/design/20261123-planner-design.md`（下面寫「設計 §N」）；決定：`docs/adr/0011-planner-tool.md`。
- **畫面的設計已經有了**：`docs/design/planner/wireframe.html`（用瀏覽器打開；假資料）、`docs/design/planner/screens.md`（每個控制項叫哪個指令——這份是正本）、
  `docs/design/planner/README.md`（線框圖跟真的畫面不一樣的地方）。
- 工具怎麼附完整畫面：這個 repo 的 `docs/adr/0003-tool-apps-and-money-app.md` 第 1 節；SYNOX 的 `docs/tool-apps.md`（給寫工具的人）、`docs/apps-api.md`（伺服器的合約）。
- 可以照抄結構的現成畫面：`packs/calendar/app/`（`js/api.js` 轉接 `SynoxApp`、`js/dom.js` 只用 `textContent`、`js/main.js` 分頁與對話框、回到分頁才重抓）。
  **不要照抄它的 `style.css` 開頭**：它在 `:root` 重新定義了共用的顏色，那是要避免的。
- 已知的坑（已查證）：SYNOX 的工具畫面**只收 `text/csv` 的匯出**。行事曆的畫面匯出 `.ics` 在真的 SYNOX 會回 500，因為它的測試只直接叫函式、沒有經過 SYNOX。
  所以這一階段的匯出測試**一定要經過真的 SYNOX 的測試用戶端**。

## [任務]

### 要做

1. **`pack.json`**：`version` → `0.2.0-alpha.1`、`stage` → `alpha`；加 `web`：
   `panel: panel.html`、`api: ["GET /today"]`、`app`＝`entry: app/index.html`、`root: app`、`title: 排程板`、`kit: 1`、`remote: true`、
   `reads: ["meta", "board", "items", "item", "today", "week", "trash"]`、
   `actions`＝Phase 1 每個會寫入的指令同名同程度（`add edit move done focus check_add check check_rm rm restore area_add area_edit area_rm set` 是 `WRITE`，`purge` 是 `DANGER`）、
   `exports: ["items_csv"]`。`web.app` 不准有別的鍵。`month`、`note`、`repeat` 是 Phase 3，這裡不放。
2. **`pack.py`**：在 `if hasattr(pack, "app_read"):` 裡登記讀、動作、匯出（舊的 SYNOX 沒有這個介面時指令照樣能用）。
   - 動作一律：`kit.check_values(欄位表, values)` → 有缺或有錯丟 `kit.AppError` → 叫 `bridge/service.py` 同一個函式 → 回 dict。欄位表是 Phase 1 那一份，**不准另寫一份比較鬆的**。
   - 讀：設計 §8.2 的表。日期的字（`when`、`due_label`、`late`、`checks`）在伺服器算好；讀的參數只有篩選條件。
   - `purge` 給 `describe`（確認框的那一句：「清空回收區的 N 筆？清了不能復原。」）。
   - 匯出 `items_csv`：欄位照設計 §9.3；一律用 `kit.csv_bytes`；`kit.Download(檔名, "text/csv; charset=utf-8", 位元組)`。
   - 小面板的 `pack.web_route("today", …)`：今天排的、逾期幾件、焦點；只回這個人自己的。
3. **`app/`**（檔案照設計 §8.3）：`index.html`、`style.css`、`js/main.js api.js dom.js state.js drag.js`、`js/views/board.js list.js today.js item.js`。
   - 入口頁第一個 `<script>` 是 `<script src="/_synox/kit.js"></script>`，並載入 `/_synox/kit.css`；沒有內嵌的 `<script>…</script>`、沒有 `style=`、沒有 `on…=` 屬性。
   - JS 裡不准出現：`fetch(`、`XMLHttpRequest`、`sendBeacon`、`WebSocket`、`setInterval`、`innerHTML`、`/api/`、`cookie`、`sessionStorage`、`localStorage`、`serviceWorker`、
     `location.href`、`location.assign`、`location.replace`、`window.open`、`127.0.0.`、任何 `http://`／`https://`。讀、做、匯出只經 `SynoxApp.read／act／download`。
   - 三個檢視＋項目細節，行為照 `docs/design/planner/screens.md` 第 0、1、2、4、5、6 節。篩選（領域、標籤、負責人、要不要顯示完成的）三個檢視共用。
   - 不輪詢：進頁、切檢視、做完動作、回到這個分頁（`visibilitychange`）才重抓。
   - **每個拖曳都有不用拖的做法**（卡片上的「移到…」選單）。手機（720px 以下）看板一次一欄。
   - 手機入口（`ctx` 的 `remote` 是 true）：`purge` 與匯出顯示成不能按並寫原因。伺服器版的匯出照 `ctx.exports` 給的原因顯示。
   - 畫面上放一句提示「想請 SYNOX 幫你排，回到聊天說…」；**不做任何叫 AI 的按鈕**。
   - 畫面上的字是白話繁體中文；不出現 port、session、token、API 這類詞。
4. **外觀**（設計 §8.4）：只用共用樣式的 token（`--bg --surface --line --text --muted --accent --accent-ink --ok --warn --bad --ok-soft --warn-soft --bad-soft --accent-soft`）。
   **`style.css` 不准在 `:root`（或任何地方）重新定義這些名字**；排程板自己的顏色只取 `--pl-` 開頭的名字，值一律 `var(--token, 後備值)`；
   寫死的色碼只能出現在 `var(…, #xxxxxx)` 的後備位置，而且有深色的那一份。領域的顏色用 class（`c1`–`c8`），資料裡存的是代號。
5. **無障礙**（設計 §8.6）：分頁 `role="tablist"`；欄是有標題的區塊；細節是對話框（焦點進去、`Esc` 關、關了回原本那張卡）；動作做完 `aria-live` 念一句；
   可以點的東西至少 44×44px；顏色不單獨表示意思；尊重 `prefers-reduced-motion`。
6. **`panel.html`**：照 `docs/HANDOFF.md` 3.6（只准 `fetch("api/today")` 這一種相對網址、`textContent`、不載外部資源、讀不到要顯示狀態碼）。
7. **測試** `tests/test_planner_app.py`，至少有這些名字：
   `test_every_action_matches_its_command_result`（對每個動作：一個 bot 打指令、另一個用畫面動作送同一組值、同一個假的「現在」，兩邊存下來的資料相同）、
   `test_field_errors_are_the_same_sentences`、`test_reads_have_the_documented_shapes`、`test_purge_needs_confirmation_and_describes_itself`、
   `test_real_synox_screen_two_members_are_isolated`、`test_csv_export_through_real_synox_personal`（**經 `AppClient.export`**：開頭是 BOM、表頭對、筆數等於同樣篩選的 `items`、
   備註是 `=1+1` 的那一筆前面多了 `'`）、`test_csv_export_refused_in_server_mode`、`test_remote_cannot_purge_or_export`、`test_old_synox_without_app_still_has_commands`、
   `test_app_files_follow_the_rules`、`test_app_js_parses`（沒有 `node` 就跳過）、`test_style_only_uses_tokens_with_fallbacks`（`style.css` 裡的色碼只出現在 `var(…, #…)` 裡、
   沒有重新定義共用 token）、`test_fallback_colors_have_enough_contrast`（後備色對底色 ≥ 4.5:1，淺色深色都算）、`test_panel_route_and_relative_url`。
   用 SYNOX 的 `synox.web.apps.testing`（`AppClient`、`FakeListen`；不開埠）。
8. **既有測試**：`tests/test_apps_common.py` 的 `test_there_is_at_least_one_app` 那份名單加 `planner`（照字母順序）；其餘自動涵蓋。
9. **文件與清單**：`packs/planner/README.md` 加「完整畫面」一節（怎麼開：到 SYNOX 網頁的工具頁按「打開」；**不印網址、不寫「書籤」**）；`SKILL.md` 不用提畫面；
   `CHANGELOG.md` 一行；跑 `scripts/build_site.py`；`HumanTestList.md` 加真機驗收（見下）；`VerifyList.json` 加 `planner-app-tests`。
10. **`HumanTestList.md` 要加的幾條**（agent 自己做不了，只能記下來）：電腦瀏覽器把三個檢視與細節各操作一輪；拖曳能不能用；手機（真機或 390px）三個檢視與「移到…」選單；
    深色模式下每個檢視的對比；匯出 CSV 用試算表打開中文不亂碼；Telegram 加一項之後回到畫面有沒有出現。

### 不要做

- 不做月曆檢視、時間軸、紀錄串、重複、提醒、匯入、`.ics` 或 JSON 匯出（Phase 3）。
- 不改指令的行為與欄位（Phase 1 的測試一個字都不改就要過）；畫面需要而指令沒有的東西＝停下來回報，不要開「只有畫面能做」的路。
- 不在畫面裡自己連線、存東西到瀏覽器、輪詢、送「人還在」的訊號。
- 不自己寫 CSV、不自己寫下載與確認框（都是 SYNOX 共用元件的）。
- 不改別的工具、不改 SYNOX、不改 `VERSION`、不 commit `dist/`、不簽章、不發版、不合併。
- **不啟動真的 SYNOX、不開瀏覽器、不開任何網路埠**：只跑 pytest。真的畫面由維護者照 `HumanTestList.md` 驗。
- 不放真的資料；畫面裡的範例字用假的。

## [安裝流程與環境確認]

需要 Python 3.11 以上、`git`；`node` 建議有（沒有的話 JS 語法那條測試會跳過，要寫進回報）。不需要任何祕密、token、金鑰。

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
test -f packs/planner/bridge/service.py && test -f docs/design/planner/screens.md && echo "前置 ok"
test -f "$SYNOX_HOME/src/synox/web/apps/testing.py" && echo "有工具畫面的測試用戶端"
grep -n "^EXPORT_TYPES" "$SYNOX_HOME/src/synox/web/apps/site.py"   # 記下來：現在應該只有 text/csv
git config user.email                                             # 要是 GitHub 的 noreply 位址
git fetch origin
git switch -c feat/planner-app origin/main                        # 本機 worktree：git worktree add ../SYNOX_Libs-wt/planner-app -b feat/planner-app origin/main
"$PY" -m pytest -q 2>&1 | tail -5                                 # 基準
"$PY" -m pytest -q tests/test_planner.py 2>&1 | tail -2           # Phase 1 的測試：要全綠（不綠就停下來回報）
"$PY" scripts/public_check.py; "$PY" scripts/build.py --check     # 基準：結束碼都是 0
```

- Windows 的寫法見 `docs/HANDOFF.md` 5.8。用 worktree 時一定要設 `SYNOX_HOME` 與 `SYNOX_SRC`。
- 全套測試大約 15 分鐘；開發中只跑 `tests/test_planner.py`、`tests/test_planner_app.py`、`tests/test_apps_common.py`、`tests/test_gates.py`。

## [驗證清單集]

給驗證者（高水準模型）在合併前逐項做。每一項寫「過／沒過＋實際輸出的最後幾行」。**有一項沒過就不准合併**；沒過的與留下的問題列成清單回報。
在 repo 根目錄、交件的分支上跑；`BASE=origin/main`。指令裡的 `|` 就是管線。

1. **SYNOX 裝得進去**
   ```bash
   "$PY" -m synox.sdk check packs/planner; echo "exit=$?"
   ```
   預期：「✅ 可以裝」、`exit=0`；報告裡看得到「完整的網頁畫面」與每個動作。
2. **Phase 1 的測試沒被改、照樣過**
   ```bash
   git diff --stat $BASE...HEAD -- tests/test_planner.py; "$PY" -m pytest -q tests/test_planner.py 2>&1 | tail -2
   ```
   預期：`diff` 沒有輸出（或只有新增的測試，沒有改既有的期望）；全部 passed。
3. **畫面的測試**
   ```bash
   "$PY" -m pytest -q tests/test_planner_app.py 2>&1 | tail -3
   ```
   預期：全部 passed；skipped 最多 1 條（沒有 `node` 時的 JS 語法）。
4. **每個動作跟指令的結果一樣**
   ```bash
   "$PY" -m pytest -q tests/test_planner_app.py -k "every_action_matches or same_sentences"
   ```
   預期：`2 passed`。打開第一條測試：迴圈跑的是 `pack.json` 的 `web.app.actions` 全部，不是手列的幾個。
5. **每個動作都有同名同程度的指令**
   ```bash
   "$PY" -m pytest -q tests/test_apps_common.py -k planner
   ```
   預期：planner 的三條都 passed。
6. **匯出經過真的 SYNOX**
   ```bash
   "$PY" -m pytest -q tests/test_planner_app.py -k "csv_export"; grep -n "client.export\|\.export(" tests/test_planner_app.py
   ```
   預期：`2 passed`；`grep` 看得到用的是測試用戶端的 `export`（不是直接叫 `app_exports[...]`）。
7. **手機入口的限制**
   ```bash
   "$PY" -m pytest -q tests/test_planner_app.py -k "remote_cannot or purge_needs_confirmation"
   ```
   預期：`2 passed`。
8. **雙人隔離（真的 SYNOX、伺服器版）**
   ```bash
   "$PY" -m pytest -q tests/test_planner_app.py -k two_members_are_isolated
   ```
   預期：`1 passed`。
9. **畫面檔的規則**
   ```bash
   grep -rnE "fetch\(|XMLHttpRequest|sendBeacon|WebSocket|setInterval|innerHTML|/api/|cookie|sessionStorage|localStorage|serviceWorker|location\.(href|assign|replace)|window\.open|127\.0\.0\.|https?://" packs/planner/app
   grep -nE "<script" packs/planner/app/index.html | head -3; grep -c 'href="/_synox/kit.css"' packs/planner/app/index.html
   grep -rnE '\sstyle="|\son[a-z]+="' packs/planner/app
   ```
   預期：第一個沒有輸出；第二個的第一行是 `<script src="/_synox/kit.js"></script>`、每個 `<script` 都有 `src=`、計數是 1；第三個沒有輸出。
10. **顏色只用 token**
    ```bash
    "$PY" -m pytest -q tests/test_planner_app.py -k "only_uses_tokens or enough_contrast"
    grep -nE "^\s*--(bg|surface|line|text|muted|accent|accent-ink|ok|warn|bad|ok-soft|warn-soft|bad-soft|accent-soft)\s*:" packs/planner/app/style.css
    grep -nE "#[0-9a-fA-F]{3,8}\b" packs/planner/app/style.css | grep -vE "var\(--[a-z0-9-]+,\s*#[0-9a-fA-F]{3,8}\)"
    ```
    預期：`2 passed`；兩個 `grep` 都沒有輸出（沒有重新定義共用的顏色；色碼只出現在後備位置）。
11. **不靠拖曳也能做完**
    ```bash
    grep -n "移到" packs/planner/app/js/views/board.js | head -3; grep -rn "aria-live" packs/planner/app | head -2; grep -rn 'role="tablist"\|role", "tablist"\|role: "tablist"' packs/planner/app | head -2
    ```
    預期：三個都有輸出。再人工讀 `board.js`：每張卡片都有「移到…」的選單，而且它跟拖曳叫的是同一個動作 `move`。
12. **手機排版**
    ```bash
    grep -n "@media" packs/planner/app/style.css; grep -n "min-height: 44px\|min-height:44px" packs/planner/app/style.css | head -3; grep -n "prefers-reduced-motion" packs/planner/app/style.css
    ```
    預期：有 `max-width: 720px` 的規則、有 44px 的最小高度、有 `prefers-reduced-motion`。
13. **不輪詢、不叫 AI**
    ```bash
    grep -rnE "setTimeout\(.*(read|render)" packs/planner/app/js; grep -rn "visibilitychange" packs/planner/app/js | head -2
    ```
    預期：第一個沒有「定時重抓」的寫法（提示訊息的計時不算）；第二個有。人工確認畫面上沒有任何會送訊息給 AI 的按鈕。
14. **面板**
    ```bash
    "$PY" -m pytest -q tests/test_planner_app.py -k panel_route; "$PY" -m pytest -q tests/test_gates.py tests/test_synox_integration.py 2>&1 | tail -2
    ```
    預期：都 passed。
15. **說明不印網址**
    ```bash
    grep -n "127.0.0\|書籤" packs/planner/README.md packs/planner/SKILL.md
    ```
    預期：沒有輸出。
16. **宣告的值**
    ```bash
    "$PY" -c "import json;m=json.load(open('packs/planner/pack.json',encoding='utf-8'));a=m['web']['app'];print(m['version'],m['stage'],a['kit'],a['remote'],sorted(a['reads']),a['exports'],a['actions']['purge'],sorted(set(a)-{'entry','root','title','kit','reads','actions','exports','remote'}))"
    ```
    預期：`0.2.0-alpha.1 alpha 1 True ['board', 'item', 'items', 'meta', 'today', 'trash', 'week'] ['items_csv'] DANGER []`
17. **全套測試沒有比基準多壞**
    ```bash
    "$PY" -m pytest -q 2>&1 | tail -3
    ```
    預期：failed ≤ 基準；passed ≥ 基準＋新增的。
18. **repo 的規定與隱私**
    ```bash
    "$PY" scripts/build.py --check; echo "exit=$?"; "$PY" scripts/public_check.py; echo "exit=$?"; "$PY" scripts/build_site.py --check; echo "exit=$?"
    ```
    預期：三個都是 `exit=0`。
19. **沒動別的工具與發佈用的檔**
    ```bash
    git diff --stat $BASE...HEAD -- packs ':!packs/planner'; git diff --name-only $BASE...HEAD | grep -E "^(VERSION|dist/|scripts/links\.py)"
    ```
    預期：都沒有輸出。
20. **沒有半成品、commit 乾淨**
    ```bash
    grep -rnE "TODO|FIXME|XXX|NotImplemented|console\.log" packs/planner tests/test_planner_app.py
    git log $BASE..HEAD --format='%ae %ce' | sort -u
    git log $BASE..HEAD --format=%B | grep -nE "Users[\\/]|/home/|@[a-z0-9-]+\.(com|net|org|tw)" | grep -v "noreply"
    ```
    預期：第一個沒有輸出；第二個只有 noreply 位址；第三個沒有輸出。人工再看一次 commit 訊息。
21. **待測清單**
    ```bash
    grep -c "排程板\|planner" HumanTestList.md; grep -n "planner-app-tests" VerifyList.json; "$PY" -c "import json;json.load(open('VerifyList.json',encoding='utf-8'));print('json ok')"
    ```
    預期：`HumanTestList.md` 至少多了任務第 10 點的那幾條；`VerifyList.json` 有那一項、是合法 JSON。
22. **對照畫面設計** 人工：拿 `docs/design/planner/screens.md` 每一張「控制項 → 指令」的表（第 0、1、2、4、5 節標「階段 2」或沒標階段的列），在 `app/js/` 裡找到對應的那一個 `act`／`read` 呼叫。
    預期：每一列都找得到；找不到的列出來。畫面上沒有設計裡沒有的寫入動作。

## [交回]

回報（PR 說明或給主 session 的訊息）：

1. 分支名與每個 commit（雜湊＋一行說明）。
2. 測試：基準與交件時的數字（passed／skipped／failed）；skipped 的原因；`synox.sdk check` 最後幾行；`public_check.py` 的結果。
3. 驗證清單 1–22 逐項的結果。
4. 「打不開」那張紀錄的結論是什麼、這次怎麼避開（或：還沒有結論，風險還在）。
5. 跟畫面設計不一樣的地方與原因；共用元件不夠用、想請 SYNOX 加的（對照 `docs/handoff/synox-requests/`）。
6. 寫進 `HumanTestList.md` 的真機驗收清單（維護者要照著做的）。

收尾：只 commit 在自己的分支。**本機 worktree：不推送、不合併**，主 session 驗收後 `git merge --no-ff` 並收掉 worktree。
**雲端 session：push 自己的分支、對 `main` 開 PR**，不合併。都不發版、不簽章、不改 `VERSION`。
這一版在維護者做完真機驗收之前一律是「alpha，尚未實機驗證」。
