# HumanTestList（要人親手測的）

給維護者看的待測清單：做了、但自動測試碰不到的東西（真的瀏覽器、新版 SYNOX、乾淨的 Linux 環境、要維護者決定的驗收）。
電腦能自己跑的檢查在 [VerifyList.json](VerifyList.json)。

格式：一行一件 `- [ ] 日期 · 什麼 · 怎麼測（步驟）· 看到什麼算過`。測過了打 `[x]`、寫日期與結果，搬到「測過了」。

## 待測

- [ ] 2026-11-23 · 把自己真的日記資料匯進 SYNOX 日記工具，抽幾篇看畫出來對不對 · 在原本的每日日記程式按「匯出全部」存成 JSON（放在這個 repo 以外的資料夾）；先用 `python scripts/diary_migrate_check.py <那個檔>` 跑一次（用 SYNOX 的 Python），看有沒有「DIFF」；再把檔案命名為 import.json 放進自己的日記資料夾，用 `import` 指令匯入，挑 3～5 篇（不同題組、不同版型、有顏色字的、最長的一篇各一）用頁面與卡片輸出打開，跟原本程式畫的並排看 · 沒有 DIFF；抽看的幾篇字、顏色、斷行、勾選答案都跟原本一樣，沒有少掉的答案；有哪篇不同就記下是哪個題組與版型
- [ ] 2026-11-23 · 日記畫面的線框圖：電腦與真的手機各看一次 · 用瀏覽器打開 `docs/design/diary-ui/wireframe.html`（不用連網）；電腦上三個大分頁、③ 的四區都點過，按「標出每個控制項的指令」隨便點幾顆；把同一個檔傳到手機打開（或瀏覽器的手機模式 390px），② 編輯下面的四個分頁都按過，在 ① 打幾行字、點 ＋ ＞ ＃；`docs/design/diary-ui/README.md` 最下面三題與 `commands.md` 第 7 節十題各選一個答案 · 每個畫面都沒有橫向捲軸、字沒被切掉、按鈕按得到；十三題都有答案（或寫下要改的地方）
- [ ] 2026-11-19 · 5 個面板在真的瀏覽器裡讀得到資料（todo、calendar、bullet、money、guitar） · 用 SYNOX `dev` 最新版開網頁；每個工具用 `scripts/build.py <工具名> --out <暫存資料夾>` 打包後安裝（或照 docs/HANDOFF.md 的安裝方式），先用指令放一兩筆假資料（例如 todo 加一件、money 記一筆），再從網頁打開它的面板 · 5 個面板都顯示剛放的資料，沒有 401、「讀不到」或空白；全部過了才把這 5 個工具版本號的 `-alpha.N` 拿掉（改 pack.json 與 CHANGELOG），哪個沒過就記下來、那個先不拿
- [ ] 2026-11-19 · guitar 面板的「複製」鈕在隔開的 iframe 裡能不能用 · 在上一項打開的 guitar 面板貼一段譜、移調，按「移調後的譜」旁的「複製」，再到記事本貼上；和弦圖那頁的「複製文字」也試一次 · 記下結果：貼得出來＝過；貼不出來時，面板要提示改用手動選取（全選後 Ctrl+C），而且手動選取真的複製得到；兩種情況都把結果寫進這行
- [ ] 2026-11-19 · Linux 從零走一遍 docs/HANDOFF.md，記 Linux 基準 · 開一個乾淨的 Linux 雲端 session，只照 docs/HANDOFF.md 第 5 節：clone 這個 repo 與並排的 SYNOX（`dev`）、建 venv、設 `SYNOX_HOME`／`SYNOX_SRC`、跑 `python -m pytest -q`、`scripts/build.py --check`、`scripts/public_check.py` · 每一步照文件都做得到（做不到或跟文件不同的地方逐條回報、修文件）；記下 Linux 的 passed／skipped／failed 數字與失敗清單，寫回 docs/HANDOFF.md 5.3 節
- [ ] 2026-11-23 · 排程板的線框圖：電腦與真的手機各看一次 · 用瀏覽器打開 `docs/design/planner/wireframe.html`（不用連網）；電腦上四個檢視（看板、清單、月曆、今日）各按一輪、看板拖一張卡片到別欄、點一張卡片開細節再按 Esc、按「外觀」切深色；手機（或把視窗拉到 390px）看板用上面那排切欄、用卡片右邊的選單移動、月曆點一天看下面的清單 · 四個檢視都畫得出來、沒有跑版或看不清楚的字、深色下每個標籤都讀得到；看完決定 `docs/handoff/open-questions/` 的五題（或回「照建議」）

## 測過了

（還沒有）
