# 🎬 影片筆記（video-notes）

> 🔧 **test（測試中）**，`0.1.0-alpha.4`（還沒在真的 Windows 電腦上試過：在 Linux 上對**真的** Video Notes 原始碼＋真的 SYNOX 跑通過，AI 與雲端語音辨識用本機的假服務代替）。

把影片網址交給**你電腦上已經裝好的 Video Notes**（命令列＋網頁的影片筆記工具）整理成筆記。
這個工具只是一座橋：不附 Whisper、yt-dlp、AI 套件（那些約 2 GB，都在 Video Notes 自己的環境裡），
下載、語音辨識、AI 服務與金鑰、輸出位置全部照 Video Notes 自己的設定。**沒有裝 Video Notes 就不能用**：
它會自己去常見的位置找，找不到就一步一步告訴你怎麼裝。

## 指令

| 指令 | 做什麼 |
|---|---|
| `/v2n <網址…> [profile=…] [with=…] [preset=…] [focus=…] [outputs=…] [redo=…]` | 影片做筆記（背景做，做完通知你；一次一個工作，其他排隊） |
| `/v2n_status [編號]` | 看進度：最近的工作，或某個工作每支影片做到哪一階段（資訊、下載、抽音訊、語音辨識、AI 筆記） |
| `/v2n_get [編號] [item=…] [slug=…]` | 拿筆記全文（Markdown）：某個工作的，或筆記庫第幾項的 |
| `/v2n_list [關鍵字]` | 列出筆記庫（Video Notes 輸出資料夾裡整理過的影片與合併），編號給 get、combine 用 |
| `/v2n_combine 1,2,3 [title=…] [preset=…] [profile=…] [yes=是]` | 把筆記庫裡好幾支合併成一份（會用到 AI；Video Notes 說規模很大時要加 `yes=是`） |
| `/v2n_cancel [編號]` | 停掉還在做或排隊的工作（做好的檔案留著，再做一次會沿用） |
| `/v2n_check` | Video Notes 的自我檢查（ffmpeg、JS 環境、yt-dlp、AI…；不連網），沒過的每一項都附**怎麼修** |
| `/v2n_setup [program=…\|auto] [python=…] [out=…] [timeout=…] [ai=…] [model=…]` | 設定；不帶參數＝看現在的設定。`program=auto`＝用自動找到的那個 |
| `/v2n_fix` | Windows 缺 ffmpeg／Deno 時，叫 Video Notes 從官方下載補上（約 200 MB；危險：AI 叫時先送確認卡） |

AI 也可以替你叫（例如「幫我把這支影片做成筆記」、「VideoNotes 裝好了」、貼上路徑、問它用哪個 AI）。
`setup`、`fix`、`combine` 標成危險：**AI 想叫時一定先送確認卡給你按**；AI 只能代填 `program`（路徑或 `auto`）。

工具畫面（SYNOX 網頁「工具」→ 影片筆記 → 打開畫面）：上面是做筆記的表單，中間是工作清單（按「重新整理」更新進度、可以停掉），
點一個做好的工作看筆記全文、按「複製 Markdown」；下面可以列出筆記庫、看任一項的筆記、合併（會先跳確認框）。

## 安裝與第一次設定

**Video Notes 放哪裡（建議）：家目錄下的 `VideoNotes` 資料夾**——Windows 是 `%USERPROFILE%\VideoNotes\`。放這裡就不用告訴 SYNOX 路徑。

1. **拿到 Video Notes**（這個工具不附）：
   - **Windows（建議用 exe）**：到 [PersonalToolZoo 的發佈頁](https://github.com/ChouYangEn/PersonalToolZoo/releases)
     下載最新的 `VideoNotes(vX.Y.Z).exe`，放進 `%USERPROFILE%\VideoNotes\`（它會在旁邊建 `data\` 與 `.env`，所以要自己一個資料夾）。
     雙擊打開一次：缺 ffmpeg／Deno 時頂端有「一鍵下載」（或之後在 SYNOX 打 `/v2n_fix`）。
   - **macOS／Linux（exe 只有 Windows 版，從原始碼跑）**：
     `git clone https://github.com/ChouYangEn/PersonalToolZoo ~/PersonalToolZoo`，再到 `~/PersonalToolZoo/tools/video-notes`
     建它自己的環境：`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`；另外裝 ffmpeg 與 Node 22 以上（或 Deno 2.3 以上）。
     Windows 想從原始碼跑也行：clone 到 `%USERPROFILE%\PersonalToolZoo`，跑一次 `tools\video-notes\run.bat` 建 `.venv`。
