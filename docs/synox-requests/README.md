# 給 SYNOX 的需求：日記工具（`diary`）

這些是**給 SYNOX 核心 repo 的需求單**，不是要在這個 repo 做的變更（這個 repo 不改 SYNOX）。
整理自 `docs/adr/0010-diary-blocks.md` §9 與 `packs/diary/CONTRACT.md` §12，每張一個檔，之後可以直接貼進給 SYNOX 的 PR 說明。

日記工具**沒有被擋住**：每張都寫了目前的繞法，這些需求只是讓日記少一點降級。

| 單 | 一句話 | 沒有之前 |
|---|---|---|
| [R1](20261125-r1-voice-image-to-text.md) | 語音、圖片先轉成文字再交給工具 | 只收文字 |
| [R2](20261125-r2-web-app-ask-ai.md) | 畫面可以請 AI 做一件事 | 標成「等整理」，到聊天說一句 |
| [R3](20261125-r3-web-app-action-send-file-to-chat.md) | 畫面的動作可以把檔案送到這個人的聊天【待實測】 | 「傳到 Telegram」只顯示怎麼做 |
| [R4](20261125-r4-web-app-export-html-svg.md) | 畫面匯出開放 `text/html`、`image/svg+xml` | 畫面不給下載 |
| [R5](20261125-r5-web-chat-receive-files.md) | 網頁聊天也收得到檔案 | 網頁上說「到 Telegram 拿」 |
| [R6](20261125-r6-structure-only-log-auditable.md) | log 只記結構不記內容，但仍可稽核 | 照 SYNOX 現在的 log |

自學家教（`course-teacher`）的需求也放這裡，編號接著排：

| 單 | 一句話 | 沒有之前 |
|---|---|---|
| [R7](20261202-r7-owner-set-pref-for-members.md) | 擁有者設一次、伺服器版每個成員的工具都讀得到的設定（類別鎖要用） | 類別鎖只對擁有者自己有效，成員不受保護 |

要上班嗎（`workday`）的需求：

| 單 | 一句話 | 沒有之前 |
|---|---|---|
| [R8](20261202-r8-telegram-photo-caption-to-ai.md) | Telegram 照片的說明文字（caption）跟圖一起交給對話 AI | 先說是誰、哪個月，再傳照片 |

記帳（`money`）的需求：

| 單 | 一句話 | 沒有之前 |
|---|---|---|
| [R9](20261210-r9-money-standalone-gaps.md) | 指令可以不回話、按鈕回呼、建議排程、給工具用的 AI 入口 | 回一句、文字選單、自己打 `/schedule_add`、對話 AI 照手冊寫 |

另有較早的跨工具需求在 `docs/handoff/synox-requests/`（S1、S2，與日記無關）。
