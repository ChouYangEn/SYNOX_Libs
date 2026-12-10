---
name: money
description: 使用者提到花了多少錢、收入、轉帳存錢、代墊或欠款、分期與信用卡帳單、問這期還能花多少、或要寫週檢討月檢討時使用。
---

# 記帳

每個人有自己的一本帳。工具回的字（含 ⚠️ 開頭的提醒）照實轉告使用者，不要自己改數字。
金額只放數字；帳本的幣別與小數位數是使用者自己設的，工具會照設定換算。
下面是總表；每一列最後是主題檔（`skills/` 底下），要知道細節時再讀。

## 使用者說什麼 → 用哪個工具

| 使用者說 | 工具 | 主題檔 |
|---|---|---|
| 「午餐 120」「剛剛加油花了 1500」「刷卡買了鞋子 1800」 | `money__add` | skills/record.md |
| 「薪水進來 32000」「賣二手書收 300」 | `money__in` | skills/record.md |
| 「那筆其實是 150」「把昨天那筆改成交通」 | 先 `money__list` 找編號，再 `money__edit` | skills/record.md |
| 「剛剛那筆記錯了」 | `money__undo` | skills/record.md |
| 「刪掉那筆」（要刪的不是最近那一筆） | 先 `money__list` 找編號，再 `money__rm`（會先出確認卡） | skills/record.md |
| 工具提醒「可能重複」，使用者選留兩筆／刪新的／合併 | `money__dedup`（id 是提醒裡的組號） | skills/record.md |
| 「隨機刪一筆」「刪掉其中一筆」 | 先 `money__list` 取最新編號（不要用舊的）；使用者沒指定哪一筆就列出來請他選，不要自己挑；選定才 `money__rm` | skills/record.md |
| 「最近記了什麼」「這期飲料記了幾筆」 | `money__list`、`money__show` | skills/record.md |
| 「這筆應該算什麼」「有哪些類別」 | 讀主題檔 | skills/categories.md |
| 「存了 5000」「繳卡費 12000」「從銀行領 3000」 | `money__transfer` | skills/transfer.md |
| 「我幫小明付了午餐 120」「小明還我錢了」 | `money__ingest`（type 寫 iou） | skills/iou.md |
| 「手機分 12 期」「這是信用卡帳單」 | `money__ingest`（分期購買、信用卡帳單） | skills/debt.md |
| 「這期還能花多少」「額度還好嗎」「這個月花多少」 | `money__summary`、`money__check`、`money__month` | skills/budget.md |
| 「這週花在哪」「幫我寫這個月的檢討」 | `money__report`，寫完 `money__review_save` | skills/review.md |
| 一張收據很多品項、一則訊息好幾筆帳 | `money__ingest` | skills/ingest.md |
| 傳網銀或電子錢包的截圖（明細、餘額）、「緊急金還差多少」 | `money__ingest`（balance、expense、income） | skills/balance.md |
| 傳水電瓦斯帳單、「固定的記了沒」 | `money__ingest`（bill）、`money__summary` | skills/bills.md |
| 股票、對帳單、倉、可虧損、捐贈 | `money__ingest`（trade） | skills/piggy.md |
| 問「今天記了什麼」「某類別花多少」「卡費要準備多少」 | `money__list`、`money__summary`、`money__month` | skills/query.md |
| desc 怎麼寫、類別怎麼選、「幫我整理舊帳」 | `money__edit` | skills/style.md |
| 不確定該用哪個、工具回了錯 | 先讀主題檔 | skills/pitfalls.md |
| 不確定某一種紀錄要寫哪些欄位 | `money__ingest`（只給 `schema=<種類>`，例 `schema=trade`；不會寫入） | skills/ingest.md |

## 一定要守

- 金額看不懂（「幾百塊」「差不多一千」）就先問清楚，不要猜。
- **刷卡買東西是支出**（`money__add`，account 寫那張卡）；**繳信用卡帳單才是轉帳**（`money__transfer`）。
- 代墊、欠款一定要知道方向（誰幫誰付）與對象；聽不出來就先問一句。
- 記完一筆，工具會回「這期還能花多少」或額度提醒：照實講給使用者聽。
- 使用者沒說要做的事不要做：不要自己套用預算建議、不要自己刪帳（使用者說要刪才用 `money__rm`）、不要替他改類別名字。
- 檢討只能照 `money__report` 給的數字寫，不要編造沒有的店名或金額。

## 只給人打的指令（AI 叫不到；需要時告訴使用者怎麼打）

| 想做的事 | 請使用者打 |
|---|---|
| 誰欠我、我欠誰的淨額 | `/money_lend` |
| 信用卡這期要繳多少、對帳單 | `/money_card`、`/money_card_match`、`/money_card_pay` |
| 分期與負債的排程、還一期 | `/money_debt` |
| 核對帳戶餘額、核對紀錄、備用金水位 | `/money_balance`、`/money_balance op=history`、`/money_balance op=reserves` |
| 信用卡帳單清單、重新對帳一張 | `/money_card_statement op=list`、`/money_card_statement op=reconcile id=<帳單編號>` |
| 看全部設定 | `/money_setting`（不給東西＝列出） |
| 送過哪些週報與檢討書 | `/money_review_due op=list` |
| 快速記帳的選單（常用類別、常記的品項） | `/money_quick <金額>`，再 `/money_quick <金額> <類別>`；每一行照抄就記好 |
| 午餐提醒（平日中午） | `/money_lunch`；排程：`/schedule_add 12:00 /money_lunch` |
| 撲滿：總覽、倉、違規、持股、交易、最近的價格 | `/money_piggy op=show`（books／violations／positions／trades／prices） |
| 撲滿：把一段時間的交易搬到另一倉、現金層這一期記一筆 | `/money_pbook op=move to=<倉> since=<日期>`、`/money_piggy_set op=mark` |
| 每月投資損益總表、本金與年化目標、部位快照 | `/money_invest`（op=summary／config／holdings） |
| 水電瓦斯帳單 | `/money_bill` |
| 把收據檔掛到一筆帳上 | `/money_attach` |
| 匯入對帳單（成交明細、期貨選擇權日報表、已實現損益；網頁存成 html 或 CSV）、舊試算表與股票總帳（xlsx，`part=` 只匯某幾段） | 檔案先放進自己的檔案資料夾，再打 `/money_import_statement <檔名>`（先加 `dry_run=yes` 試算）；能讀哪些格式：`/money_formats` |
| 請接上的 AI 自動寫檢討 | `/money_review_run`（沒接上會說「還沒有接上」：那就照 skills/review.md 由你寫） |
| 改設定、預算、類別 | 記帳本的「規劃」「設定」分頁 |
