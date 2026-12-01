"""讀寫 5 份文件（審查 B5）：主檔先寫（中途斷掉不會重複排程、不會沿用舊題號）；讀到不是文件的東西不當成空的蓋回去。"""
import pytest

from .ct import T0, Mem, engine, make_course, num_item

store = engine("store")
items = engine("items")
errors = engine("errors")


class Recording(Mem):
    def __init__(self):
        super().__init__()
        self.order = []

    def save(self, data, key=None):
        self.order.append(key)
        super().save(data, key)


def test_main_doc_is_written_first():
    mem = Recording()
    docs = store.Docs(mem)
    _c, us, _k = make_course(docs)
    items.add(docs, num_item(us[0]), "human", T0)
    docs.save()
    assert mem.order[0] is None and set(mem.order[1:]) == {"courses", "items"}


class Broken(Mem):
    def load(self, default=None, key=None):
        return "壞掉的資料" if key == "items" else super().load(default, key)


def test_unreadable_doc_is_refused_not_overwritten():
    mem = Broken()
    docs = store.Docs(mem)
    with pytest.raises(errors.Refused) as e:
        docs.items
    assert e.value.code == "corrupt"
    assert "items" not in mem.data                     # 沒有存回一份空的
