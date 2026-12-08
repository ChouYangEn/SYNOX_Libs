# 線上頁（claude.ai Artifact）

工具庫的公開頁放在 claude.ai 的 Artifact（一個網址一頁）。**每一頁都有本機正本** `docs/site/*.html`，
網址與每一頁的同步標頭（rev、lock）登記在 [`docs/artifacts.json`](artifacts.json)（產生器與測試都讀它）。SYNOX 那邊的 `docs/artifacts.json` 也列了這些頁（`repo: SYNOX_Libs`）、
SYNOX 的 `synox/packs/catalog.py` 寫死了入口頁、衣櫃頁與 9 個工具頁的網址：網址換了，兩個 repo 一起改。

## 每一頁

| 頁 | 本機檔 | 線上網址 | 怎麼來的 |
|---|---|---|---|
| SYNOX 工具庫（入口） | `docs/site/index.html` | https://claude.ai/artifact/M8zGBGy9kRtGTjNS24wBVL | 手寫（2026-12-08 起：線上版是使用者改版的正本，已拉回本機；`build_site.py` 不再產生，樣板 `scripts/site_index_template.html` 留著但沒用） |
| SYNOX 衣櫃 | `docs/site/wardrobe.html` | https://claude.ai/artifact/USzGNERZ2477E7XzPaPCsR | **產生**：`scripts/build_costumes.py page`（樣板 `scripts/wardrobe_template.html`） |
| 子彈筆記（notes；0.2 起併入舊的 bullet） | `docs/site/notes.html` | https://claude.ai/artifact/NpYbd3FtMAkXmASXc1pJzh | 手寫 |
| 待辦（todo） | `docs/site/todo.html` | https://claude.ai/artifact/JuKURoMhZY58fWyR4j3961 | 手寫 |
| 記帳（money） | `docs/site/money.html` | https://claude.ai/artifact/6kA9jSkwVFPPBthsCjmz6d | 手寫 |
| 行事曆（calendar） | `docs/site/calendar.html` | https://claude.ai/artifact/Fm6dXH5oiua8zPY3U5RYQ5 | 手寫 |
| 子彈筆記舊版（bullet；已合併到 notes，只剩公告） | `docs/site/bullet.html` | https://claude.ai/artifact/BTdPArDtbddRk4ijNqExZ3 | 手寫（公告頁） |
| 每日日記（diary） | `docs/site/diary.html` | https://claude.ai/artifact/HRobvC114kdVY9CtkocFMt | 手寫 |
| Notion | `docs/site/notion.html` | https://claude.ai/artifact/B36np3VigMinvyFuyz74dJ | 手寫 |
| Todoist（已合併到待辦；下架通知） | `docs/site/todoist.html` | https://claude.ai/artifact/D3zgGcZ9h1LRrDLu2QD5Mw | 手寫 |
| Google 日曆 | `docs/site/google-calendar.html` | https://claude.ai/artifact/NyhRhPrRL1n9NMMbMEv3mx | 手寫 |
| Apple 提醒事項 | `docs/site/apple-reminders.html` | https://claude.ai/artifact/Jm4tdCTZdaQ1mc1waTatYp | 手寫 |
| Google 試算表（google-sheets） | `docs/site/google-sheets.html` | https://claude.ai/artifact/H74Xn3PdwzCsseG9dEkq1r | **產生**：`scripts/build_site.py` |

這張表跟 `docs/artifacts.json` 的 `pages` 是同一份資料；以 JSON 為準（`python scripts/build_site.py --list-republish` 印的就是它）。
新工具沒有手寫頁時，`build_site.py` 會產生 `docs/site/<名字>.html`，第一次發佈前它還沒有網址：這種頁登記在 `docs/artifacts.json` 的
`unpublished`（`build_site.py` 自動登記，見下面「同步標頭」與「新增一頁」）。`python scripts/artifact_meta.py show` 列出每一頁現在的狀態。

