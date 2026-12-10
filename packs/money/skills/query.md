# 查詢：使用者問什麼 → 用哪個

回覆時用一兩句話講重點（例：「這期生活費花了 4,435／15,000，還能花 10,565，之後每天 406」），不要整份貼出來。

## 你叫得到的

| 使用者問 | 工具 |
|---|---|
| 這期花多少、還能花多少、每天還能花多少 | `money__summary`（不給 period＝這一期；`period=2030-01` 看某一期） |
| 照現在手上的錢，每天能花多少 | `money__summary` 的「估算」那一段：是估算、不是預算；薪水還沒進來時要說 |
| 額度還好嗎、哪一格超過了 | `money__check` |
| 某個月花在哪 | `money__month month=2030-01` |
| 今天／某天記了什麼 | `money__list date=2030-01-08` |
| 某類別、某帳戶、關鍵字 | `money__list category=晚餐`、`money__list account=範例卡`、`money__list q=麻油雞` |
| 某一筆的細節 | 先 `money__list`，再 `money__show id=<編號>` |
| 這週、這期花得怎樣（跟上一段比） | `money__report kind=week`、`money__report kind=month` |
| 某一種紀錄要寫哪些欄位 | `money__ingest schema=bill` |

## 給人打的（你叫不到；需要時告訴使用者怎麼打）

| 使用者問 | 請他打 |
|---|---|
| 帳裡有哪裡對不上、有什麼要確認 | 畫面「總覽」最上面的健康檢查（待解決、待確認）；聊天裡沒有這個指令 |
| 卡費要準備多少、哪天繳 | `/money_card` |
| 每期要還多少、分期還剩幾期 | `/money_debt` |
| 誰還欠我、我欠誰 | `/money_lend` |
| 各帳戶餘額、淨值、備用金水位 | `/money_balance`、`/money_balance op=reserves` |
| 電費變多少、帳單哪天到期 | `/money_bill do=trend type=電費`、`/money_bill` |
| 最近送過的週報、檢討書 | `/money_review_due op=list` |
| 撲滿、倉、可虧損還剩多少 | `/money_piggy op=show` |
| 每月投資損益 | `/money_invest op=summary` |
| 有哪些設定 | `/money_setting` |
| 快速記帳的選單（照次數排的類別、常記的品項） | `/money_quick` |

「帳裡對不上的」（可能重複、同一天收兩次薪水、卡費過期…）**只念出來，不要自己改**，請他決定。
