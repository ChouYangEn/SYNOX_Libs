# 做成一頁、做成圖、換版型紙色

## 做成一頁：`diary__export`

使用者說「做成一頁」「給我今天這篇」「做成日記本內頁」。

- `diary__export`（`date`，或 `id`）：做成一頁 HTML ＋一張卡片 SVG，傳給使用者。
- **先給 HTML 與一句摘要**；卡片（圖）做不出來不擋、照實說一句就好。
- 改完內容再叫一次 `diary__export` 就是新的一頁。
- 其他欄位：`layout`、`theme`、`width`、`paper`、`gift`、`gift_message`、`numbers`（這一次要不要印編號）。

## 畫圖用的 prompt：`diary__image_prompt`

- 使用者說「幫我把今天畫出來」→ `diary__image_prompt`（`date`、`style`）：照原文做一段畫圖用的 prompt。

## 換版型、紙色、要不要印編號

| 使用者說 | 工具 |
|---|---|
| 「換稿紙那個版型」 | `diary__layout_set`（`layout`、`date`）；有哪些＝`diary__layouts` |
| 「換成米色的紙」 | `diary__theme_set`（`theme`、`date`）；有哪些＝`diary__themes` |
| 「輸出的檔也印上編號」 | `diary__settings_set key=block_numbers value=always`，或 `diary__export numbers=yes` 只改那一次 |

- 編號預設只在預覽與回覆出現，輸出的檔不印（所以跟以前一樣）。要印時編號接在標題前（「① 感恩事項」）。

## 回覆

- 不要把日記整段貼回去；回「做好了哪一天這一頁、傳了沒、圖有沒有做出來」就好。
- 做圖的進度照實講；做不出來說一句原因，不要卡住或反覆重試。
