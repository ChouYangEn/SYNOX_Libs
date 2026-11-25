# 就地預覽（in-screen preview）的 CSP 決策與 PNG 結論

日期：2026-11-25 ・ 狀態：已查證（對照 `tests/test_apps_common.py` 的禁字表與現有的 web.app 讀） ・ 用途：記下 `app/js/preview.js` 為什麼走 DOM 自畫這條路。

## 背景

② 編輯分頁的右欄、① 隨手寫分頁要顯示「排好的那一頁」長什麼樣（4 版型 × 5 紙色、每一塊的墨水色、帶編號），
盡量貼近 Telegram 的 `export` 產出的頁面。交辦單把「要先試哪條路、哪條行得通」列為待實測項。

## 試過的兩條路

**做法 A：拿 render 出來的 HTML、洗掉 `<script>` 再塞進畫面。** 行不通，有兩個各自獨立的擋路：

1. **拿不到 HTML。** web.app 的「讀」裡沒有一個會回整頁 HTML：`preview` 讀只回純文字（`text`）＋每一塊的摘要（`blocks`），
   `export` 指令雖然會產 HTML，但它不是畫面的讀、而且會產生檔案。要拿到整頁 HTML 得新增一個讀——交辦明說「真的需要新讀就先停下回報，不要偷加 web.app wiring」，所以不走。
2. **就算拿得到也塞不進去。** `tests/test_apps_common.py` 把「把 HTML 字串整包塞進元素」那個 DOM 屬性列入官方工具畫面的禁字，掃到就當作違規。

**做法 B：用畫面本來就有的讀，在前端用 DOM 自己畫。** 行得通，就採這條。
- 資料來源：`show`（積木實例＋答案、紙色、版型、標題、結語）、`blocks`（每一塊的題目定義與選項）、`vocab kind=option_sets`（`{set:id}` 的選項組）。
- 畫法：照 `engine/document.py` 的 `build_document`／`entry_to_document` 的結構、`content/layouts/{letter,ledger,manuscript,postcard}.html.j2` 的樣子，用
  `createElement`＋`textContent`＋class＋`el.style` 重畫；紙色是程式常數（5 個），直接 port `engine/document.py` 的 `THEMES`（＝ FDJW `core/themes.js`）。
- 富文字（顏色／粗／斜）用 `DOMParser`（惰性文件、不執行 script）解析存檔的安全 HTML，對齊 `engine/richtext.py` 的 `to_runs`——全程不把 HTML 字串塞進元素、不自己連線。

結論：**採做法 B。** 沒有動 `appwire.py`／`pack.json`／render，也沒有新增任何讀。

## 跟 export 的刻意不同（交辦指定）

- 勾選題（choice／scale／multi_choice）只畫「選到的」選項，後面給「＋N」把沒選到的展開（export 是四個選項全畫、選到的高亮）。
- AI 整理過的那一塊標「AI 整理」，並給「顯示原文」（走 `show_source` 讀，顯示該段原文與 AI 整理前作者寫的）。
- 每一塊左緣加一個編號（①②③…），跟編輯區看到的塊編號一致；空的一塊照 `build_document` 的 drop_empty 不畫（編號照可視位置算）。

## PNG 結論

**沒有做，退回 DOM 預覽。** 在 kit-first 的 CSP 下沒有可用的 html→canvas 函式庫（外部 script 只能來自白名單、且畫面不自己連線）；
用 SVG `foreignObject` 自己序列化再進 canvas 會因為外部字型與 ~512KB 的檔案上限而不穩。交辦說「不要卡在 PNG」，而就地的 DOM 預覽已經滿足「看看長什麼樣」的需求，所以 PNG 標為未做。

## 已知的小限制

- 自己做的版型（非 4 個內建的）退回 `letter` 的樣子畫（交辦範圍是 4 個內建版型）。
- 結語的標題用預設「給主的話」、也不標結語是不是 AI（`show` 的讀目前沒有把 `closing_label`／`closing_mark` 攤出來）；要更準得多一個讀，不在這次範圍。
- 紙色用亮色 token 當作「傳出去那一頁」的樣子畫（不跟著畫面的深淺色切換）。