## 同步標頭（artifact-url／artifact-rev／artifact-lock）

每一頁 `<head>` 裡、緊接在 `<meta charset="utf-8">` 下面，都有這四行（給 agent 讀，看的人看不到）：

```html
<meta name="artifact-url"  content="https://claude.ai/artifact/XXXX">
<meta name="artifact-rev"  content="2026-12-02.3">
<meta name="artifact-lock" content="">
<!-- artifact-lock format when taken:  session=<session-id>; since=<ISO time>; note=<what is being changed> -->
```

| 欄位 | 意思 |
|---|---|
| `artifact-url` | 這一頁的線上網址；還沒第一次發佈＝`尚無` |
| `artifact-rev` | `YYYY-MM-DD.N`，日期用 UTC+8；**每次發佈都 +1**（上鎖、解鎖、第一次發佈後補網址也算），每天 N 從 1 起算。**`.0`**（例 `2026-12-02.0`）＝標頭是在本機加上的、還沒帶著標頭發佈過；下一次發佈前的 +1 會變成 `.1` 以上 |
| `artifact-lock` | 空字串＝沒人在改；有人在改＝`session=<id>; since=<時間>; note=<改什麼>`。**commit 進來的一定是空的**（測試會擋） |

- **正本是 `docs/artifacts.json`**：每一頁的 `url`、`rev`、`lock`（還沒發佈的頁在 `unpublished`，沒有 `url`）。頁面上的四行是產生出來的，**不要手改**：
  產生的頁由樣板放（`scripts/site_index_template.html`、`scripts/site_tool_template.html` 的 `{{{artifact_meta}}}`、`scripts/wardrobe_template.html` 的 `{{ARTIFACT_META}}`），
  手寫頁由 `python scripts/build_site.py` 換掉那一段。`build_site.py --check`（`build.py --check` 也跑）會擋「頁面跟登記不一樣」「有頁沒登記」。
- **rev、lock 與第一次發佈的網址只用 `scripts/artifact_meta.py` 改**（它改登記、重寫那一頁、重新蓋頁面版本，所以線上＝本機連頁尾都一樣）：

  ```bash
  python scripts/artifact_meta.py show [頁]                          # 登記的 url／rev／lock 與頁面上的（對不上會標出來）
  python scripts/artifact_meta.py compare <頁> <線上版存下來的檔> [--session <id>]   # 判定：一致／本機領先／本機落後／鎖被占用／衝突
  # read 讀回來的頁外面有一層平台的殼（`<!doctype html><html><head><meta charset=utf8>…<body>` 與結尾 `</body></html>`）；compare 會先拆掉再逐位元組比
  python scripts/artifact_meta.py lock <頁> --session <id> --note "<改什麼>"          # rev +1、上鎖
  python scripts/artifact_meta.py release <頁> --session <id>         # rev +1、解鎖（別人的鎖不清；擁有者明說才加 --force）
  python scripts/artifact_meta.py bump <頁>                           # rev +1、鎖不變（第一次發佈前 .0 → .1）
  python scripts/artifact_meta.py set-url <頁> <網址>                 # 第一次發佈後登記網址、rev +1、頁尾與入口頁卡片改連線上頁
  ```

  `<頁>` 寫 `notes`、`notes.html` 或 `docs/site/notes.html` 都可以；session id 從環境拿，不要自己編。
- 內容改了、還沒發佈，rev 不用動（那叫「本機領先」）；rev 只在發佈的時候 +1。
- `links.py`、`build.py` 改下載連結時不碰標頭；它們改到的頁＝本機領先，照下面「更新一頁」發佈。

## 頁尾規則（頁面版本）

每一頁最下面一行（`tests/test_site_pages.py` 每次都檢查）：

```html
<p class="stamp" data-online="<線上網址>">線上版 <a href="<線上網址>">…</a> · 本機版 docs/site/<檔> · 頁面版本 <span data-stamp>0123abcdef · 2026-11-14</span></p>
```

