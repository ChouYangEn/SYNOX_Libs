# ✅ todo（待辦）

> **0.2.0-alpha.1：alpha（尚未實機驗證）**——原本另外一個「✅ Todoist」工具併進來了：同一組 `/todo` 指令，預設存在這台電腦，
> 也可以改成讀寫你自己的 Todoist。只在這個 repo 的自動測試（假的 Todoist）裡跑過，還沒對真的 Todoist、真的 SYNOX 網頁試過。

| 指令 | 做什麼 |
|---|---|
| `/todo <內容>` | 加一項：`/todo !! 繳電費 明天 #家事 @電話`（`!` 重要、`!!` 很重要；`#專案`、`@標籤`；到期寫在句子裡） |
| `/todo_list [all\|today\|overdue\|#標籤\|@標籤]` | 不寫＝還沒做完的；每行最前面是編號 `[3]` |
| `/todo_done <編號>` | 打勾完成（Todoist 的重複待辦會排到下一次） |
| `/todo_due <編號> <到期>` | 改期：`/todo_due 3 下週一`；`/todo_due 3 無` 拿掉到期 |
| `/todo_rm <編號>` | 刪掉一項（⚠️ 救不回來：AI 要做會先送確認卡） |
| `/todo_clear_done` | 清掉全部已完成的（⚠️ 同上；用 Todoist 時不用清） |
| `/todo_tags` | 有哪些標籤（用 Todoist 時：專案與標籤） |
| `/todo_set [backend=local\|todoist]` | 待辦存在哪；不寫＝看現在的設定（只有你自己打，AI 不能用） |

- 到期跟行事曆同一套中文日期（明天、下週一、11/20、15號、下午3點…）；只寫時間＝今天。用 Todoist 時看不懂的寫法（`every monday`）原樣交給 Todoist。
- 清單排序：有期限的在前（越早越前）、同一天重要的在前；逾期的標 ⚠️。
- 網頁工具頁有「逾期／今天／之後」面板（`panel.html`，資料來自 `GET /today`；用 Todoist 時讀 Todoist）。

## 兩種存法

| | local（預設） | todoist |
|---|---|---|
| 存在哪 | 這台電腦：`data/todo.json.enc`（保管箱加密） | 你的 Todoist 帳號（手機 App、別的裝置都看得到） |
| 連網 | 不連 | 只連 `https://api.todoist.com/api/v1`（官方 API v1，只用 `requests`） |
| 編號 `[3]` | 加的時候配、永遠不變 | SYNOX 給的短號：第一次看到那個任務就配一個，之後不變 |

### 改用 Todoist（約 1 分鐘）

1. Todoist 網頁版 → 頭像 → 設定 → 整合 → 開發者，複製「API token」。
2. SYNOX 網頁的工具頁（✅ 待辦）按 **🔌 連接**，貼進「Todoist API token」（或在跑 SYNOX 的電腦打 `python -m synox connect todo`，輸入時不顯示）。
3. 跟 SYNOX 說：`/todo_set backend=todoist`（會先試一次 Todoist 收不收這個 token）。

改回：`/todo_set backend=local`。這台電腦裡原本的清單一直都在，不會自動搬到 Todoist，也不會被刪。
拔掉 token：工具頁「🔌 連接」清掉；要讓 token 完全失效，到 Todoist 同一頁按「重新產生」。

### 原本用「✅ Todoist」工具（todoist）的人

- 指令從 `/todoist…` 改成 `/todo…`（寫法、欄位一樣）：`/todoist_projects`、`/todoist_labels` → `/todo_tags`；`/todoist_token`、`/todoist_logout` → 網頁「🔌 連接」。
- **token 要重新填一次**：舊的存在 todoist 工具自己的保管箱（`data/todoist.json.enc`、`data/todoist.auth.json.enc`），
  SYNOX 的工具只讀得到自己的資料，待辦拿不到。照上面 1–3 做完，再到設定頁把舊的 todoist 工具移除（移除只是搬到 `packs/_removed/`，資料不動；
  可以之後自己刪掉那兩個檔）。Todoist 裡的待辦本身不受影響。
- 短號 `[3]` 會重新配（第一次 `/todo_list` 時）。

## 個人版與伺服器版（說實話版）

- 伺服器版每人一份（`data/users/<id>/todo.json.enc`、Todoist 的 token 在 `data/users/<id>/pack_secrets.json.enc`，用每個人自己的金鑰加密）；
  別人的指令、面板、AI 都看不到。成員也可以接**自己的** Todoist：token 只能在網頁「連接」填（不經聊天），別人與擁有者的指令都用不到。
- 但伺服器的管理者有主金鑰，**解得開每個人的資料**（包括 Todoist token）。不放心就用 local，或用個人版。
- 個人 API token 能讀寫**整個 Todoist 帳號**（Todoist 沒有更小的權限）。這個工具只做上面那幾件事；刪除一律要你按確認（AI 叫的時候）。
- 有 AI 時，AI 看得到它叫的指令回的那幾行（例如待辦標題）；token 永遠不會出現在回覆、AI 的工具結果、log。
- 個人版改成伺服器版時，舊資料不會自己搬（[ADR-0006](../../docs/adr/0006-personal-and-server-mode.md)）。
- `pack.json` 宣告 `capabilities: ["network"]`（只有 Todoist 用得到；local 不連網，測試會擋）、`access: member`（ADR-0006 第 4 節開給成員的條件都做了）。

## 給工程師

- `pack.py`：`install()` 裡每個指令先看 `backend(user)`（`key="settings"`），local 走 `pack.store.of(user)`，todoist 走 `Client`
  （API v1：`GET tasks`、`GET tasks/filter?query=`、`POST tasks`、`POST tasks/{id}`、`POST tasks/{id}/close`、`DELETE tasks/{id}`、`GET projects`、`GET labels`；
  分頁照 `next_cursor`，最多 10 頁×200；逾時 15 秒）。token 只用 `pack.secret("todoist_token", user)` 讀。
- 重要度對照：0／1／2 → Todoist `priority` 1／3／4（Todoist 的 4＝App 上的 P1）。
- 測試：`tests/test_todo.py`（本機用 `make_bot`；Todoist 用 `host_bot`＋假的 HTTP session `FakeTodoist`，不打真的 Todoist）。
- 日期解析是 `packs/_shared/zhdate.py` 的原樣複製（改正本、再跑 `scripts/sync_shared.py`）。
