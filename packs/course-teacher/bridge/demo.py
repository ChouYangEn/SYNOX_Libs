"""示範課（/…_demo，2026-12-08 使用者決定）：一鍵加一門 10 題的小課，內容就是「這個工具怎麼用」，
不用 AI、不用自己出題就能馬上練一場。走跟本人加題一模一樣的路（courses.add_course／add_unit／add_concept、
items.add），所以每一題都照樣過品質檢查、照樣排程；刪掉它跟刪別的課一樣（/…_course_rm）。

群組名從 g 傳進來（pack.json 的 group），題目裡的指令照實際的群組名寫。"""
from __future__ import annotations

from typing import List, Tuple

TITLE = "示範：怎麼用自學家教"


def content(g: str) -> List[Tuple[str, List[str], List[dict]]]:
    """[(單元名稱, [概念…], [題目欄位…])]；題目欄位跟 q_add 的一樣（choices 用 | 分開）。"""
    c = f"/{g}"
    return [
        ("開課與出題", ["開課", "請 AI 出題"], [
            {"kind": "choice", "concepts": "開課", "stem": "想自學一個新主題，第一步要打哪個指令？",
             "choices": f"{c}_new 課名|{c}_quiz|{c}_stats|{c}_ans 答案", "answer": "A", "check": "A",
             "explain": f"{c}_new 開一門課（可以加 minutes=每天幾分鐘）；或直接跟 AI 說你想學什麼，它會幫你開課、排單元。",
             "bloom": "remember", "level": "1"},
            {"kind": "self", "concepts": "請 AI 出題", "stem": "想要題目的時候，可以怎麼跟 AI 說？",
             "answer": "「幫 u1 出 5 題」。AI 一題一題交進來：通過檢查的直接進你的題庫，沒過的留在草稿區附原因。",
             "bloom": "remember", "level": "1"},
            {"kind": "tf", "concepts": "請 AI 出題", "stem": "AI 出的題要你一題一題核准，才會進題庫。", "answer": "錯",
             "check": "錯", "explain": f"通過檢查的題直接進你自己的題庫（標「AI 出的」）；只有沒過檢查的會留在草稿區（{c}_drafts）。",
             "bloom": "understand", "level": "1"},
        ]),
        ("練習與回饋", ["作答", "不會的時候"], [
            {"kind": "choice", "concepts": "作答", "stem": "開始一場練習要打哪個指令？",
             "choices": f"{c}_quiz|{c}_outline|{c}_drafts|{c}_settings", "answer": "A", "check": "A",
             "explain": f"{c}_quiz 會把到期的複習加上今天的新題排成一場；{c} 也會給你〔▶ 開始〕按鈕。",
             "bloom": "remember", "level": "1"},
            {"kind": "text", "concepts": "作答", "stem": f"不是選擇題時，用「{c}_」後面接哪個英文字的指令交答案？",
             "answer": "ans", "check": "ans", "explain": f"例：{c}_ans 25 m。選擇題、是非題直接按按鈕。",
             "bloom": "remember", "level": "1"},
            {"kind": "tf", "concepts": "作答", "stem": "AI 可以替你交答案。", "answer": "錯", "check": "錯",
             "explain": "作答只能是你本人：交答案、看解答、自評，AI 都叫不到。這樣練習的成績才是你自己的。",
             "bloom": "understand", "level": "1"},
            {"kind": "choice", "concepts": "不會的時候", "stem": "一題完全不會，想看解答學起來，該按哪顆按鈕？",
             "choices": "🤷 不會，看解答|⏭ 跳過|⏹ 結束", "answer": "A", "check": "A",
             "explain": "看解答會給你答案與詳解，這題算答錯、明天再考；〔跳過〕不算分，也不給答案。",
             "bloom": "understand", "level": "2"},
        ]),
        ("複習與進度", ["間隔複習", "看進度"], [
            {"kind": "num", "concepts": "間隔複習", "stem": "一題新的第一次就答對，最快幾天後會再考一次？（填天數）",
             "answer": "1", "check": "1", "tol": "0",
             "explain": "間隔是 1、3、7、16、35、80、180 天：答對就往後一格，答錯回到明天。快忘的時候再考，記得最牢。",
             "bloom": "remember", "level": "2"},
            {"kind": "multi", "concepts": "間隔複習", "stem": "哪些題型由工具自動判對錯？（可以選好幾個）",
             "choices": "選擇題|數值題|短答題|自評卡", "answer": "A,B,C", "check": "A,B,C",
             "explain": "選擇、數值、短答都照規則評分；自評卡是翻面之後你自己評記得多少。",
             "bloom": "understand", "level": "2"},
            {"kind": "choice", "concepts": "看進度", "stem": "想看每個單元答對多少、明天要複習幾題，打哪個指令？",
             "choices": f"{c}_stats|{c}_outline|{c}_drafts|{c}_settings", "answer": "A", "check": "A",
             "explain": "正確率只算每一題第一次作答；「精熟」要不靠提示、不看解答、跨兩天、至少三題不同的題都答對。",
             "bloom": "remember", "level": "1"},
        ]),
    ]