2. **準備 AI**（下面「AI」一節；預設用 Claude 訂閱，裝好 Claude Code 登入就好，不用金鑰）。
3. **裝這個工具**：SYNOX 網頁「設定 → 🧩 功能與安裝 → 工具庫（官方）」找「影片筆記」按安裝；或下載 `video-notes-<版本>.synoxpack`
   點兩下、拖進 SYNOX 網頁，或 `python -m synox tools install video-notes`。安全報告會列出 `subprocess` 與 `filesystem:any`（下面「能力」）。
4. **跟 SYNOX 說「VideoNotes 裝好了」**（或打 `/v2n_setup program=auto`）：它會在下面這些地方找，找到就請你按確認，存成設定。
5. **`/v2n_check`**：有 ❌ 就照每一項的「怎麼修」做，修好再檢查一次；沒問題就 `/v2n <網址>`。

**自動找的地方**（照順序；只看、不執行；找到了也要你確認才會用）：環境變數 `VIDEO_NOTES_HOME` →
`~/VideoNotes`（建議）→ Windows `%LOCALAPPDATA%\Programs\VideoNotes`／macOS、Linux `~/Applications/VideoNotes`、`~/.local/share/VideoNotes` →
PersonalToolZoo 的 clone（`~/PersonalToolZoo`、`~/Documents`、`~/Documents/GitHub`、`~/source/repos`、`~/src`、`~/code`、`~/projects`、`~/Desktop` 底下）的 `tools/video-notes` →
`~/Downloads/VideoNotes`、`~/Downloads`、`~/Desktop` → PATH 上的 `VideoNotes`。
放在別的地方：`/v2n_setup program=<exe、放 exe 的資料夾、VideoNotes.py 或它的工具資料夾>`（原始碼版會用它旁邊 `.venv` 的 Python，要用別的加 `python=…`）。
選填：`out=downloads`／`out=data`／`out=<資料夾>`（不給＝Video Notes 自己的設定）、`timeout=<分鐘>`（預設 180）。

**任何一步沒好都會帶你修**：沒設定、找不到、路徑搬走了、`--check` 沒過、工作因為環境或設定失敗（缺 ffmpeg、沒登入 AI…）時，
回覆會列出這台電腦（Windows 或 macOS／Linux）該做的步驟、說明頁連結；找得到的話直接問你要不要用。

## AI：Video Notes 用哪個 AI

Video Notes 用**它自己的** AI 設定（它的 ⚙ 設定頁與 `.env`），這個工具不碰、不存任何金鑰。三選一：

| 選法 | 怎麼弄 |
|---|---|
| **Claude 訂閱**（預設、不用金鑰） | 同一台電腦裝好 Claude Code，在終端機打一次 `claude` 登入 |
| API 金鑰（OpenAI／Gemini／Claude API） | Video Notes 設定頁貼金鑰（存在它自己的 `.env`） |
| 本機模型（Ollama、LM Studio、其他 OpenAI 相容服務） | Video Notes 設定頁 AI 服務選 `openai-compat`，填端點（例如 `http://localhost:11434/v1`） |

在 SYNOX 也可以指定這個工具叫它時用哪個：`/v2n_setup ai=<claude-sub|openai|gemini|anthropic|openai-compat> [model=…]`
（轉成 Video Notes 的 `--provider`／`--model`，只影響這個工具開的工作；`ai=-` 清掉＝照它自己的設定）。

**能不能直接用 SYNOX 的 AI？現在還不行**：SYNOX 目前沒有給工具或外部程式用的 AI 接口（沒有 `kit` 的 AI 呼叫、沒有本機 OpenAI 相容端點、
SYNOX 也不是 MCP 伺服器），所以這個工具沒有東西可以轉交給 Video Notes。實際上：你的 SYNOX 用 Claude Code 的話，Video Notes 選 Claude 訂閱就是同一個帳號；
SYNOX 用本機模型（Ollama、LM Studio）的話，Video Notes 選 `openai-compat` 填同一個端點就是同一顆模型。
等 SYNOX 有了「給工具借 AI」的本機端點，這個工具會把端點與一次性的通行碼交給 Video Notes（不經過命令列、不寫進 log）。

## 怎麼跟 Video Notes 說話（設計）

- **用命令列，不用它的網頁 API**：`VideoNotes … --json`（Video Notes README「給程式呼叫」：stdout 一份 `{"ok", "data"|"error"}`，
  進度印在 stderr，退出碼 0／2／3／4／1）。命令列不用另外開著 Video Notes 的網頁（127.0.0.1:8766），也不會跳出瀏覽器。
