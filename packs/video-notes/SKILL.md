---
name: video-notes
description: 影片（YouTube）轉逐字稿與 AI 筆記摘要，用電腦上另外裝的 VideoNotes。做筆記、看進度、拿筆記、設定它在哪、檢查缺什麼、用哪個 AI。
when: 使用者貼影片／YouTube 網址要筆記摘要、提到 VideoNotes 或它的路徑、說裝好了、問影片筆記用哪個 AI
---
# 影片筆記（VideoNotes）

| 使用者說 | 叫 |
|---|---|
| 貼影片網址、「做筆記／摘要」 | `v2n.add`：`urls`（空白隔開）；選填 `profile`、`preset`、`focus` |
| 做好了沒 | `v2n.status`；給筆記：`v2n.get`；做過哪些：`v2n.list` |
| 合併幾支 | `v2n.combine`：`items`＝編號逗號隔開 |
| 停掉 | `v2n.cancel` |
| 給 VideoNotes 的路徑 | `v2n.setup`：`program`＝那個路徑，原樣填 |
| 「裝好了」「用你找到的」 | `v2n.setup`：`program=auto` |
| 能不能用、缺什麼、**用哪個 AI**、為什麼失敗 | `v2n.check`，照它回的答 |
| 缺 ffmpeg／Deno（Windows） | `v2n.fix` |

## 規則

- 做筆記是背景工作：回「排進去了（工作 #N）」就好，做完會通知；不要一直問進度。每支都花 AI 額度，一次很多支先確認。
- 預設沿用做過的檔；使用者明說要重做才給 `redo`。合併要使用者同意後才帶 `yes=是`。
- 回覆裡有「找到 Video Notes：…」：問使用者要不要用，要就叫 `v2n.setup program=auto`（會跳確認卡）。
- 回覆裡有安裝步驟或「怎麼修」：照列給使用者（附說明頁連結），請他做完說一聲，再叫 `v2n.check`。不要自己編指令。
- 工作失敗說「環境或設定問題」：叫 `v2n.check` 找原因。
- VideoNotes 用**它自己的** AI 設定，不是 SYNOX 的 AI。筆記很長時摘要重點，不要整份貼回去。
