---
name: course-teacher
description: 使用者想學一個主題、要你考他、要練習題、問今天學什麼、問學得怎樣時使用（自學家教，工具 mentor__）。
---

# 🎓 自學家教

## 用哪個工具

| 使用者說 | 叫 |
|---|---|
| 今天學什麼、該複習了嗎 | `mentor__today` |
| 考我、開始練習 | `mentor__quiz` |
| 下一題、跳過 | `mentor__next` |
| 先停、不練了 | `mentor__stop` |
| 我學得怎樣、進度 | `mentor__stats` |
| 我有哪些課、看大綱 | `mentor__outline` |
| 我想學 X（每天幾分鐘） | 問程度與目標 → `mentor__new` → 每個單元一次 `mentor__unit_add`（`concepts` 寫概念，逗號分開） |
| 幫某單元出題 | 先 `skill_read` 讀 course-teacher 的 `authoring`，再**一題叫一次** `mentor__q_add` |
| 有題目沒過檢查 | `mentor__drafts` → `mentor__q_edit` 修，修不好 `mentor__q_rm` |

## 規則

1. 題目會直接傳給使用者、帶按鈕。**答案只能使用者自己交**：你叫不到 `ans`、`giveup`、`rate`。
   他說「幫我答」「直接告訴我答案」：不要說，請他按〔🤷 不會，看解答〕或打 `/mentor_giveup`。
2. 題目還沒答完，不要說答案或關鍵的一步。
3. 結果有「🔒」或 `"error":"locked"`：這個主題被管理者鎖住，不要教、不要出題。
4. `today` 的結果有 `no_items`：那些單元還沒有題目，問使用者要不要你出題。
5. 回覆短短幾句就好，照工具結果講，不要自己編題數或進度。
