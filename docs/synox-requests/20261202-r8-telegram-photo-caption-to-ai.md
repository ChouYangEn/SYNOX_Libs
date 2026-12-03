# R8：Telegram 照片的說明文字（caption）跟圖一起交給對話 AI

- 狀態：**待 SYNOX 決定**（2026-12-02 提出；還沒有人做）
- 給誰：SYNOX 的維護線（這個 repo 不改 SYNOX；這是要寫進 PR 說明的需求）
- 誰需要：要上班嗎（`workday`）的照片班表；日記等其他會請 AI 看圖的用法也受惠
- 不擋什麼：`workday` v0 沒有它也能用（見「目前的繞法」）
- 對應：ADR `docs/adr/0018-workday-tool.md` 第 6 節；設計 `docs/design/20261202-workday-design.md` 第 16 節、第 18 節題目 3；
  調查 `docs/research/20261202-taiwan-workday.md` 第 8 節 P3、P4

## 要上班嗎需要什麼、為什麼

在 Telegram 傳照片時，順手寫在照片下面的字（例如「伴侶十二月的班表，第三列」）是最自然的說法。
但現在收訊只讀訊息的 `text`（vendor 的 `isdtelekit/telegram/updates.py`）；照片訊息的字在 `caption`，沒有被讀，
所以對話 AI 只拿到圖、使用者的話是空的。圖片又只在收到的那一輪（之後記憶裡只剩一句「原圖沒有保留」），
AI 回頭問「這是誰的」之後，使用者得把圖再傳一次。網頁對話沒有這個問題（圖與字本來就一起交）。

## 目前的繞法（降級，照實寫在 README 與 SKILL.md）

- 使用者**先說**是誰、哪個月、哪一列，**再傳**照片。
- AI 看得出月份、不知道是誰：交草稿時不填對象，工具在預覽上用按鈕問本人。

## 驗收（SYNOX 的介面要能做到什麼）

- Telegram 私訊傳一張帶 caption 的照片（或圖片檔）：這一輪對話 AI 同時拿到圖與 caption 的字，caption 當成使用者這一輪說的話。
- 沒有 caption 的照片照舊（字是空的）。
- 相簿（一次好幾張）：caption 只在其中一張上，跟整組圖算同一輪；做不到的話至少那一張的字不能丟。
- caption 開頭是 `/` 時怎麼算（當指令或當一般的話）由 SYNOX 決定，寫在文件裡。
- 一般文字訊息會過的檢查（長度、控制字元、未授權的人）caption 一樣要過；不因為有 caption 就多給任何權限。
- 主模型看不到圖、走「先描述再交給主模型」那條路時，caption 的字也要在。

## 要上班嗎在哪裡用到它

工具的程式不用改：AI 有了 caption，就填得出 `workday__roster_draft` 的 `who` 與 `month`。
改好之後把 `packs/workday/README.md`、`SKILL.md` 與 `docs/site-tools.json` 裡「先說再傳」那幾句改掉。
