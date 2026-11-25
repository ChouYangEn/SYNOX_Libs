# R4：畫面匯出（web.app.exports）開放 text/html 與 image/svg+xml

- 狀態：**待 SYNOX 決定**（2026-11-25 提出；還沒有人做）
- 給誰：SYNOX 的維護線（這個 repo 不改 SYNOX；這是要寫進 PR 說明的需求）
- 誰需要：日記工具（`diary`）
- 不擋什麼：日記沒有它也能用，只是少一個功能（見「目前的繞法」）

## 日記需要什麼、為什麼

使用者想在畫面上直接下載排好版的那一頁（HTML）與卡片（SVG）。現在畫面匯出只收 `text/csv`。

## 目前的繞法（日記沒被擋住，只是降級）

畫面不給下載；輸出走聊天的 `export`、整本備份走 `export_all`。卡片（SVG）本身預設不顯示。

## 驗收（SYNOX 的介面要能做到什麼）

- `web.app.exports` 的 MIME 白名單加入 `text/html`、`image/svg+xml`。
- 下載的檔案必須以附件方式送出（`Content-Disposition: attachment`）、不在 SYNOX 的來源內渲染，避免工具產生的 HTML 在 SYNOX 網域執行。
- 沿用現有的單檔大小上限（目前 512 KB）；超過就明確報錯。
- 不放寬畫面本身的 CSP。

## 日記在哪裡用到它

CONTRACT §12（平台限制表）與畫面說明「匯出（`web.app.exports`）：這一版沒有」（約第 984 行）；對應 `export` 指令。有了之後在 `pack.json` 加 `web.app.exports`。
