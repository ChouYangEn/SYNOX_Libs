"""A0.8：5000 題、2 萬筆紀錄的假資料：開一場與交一題的時間（含每次存檔都轉一次 JSON）。
數字只記錄（印出來、寫進 LOG），不卡門檻——只擋「慢到不能用」（> 5 秒）。"""
import time

from .ct import T0, Mem, engine

store = engine("store")
session = engine("session")
lint = engine("lint")


def big(mem):
    docs = store.Docs(mem)
    docs.touch("store", "courses", "items", "cards", "log")
    docs.courses["courses"]["c1"] = {"title": "假的大課", "units": ["u1"], "status": "active", "created": 1, "cat": [],
                                     "strict": None}
    docs.courses["units"]["u1"] = {"course": "c1", "title": "假單元", "order": 1, "concepts": ["k1"], "cat": [],
                                   "strict": None}
    docs.courses["concepts"]["k1"] = {"course": "c1", "unit": "u1", "name": "假概念", "prereq": []}
    for i in range(5000):
        item = {"course": "c1", "unit": "u1", "concepts": ["k1"], "kind": "num", "stem": f"假題 {i}：{i} 加 1？",
                "answer": {"type": "num", "value": i + 1, "tol_rel": None, "tol_abs": None}, "check": str(i + 1),
                "status": "active", "origin": "human", "created": i, "bloom": "apply", "level": 2}
        item["hash"] = lint.item_hash(item)
        docs.items[f"q{i}"] = item
        if i < 3000:
            docs.cards[f"q{i}"] = {"sched": "ladder", "step": 1, "ivl": 3, "due": T0 - 60 if i < 200 else T0 + 86400 * 5,
                                   "reps": 2, "lapses": 0, "state": "review", "last": T0 - 86400 * 3}
    docs.log["recent"] = [{"t": T0 - i, "q": f"q{i % 3000}", "c": "c1", "u": "u1", "k": ["k1"], "ok": i % 3 != 0, "ms": 30000,
                           "assist": "none", "grader": "auto", "day": "2030-03-01", "retry": False} for i in range(20000)]
    docs.save()


def test_open_a_session_and_answer_with_a_big_bank():
    mem = Mem()
    big(mem)
    t0 = time.perf_counter()
    docs = store.Docs(mem)
    started = session.start(docs, T0)
    docs.save()
    open_ms = (time.perf_counter() - t0) * 1000
    assert started["session"] and started["session"]["main"] > 0
    t0 = time.perf_counter()
    docs = store.Docs(mem)
    _s, att, item = session.current_item(docs)
    out = session.answer(docs, str(item["answer"]["value"]), T0 + 30)
    session.advance(docs, T0 + 30)
    docs.save()
    answer_ms = (time.perf_counter() - t0) * 1000
    assert out["ok"]
    print(f"\n[perf] 5000 題、2 萬筆紀錄：開一場 {open_ms:.0f} ms、交一題 {answer_ms:.0f} ms")
    assert open_ms < 5000 and answer_ms < 5000