- 每個工作經 SYNOX 的 JobRunner：argv 陣列（不經 shell）、不開視窗、逾時與取消把整棵程序樹（含 ffmpeg）一起收掉、
  SYNOX 關掉時跟著結束（下次打開看到「SYNOX 重開過，中斷了」，再做一次會沿用做好的部分）。
- 網址寫進一個暫時的清單檔交給 `--file`（不放在命令列：SYNOX 的 log 會記下命令列），做完就刪；只收 http／https 網址，最多 20 支。
  其他選項寫成 `--k=v` 一段：值不會被當成另一個旗標。
- 子程序的環境拿掉看起來像密鑰的變數；Video Notes 自己讀它的 `.env`。這個工具不碰、不存任何 AI 金鑰。
- 一次只跑一個工作（同一張顯示卡跑兩個語音辨識只會互搶；Video Notes 自己會在一個工作裡並行處理好幾支）。

## 能力（安裝報告上會看到）

| 能力 | 為什麼 |
|---|---|
| `subprocess`（開別的程式） | 執行你設定的 Video Notes（exe 或它的 Python）。**它會連網**（下載影片、呼叫你在 Video Notes 選的 AI 服務、雲端語音辨識如果你選了）——那是 Video Notes 做的事，這個工具本身不連網 |
| `filesystem:any`（讀 pack 以外的檔案） | 讀 Video Notes 輸出資料夾裡的 `notes.<slug>.md`（只讀、只收這種檔名；不改不刪） |

只給擁有者（`access: owner`），只能私訊用。設定 `program` 等於「讓 SYNOX 執行這支程式」，所以 `program` 只收 VideoNotes 的 exe（`VideoNotes….exe`）、`VideoNotes.py`、它的資料夾或 `auto`（自動找到的），不管是你打的還是 AI 代填的；AI 代填（`callers: human, ai`）時一定先送確認卡給你按，其他設定（python、out、timeout、ai、model）只有你本人能改；自動找到的也要確認過才會執行。
自動找 Video Notes 只看上面列的那些資料夾與 PATH（`filesystem:any`），不執行、不掃整顆硬碟。

## 資料存哪

- 設定、工作清單、每個工作的結果（影片標題、網址、筆記檔的位置、錯誤原因）：SYNOX 保管箱（`pack.store`，**密文**），只留最近 30 個。
- 工作**執行中**的輸出（進度與最後那份 JSON，JobRunner 只會寫檔）與網址清單：SYNOX 資料夾裡 `video-notes/files/jobs/`，
  **讀完結果就刪**（列筆記庫、自我檢查的也是）；SYNOX 中途關掉留下來的，下次用這個工具時刪。
- SYNOX 的 log 會記下每個工作的命令列（JobRunner）：裡面有 Video Notes 的位置與選項（`focus`、合併的 `title`、合併時各支影片的資料夾）。
  網址不在裡面。
- 筆記、逐字稿、影音：Video Notes 自己的輸出資料夾（預設「下載\Video Notes」）。

## 測試

`tests/test_video_notes.py`：用一支假的 Video Notes（`tests/fixtures/videonotes_fake/VideoNotes.py`，只用標準函式庫）跑完整的路——
設定、做筆記、看進度、拿筆記、筆記庫、合併（含 AI 叫的要先按確認卡）、取消、失敗、重開 SYNOX、沒設定、
工具畫面的讀與動作、打包與裝進空的 SYNOX、跑完不留明文檔。不下載影片、不跑 Whisper、不叫 AI、不開埠。
另外測自動找（假的家目錄）、`program=auto`（人打與 AI 確認卡）、各種「怎麼修」、`ai=`／`model=` 轉給 Video Notes、`/v2n_fix` 是危險動作。

**實機（0.1.0-alpha.4，Linux）**：真的 SYNOX＋真的 Video Notes 原始碼（v2.2.0-alpha.2）跑過：沒裝→安裝步驟、裝在 `~/PersonalToolZoo`→自動找到、
AI 代設 `program=auto`→確認卡→存好、`/v2n_check`（AI 沒準備好→三種選法；準備好→可以用）、做一支本機影片的筆記（經 127.0.0.1 下載、
語音辨識與 AI 用本機的 OpenAI 相容假服務）、`/v2n_get`、`/v2n_list`、`ai=`／`model=`、AI 端點關掉時的錯誤。還沒在 Windows 與真的 AI 服務上試過。
