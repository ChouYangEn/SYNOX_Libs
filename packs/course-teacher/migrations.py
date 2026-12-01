"""資料遷移（SYNOX ADR 0044；pack.json 的 data_schema）。SYNOX 在工具載入前，對 data_schema.files 的每一份文件
（store、store:courses、store:items、store:cards、store:log、store:sources、store:exams）各跑一次。

規矩：純函式、冪等、只用標準函式庫、不 import 工具自己的模組（所以這裡有自己的一小份預設值；
tests/course_teacher/test_migrations.py 比對它跟 engine/model.py 一致）。"""

# 每份文件第 1 版至少要有的鍵（值是「空的」那一種）。哪一份文件不知道（SYNOX 每份都叫同一個函式），
# 所以只補「看得出是哪一份」的那些鍵；其餘由工具讀的時候補（engine/model.complete）。
V1_SHAPES = (
    ("settings", "store"), ("session", "store"), ("locks", "store"), ("next", "store"),
    ("courses", "courses"), ("units", "courses"), ("concepts", "courses"),
    ("items", "items"), ("cards", "cards"), ("recent", "log"), ("daily", "log"),
)

LISTS = ("recent", "locks")


def migrate_0_to_1(data):
    """宣告 data_schema 以前（第 0 版）的資料：不是 dict 的換成空的 dict；補 "v": 1；
    看得出是哪一份文件的，補齊那一份第 1 版的鍵（recent、locks 補 []、session 補 None、其餘補 {}）。已經是第 1 版的原樣回傳。"""
    if not isinstance(data, dict):
        data = {}
    kinds = {kind for key, kind in V1_SHAPES if key in data}
    for key, kind in V1_SHAPES:
        if kind in kinds and key not in data:
            data[key] = None if key == "session" else ([] if key in LISTS else {})
    for key in LISTS:
        if key in data and not isinstance(data[key], list):
            data[key] = []
    data["v"] = 1
    return data