- `data-online` ＝ `docs/artifacts.json` 登記的網址（測試比對）。唯一的例外：產生的、還沒第一次發佈的頁（登記在 `unpublished`）寫 `data-online=""`、「還沒發佈」。
- 頁面版本＝把 `<span data-stamp>` 裡清空後整頁的 sha256 前 10 碼＋日期（`scripts/site_stamp.py`）。
  **線上版跟本機版的頁面版本一樣＝內容一樣**：打開線上頁看最下面那行，就知道它有沒有跟上。
- 改了頁就要重新蓋：`python scripts/site_stamp.py <檔名>`（例 `notes.html`；不給檔名＝全部重蓋，日期會全部變，少用）。
  `build.py`、`build_site.py`、`links.py`、`artifact_meta.py` 有改到的頁會自己重新蓋；`build_costumes.py page` 之後要自己跑 `site_stamp.py wardrobe.html`。

## 更新一頁（內容改了 → 線上也要改）

1. 改正本：
   - 入口頁：**現在是手寫頁**，直接改 `docs/site/index.html`（同步標頭不要動），再 `python scripts/site_stamp.py index.html`。
     卡片資料在頁內 JS 的 `T` 陣列（檔名＝下載的版本）、「✓ 實測通過」看 JS 的 `V`；`build_site.py` 不會幫你改，
     所以工具升版、改狀態或實測通過時，入口頁的卡片、版本與徽章要**手動**跟著改（AGENTS.md 的規定）。
     `site-tools.json` 的 `verified` 與卡片字只管產生的頁。入口頁線上比本機新時，先拉回本機再改。
   - 衣櫃頁：`python scripts/build_costumes.py page && python scripts/site_stamp.py wardrobe.html`。
   - 手寫的工具頁：直接改 `docs/site/<名字>.html`（同步標頭那四行不要動），再 `python scripts/site_stamp.py <名字>.html`。
   - 只是版本變了：`python scripts/build.py`（或 `python scripts/links.py`）會把每一頁的下載連結與版本字樣改好、重新蓋版本。
     下載連結指到發佈頁上現有的版本（`docs/released.json`，[RELEASING.md](RELEASING.md)），所以還沒上傳就重新發佈線上頁也不會有壞連結；
     手寫頁要寫開發中的版本就寫成字（例「開發中 v0.5.0-alpha.5」），不要寫成 `<名字>-<版本>.synoxpack` 或 `<名字> · v<版本>`（那兩種寫法由 `links.py` 管）。
2. `python -m pytest -q`（`tests/test_site_pages.py`、`tests/test_build_site.py`、`tests/test_links.py`、`tests/test_artifact_meta.py`）。
3. commit。
4. 列出要重新發佈的頁：

   ```bash
   python scripts/build_site.py --list-republish                     # 全部頁：本機檔 → 線上網址
   python scripts/build_site.py --list-republish --since origin/main  # 只列跟 origin/main 比有改的（含還沒 commit 的）
   ```

