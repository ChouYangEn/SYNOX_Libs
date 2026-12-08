---
name: video-notes
description: 影片（YouTube）轉逐字稿與 AI 筆記摘要，用電腦上另外裝的 VideoNotes。做筆記、看進度、拿筆記、設定它在哪、檢查用哪個 AI。
when: 使用者貼影片／YouTube 網址要筆記摘要、提到 VideoNotes 或它的路徑、問影片筆記用哪個 AI
---
# 影片筆記（VideoNotes）

| 使用者說 | 叫 |
|---|---|
| 貼影片網址、「做筆記／摘要」 | `v2n.add`：`urls`（空白隔開）；選填 `profile`、`preset`、`focus` |
| 做好了沒 | `v2n.status`；給筆記：`v2n.get`；做過哪些：`v2n.list` |
| 合併幾支 | `v2n.combine`：`items`＝編號逗號隔開 |
| 停掉 | `v2n.cancel` |
| 給 VideoNotes 的 exe／資料夾路徑（例如 `…\VideoNotes….exe`） | `v2n.setup`：`program`＝那個路徑，原樣填；只填 program（會先請使用者按確認） |
| 能不能用、**用哪個 AI**、為什麼失敗 | `v2n.check`，照它回的「AI：…」那行答；VideoNotes 用**它自己的** AI 設定（它的 .env），不是 SYNOX 的 AI |

## 規則

- 做筆記是背景工作：回「排進去了（工作 #N）」就好，做完 SYNOX 會通知；不要一直問進度。每支都花使用者的 AI 額度，一次很多支先確認。
- 預設沿用做過的檔；使用者明說要重做才給 `redo`（`download`、`transcribe`、`notes`、`all`）。
- 合併要使用者同意後才帶 `yes=是`。
- 回覆說「還沒設定／找不到／檢查沒過」：把回覆裡的**說明頁連結**給使用者，說先照那頁裝好再回報；**不要叫使用者自己打路徑或指令**。使用者貼了路徑就直接 `v2n.setup`。
- 錯誤訊息有「怎麼辦」就照實轉告，不要猜指令。筆記很長時摘要重點，不要整份貼回去。
