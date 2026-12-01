"""自學家教（course-teacher）測試共用的東西：不連網、不開埠、不叫真的 AI。

- 引擎載成獨立的套件 `ct_engine`（packs/course-teacher/engine；裡面一律相對 import），純函式的測試不靠 SYNOX 載入器。
- Mem：pack.store 的假的（記憶體裡的 JSON，每次存都真的轉一次 JSON）。
- 「現在」固定在 NOW（假的日期）。課程、題目全部是假的範例。"""
import importlib
import importlib.util
import json
import os
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PACK = os.path.join(ROOT, "packs", "course-teacher")
ENGINE = os.path.join(PACK, "engine")
NOW = datetime(2030, 3, 5, 9, 30)
MODULES = ("model", "errors", "clock", "store", "grade", "policy", "lint", "courses", "items", "ladder", "attempt",
           "plan", "stats", "session")


def _load_engine():
    if "ct_engine" in sys.modules:
        return sys.modules["ct_engine"]
    spec = importlib.util.spec_from_file_location(
        "ct_engine", os.path.join(ENGINE, "__init__.py"), submodule_search_locations=[ENGINE])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ct_engine"] = mod
    spec.loader.exec_module(mod)
    for name in MODULES:
        importlib.import_module(f"ct_engine.{name}")
    return mod


_load_engine()


def engine(name):
    return sys.modules[f"ct_engine.{name}"]


class Mem:
    """pack.store.of(user) 的假的：load(default, key)／save(data, key)。"""

    def __init__(self):
        self.data = {}

    def load(self, default=None, key=None):
        raw = self.data.get(key)
        return default if raw is None else json.loads(raw)

    def save(self, data, key=None):
        self.data[key] = json.dumps(data, ensure_ascii=False)


T0 = int(NOW.timestamp())


def make_course(docs, title="假的力學入門", units=("運動學",), concepts=("等加速度",), cat=None):
    """一門課＋單元＋每個單元一個概念；回 (course_id, [unit_id…], [concept_id…])。"""
    courses = engine("courses")
    c = courses.add_course(docs, {"title": title, "cat": cat}, T0)
    us, ks = [], []
    for u in units:
        unit = courses.add_unit(docs, {"course": c["id"], "title": u})
        us.append(unit["id"])
        for k in concepts:
            ks.append(courses.add_concept(docs, {"unit": unit["id"], "name": f"{k}-{unit['id']}"})["id"])
    return c["id"], us, ks


def num_item(unit, stem="假題：2 加 3 等於多少？", answer="5", check="5", **kw):
    return {"unit": unit, "kind": "num", "stem": stem, "answer": answer, "check": check, "bloom": "apply",
            "level": "2", "explain": "假的詳解", **kw}


def choice_item(unit, stem="假題：哪一個是質數？", choices="4|6|7|9", answer="C", check="C", **kw):
    return {"unit": unit, "kind": "choice", "stem": stem, "choices": choices, "answer": answer, "check": check,
            "bloom": "remember", "level": "1", **kw}
