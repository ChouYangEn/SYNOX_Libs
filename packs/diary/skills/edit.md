# 改一塊、改一題、改一行、反悔

寫完之後每一個字都改得了。**一定幫使用者改，不要把他推回去自己弄**；真的做不到就說下一步是什麼。

## 先讀懂編號

- 回覆裡每一塊前面有編號（①②③…⑳，第 21 塊起寫 `(21)`）＝它在那一天的位置（`hidden` 的不算）。使用者說「②」就只動 ②。
- 會改東西之後編號可能變，所以每一個會改東西的回覆都重列一次編號。
- 指令的 `no` 收：`2`、`②`、`(21)`；或不會變的身分 `thanks-list#1`（積木 id＋`#`＋第幾個）；或 `closing`（結語）。
- 某一題：`no` 加 `field`（題目 id，或 `1`、`2`…＝這一塊的第幾題）。清單的某一行：再加 `row`（從 1 開始）。「②的第二行改成…」＝`no=2 field=1 row=2`。
- 搞不清楚使用者指的是哪一塊：先 `diary__show` 看一次（或 `diary__show no=2` 只看那一塊）。

## 改某一題、某一行、接一句：`diary__answer_set`

使用者回覆某一則訊息說「這裡改成…」，或說「②的感恩再加一行：晚餐很好」。

- `diary__answer_set`：`no`＋`field`（＋清單的 `row`）＋`value`。`mode`：`replace`（預設）／`append`（接在後面）。結語＝`no=closing field=text`。
- `author`：預設 `me`（作者說的字）。只有在填的是**你自己的措辭、不是作者說的**時才寫 `author=ai`（會標記）。
- 直接做（WRITE），回覆附**改之前／改之後**。

## 換幾個字：`diary__text_replace`

使用者說「把『散步』全部改成『跑步』」。

- `diary__text_replace`：`find`、`replace`。`scope`：`block`（預設，要給 `no`）／`entry`（整天的每一塊＋結語＋標題）／`source`（原文）。`dry=yes` 只看不改。
- 一次最多換 5 處；超過會被拒，那時改用 `diary__overwrite` 整塊換，或一塊一塊改（見 skills/danger.md）。回覆附改之前改之後。

## 改一個聽錯的名字：`diary__text_replace` ＋ `diary__vocab_add`

使用者說「把『阿折』改成『阿哲』，以後都這樣」。

1. `diary__text_replace`（`find=阿折 replace=阿哲`，`scope=entry` 或那一塊）把已經寫的改掉。
2. `diary__vocab_add`（`kind=people`、`value=阿哲`、`alias=阿折`）記住這個聽錯的寫法——以後放進積木時會自動換掉，使用者不用再提一次。

## 反悔：`diary__undo`

- 「剛剛那個不要」「改回去」→ `diary__undo`：把最近一次對日記的寫入還原（可以連按，最多 20 次）。

## 要注意

- 只動使用者點名的那一塊／那一題，別順手改別的。
- 改完**一定**附改之前改之後，並重列現在的編號清單。
- 整塊重寫、刪一塊、一次改很多處＝危險動作，走 skills/danger.md。