5. **每一頁照這個順序重新發佈到同一個網址**（有 Artifact 工具的 Claude 做，例如擁有者的 Claude Code；`<頁>`＝例 `notes`、`<網址>`＝上面列的、
   `<sid>`＝這個 session 的 id）。Artifact 工具 publish 時 `file_path` ＝本機檔、**一定帶 `url`**（不帶會變成另一個新網址）：

   | 步 | 做什麼 | 要看到 |
   |---|---|---|
   | 1 | `python scripts/artifact_meta.py show <頁>` | 本機的 url／rev／lock，lock 是空的 |
   | 2 | Artifact `action: "read"` 那個網址（結果會說整頁存在哪個檔；沒有就把讀到的 HTML 存成檔）→ `python scripts/artifact_meta.py compare <頁> <存下來的檔> --session <sid>` | 「一致」或「本機領先」（「線上沒有標頭」＝舊頁，也可以繼續）。**本機落後／衝突／鎖被占用＝停**：落後就先把線上版存回本機；被占用就等，不要清別人的鎖；衝突問擁有者 |
   | 3 | `python scripts/artifact_meta.py lock <頁> --session <sid> --note "<改什麼>"` → publish（帶 `url`）→ read 回來 → `compare … --session <sid>` | 「一致」：線上的鎖是自己的。不是＝搶輸了，回到第 2 步等 |
   | 4 | 這時候才改內容的話，照第 1 步改（產生的頁跑產生器；鎖在登記裡，產生器會照樣放） | |
   | 5 | `python scripts/artifact_meta.py release <頁> --session <sid>` → publish（帶 `url`）→ read 回來 → `compare <頁> <檔>` | 「一致」：rev 是新的、lock 是空的、內容一樣 |
   | 6 | commit `docs/site/<頁>.html` 與 `docs/artifacts.json` | 本機＝線上（連頁尾的頁面版本） |

   - **鎖還在的時候不要 commit**（測試會擋）。中途做不下去：照樣 `release` 並發佈一次把鎖清掉；清不掉就回報「鎖還在哪個 session 手上」。
   - Artifact 工具說這個對話之前沒讀過那一頁，就先 `action: "read"`（第 2 步本來就有）；發佈被拒＝線上比較新，回到第 2 步，不要用 `force`。
6. 打開線上頁，看最下面的頁面版本跟本機檔的一樣。

## 新增一頁（第一次發佈）

1. `python scripts/build.py`（或 `python scripts/build_site.py`）產生 `docs/site/<名字>.html`（或自己寫手寫頁，見 [CONTRIBUTING-TOOLS.md](CONTRIBUTING-TOOLS.md) 第 3 節，
   頁尾先寫 `data-online=""`），`build_site.py` 會把它登記進 `docs/artifacts.json` 的 `unpublished`、放上標頭（`artifact-url`＝`尚無`、rev＝今天.0）。
   產生的頁可以先 commit；手寫頁 `tests/test_site_pages.py` 要求頁尾有網址，所以做完下面第 2–5 步再 commit。
2. `python scripts/artifact_meta.py bump <名字>` → rev 變今天.1（還沒有線上版，不用上鎖）。
3. 用 Artifact 工具發佈那個檔，**不帶** `url` → 拿到新網址。
4. `python scripts/artifact_meta.py set-url <名字> <新網址>`：登記搬到 `pages`、rev +1、頁尾（`data-online` 與連結；產生的頁由產生器改）
   與入口頁卡片改連線上頁、兩頁都重新蓋頁面版本。
5. 那一頁**帶 `url` 再發佈一次** → read 回來 → `python scripts/artifact_meta.py compare <名字> <存下來的檔>` 要「一致」
   （`artifact-url` 是真網址、rev 對、lock 空）。到這裡才算第一次發佈完成；停在第 3、4 步＝還沒完成，要寫明下一步。
6. 入口頁的卡片改了：`docs/site/index.html` 照上面「更新一頁」第 5 步發佈。`pytest`、commit（那一頁、入口頁、`docs/artifacts.json`）。
7. 要不要也讓 SYNOX 的工具卡片連到它：改 SYNOX 的 `catalog.py`（`HELP_PAGES`）與 SYNOX 的 `docs/artifacts.json`（另一個 repo）。

## 為什麼 `.synoxpack` 不能放在 Artifact

Artifact 只提供一般網頁的檔案類型（HTML、CSS、JS、圖片、字型、PDF、文字…）。`.synoxpack` 是 zip，不是能放的類型，
放了也不會被當成可以下載的檔；而且 SYNOX 下載工具時只接受 GitHub 發佈頁的網址（`catalog.py` 寫死、轉址只跟到 GitHub 自己的主機）。
所以：**頁面放 Artifact，檔案放 GitHub 發佈頁**（[RELEASING.md](RELEASING.md)），頁面上的下載連結由 `scripts/links.py` 指到發佈頁。
