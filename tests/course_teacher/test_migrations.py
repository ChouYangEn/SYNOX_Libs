"""A0.10：第 0 版（宣告 data_schema 以前）的假資料經 migrate_0_to_1 升上來，用新版程式讀得對；冪等；
migrations.py 的預設值跟 engine/model.py 一致；比程式新的資料不讀不寫；SYNOX 的遷移框架接受這份步驟。"""
import importlib.util
import json
import os

import pytest

from .ct import PACK, T0, Mem, engine

model = engine("model")
store = engine("store")
errors = engine("errors")


def load_migrations():
    spec = importlib.util.spec_from_file_location("ct_migrations", os.path.join(PACK, "migrations.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


mig = load_migrations()

LEGACY = {
    None: {"settings": {"new_per_day": 5}, "next": {"course": 3}},                 # 主檔：沒有 v、沒有 session
    "courses": {"courses": {"c1": {"title": "假的舊課", "units": [], "status": "active", "created": 1}}},
    "items": {"items": {}},
    "cards": {"cards": {"q1": {"sched": "ladder", "step": 1, "due": T0, "state": "review"}}},
    "log": {"recent": [{"t": 1, "q": "q1", "ok": 1}]},                            # 沒有 daily
}


def test_each_doc_upgrades_and_reads_back():
    mem = Mem()
    for key, data in LEGACY.items():
        mem.save(mig.migrate_0_to_1(json.loads(json.dumps(data))), key=key)
    docs = store.Docs(mem)
    assert docs.settings["new_per_day"] == 5 and docs.settings["strictness"] == "normal"
    assert docs.store["session"] is None and docs.store["next"]["course"] == 3
    assert docs.courses["courses"]["c1"]["title"] == "假的舊課" and docs.courses["units"] == {}
    assert docs.cards["q1"]["step"] == 1
    assert docs.log["recent"][0]["q"] == "q1" and docs.log["daily"] == {}
    for doc in model.DOCS:
        assert docs.get(doc)["v"] == 1


@pytest.mark.parametrize("data", [None, [], "壞掉", 3, {}])
def test_garbage_becomes_an_empty_v1_doc(data):
    out = mig.migrate_0_to_1(data)
    assert out == {"v": 1}


def test_idempotent():
    for data in LEGACY.values():
        once = mig.migrate_0_to_1(json.loads(json.dumps(data)))
        twice = mig.migrate_0_to_1(json.loads(json.dumps(once)))
        assert once == twice


def test_current_docs_pass_through_unchanged():
    for doc in model.DOCS:
        data = model.empty(doc)
        assert mig.migrate_0_to_1(json.loads(json.dumps(data))) == data


def test_migration_shapes_match_the_model():
    """migrations.py 自己的一份「第 1 版有哪些鍵」跟 engine/model.py 一樣（SYNOX 規定遷移不能 import 工具的模組）。"""
    names = {"store": "store", "courses": "courses", "items": "items", "cards": "cards", "log": "log"}
    declared = {}
    for key, kind in mig.V1_SHAPES:
        declared.setdefault(kind, set()).add(key)
    for doc in model.DOCS:
        assert declared[names[doc]] == set(model.empty(doc)) - {"v"}, doc


def test_newer_data_is_not_read():
    mem = Mem()
    mem.save({"v": model.VERSION + 1, "settings": {}}, key=None)
    with pytest.raises(errors.Refused) as e:
        store.Docs(mem).settings
    assert e.value.code == "too_new"


def test_synox_accepts_the_declared_schema():
    """SYNOX 安裝時（第 1 關）與 synox-sdk check 用 AST 看步驟：沒有洞、沒有超過 version。"""
    from synox import sdk
    check = sdk.Pack.load(PACK)
    assert [p for p in check.problems if not p.startswith("integrity")] == []
    with open(os.path.join(PACK, "pack.json"), encoding="utf-8") as f:
        schema = json.load(f)["data_schema"]
    assert schema["version"] == model.VERSION
    assert schema["files"][:5] == ["store", "store:courses", "store:items", "store:cards", "store:log"]
