# 危險動作：刪、整塊換、一次改很多

危險程度是**寫死在指令上的**，不是看你這次改幾處才決定。所以「要改很多」不是同一個指令變危險，而是安全的那個指令會**拒絕**、請你改用危險的那個。

## 直接做 vs 會先送確認卡

| 你要做的 | 走哪個指令 | 程度 |
|---|---|---|
| 改一題、改一行、接一句 | `diary__answer_set` | WRITE：直接做，回覆附改之前改之後 |
| 換幾個字（一次最多 5 處） | `diary__text_replace` | WRITE：超過 5 處會被拒 |
| AI 把一塊整理過（作者原本的留在 `original`，原文不動） | `diary__rewrite` | WRITE：救得回來（`undo`、`original`、歷史版本） |
| 把作者寫過的幾題整個換掉、不留原本的 | `diary__overwrite` | DANGER：先送確認卡 |
| 刪一塊、刪一篇、永久刪除、刪積木、刪組合、刪備份、整本還原 | `diary__block_rm`、`diary__rm`、`diary__purge`、`diary__block_delete`、`diary__tpl_rm`、`diary__backup_rm`、`diary__backup_restore`、`diary__import_replace`、`diary__layout_rm` | DANGER |

## 超過 5 處被拒之後怎麼辦

`diary__text_replace` 一次改到超過 5 處會不做、回一句「一塊一塊改，或用 overwrite 整塊換」。那就：

- 一塊一塊 `diary__text_replace`（給 `no`、`scope=block`），或
- 真的要整塊換掉作者寫的字＝`diary__overwrite`（DANGER，會送確認卡）。

## 確認卡

- DANGER 的動作（`diary__overwrite`、`diary__block_rm`、`diary__rm`…）SYNOX 會先送一張確認卡給使用者。
- **不要替使用者按確認。** 說清楚要刪／換什麼、救不救得回來，讓他自己按。
- 刪一塊、刪一篇進的是垃圾桶，`diary__undo` 與歷史版本救得回來（見 skills/source.md 的歷史與垃圾桶）；`diary__purge` 才是永久刪除。

## 別做的事

- 使用者只說要改一兩處，不要自己升級成整塊 `diary__overwrite`。
- 使用者沒說要刪，不要刪；沒說整篇重寫，不要 `diary__overwrite all`。
