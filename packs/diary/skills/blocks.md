# 積木與組合：加、搬、重複、換組合、自己做

積木（block）＝一段（一個標題、幾題）。組合（template）＝今天用哪幾塊、照什麼順序。一天一篇，換組合不會多出第二份、也不會刪答案。

## 加一塊：`diary__block_add`

使用者說「加一塊感恩」「再記一件事」。

- `diary__block_add`：`block`＝積木 id，或**步驟的名字**（用那個步驟預設的那一塊，例「感恩」→ `thanks-list`）。
- `at`＝放在第幾個（預設最後）；`text`＝順便寫進第一題。
- 不知道有哪些積木：`diary__blocks`（可以照 `step`、`tag`、關鍵字 `q` 篩；給 `block`＝看那一塊的每一題）。

## 搬、再來一塊、拿掉

| 使用者說 | 工具 |
|---|---|
| 「把代禱搬到最前面」 | `diary__block_move`（`no`＝哪一塊、`to`＝搬到第幾個） |
| 「再來一件事」「一樣的再給我一塊」 | `diary__block_repeat`（`no`、`count` 預設 1） |
| 「這一塊不要了」 | `diary__block_rm`（DANGER，會先問；`undo` 救得回來，見 skills/danger.md） |

## 換組合：`diary__switch`（答案不會不見）

使用者說「換成三段式」「改用那個靈修的格式」。

- `diary__switch`（`id`＝哪一天、`template`＝新組合）：照新組合的順序排、缺的積木補上空的；**原本的每一塊與答案都留著**（新組合裡沒有的排在後面），一個答案都不動。
- 使用者點名的組合對不上名字：`diary__templates` 找兩三個最像的給他選，不要猜。

## 換墨水色、圖示、紙色、版型

| 使用者說 | 工具 |
|---|---|
| 「這一塊換成藍色」「第二題用紅筆」 | `diary__color_set`（`no`；給 `field`＝那一題，不給＝整塊主色；`color`＝`#hex` 或墨水色名字） |
| 「這一塊的圖示換成🌱」 | `diary__emoji_set`（`-`＝拿掉） |
| 換那一天的紙色／版型 | `diary__theme_set`、`diary__layout_set`（見 skills/output.md） |

## 自己做一塊積木、一個組合

使用者說「幫我做一個每天問我睡幾小時的積木」。

- `diary__block_save`：`json`＝新積木（第 2.1 節的格式：`id`、`title`、`fields`…）；或 `from`＝複製一塊（內建的也行）成自己的，`id`、`title` 給新名字。
- `diary__tpl_save`：`json`＝一個組合（`blocks` 列用哪幾塊、覆寫 `title`/`color`/`icon`/`fields`/`repeat`）。舊格式（有 `sections` 的題組 JSON）也收得進來。
- `diary__vocab_add`：加心情、標籤、墨水色、人名、選項組（見 skills/edit.md 的改名字）。

## 分類怎麼來（組合的 `structure`／`reflection`／`flow`）

- 內建組合的分類是明寫的，照原樣（選單、篩選、`suggest` 都不變）。
- 自己做的組合不寫就算出來：`structure` 照積木個數、`reflection` 取最高一級、`flow` 照每一塊步驟的順序。
