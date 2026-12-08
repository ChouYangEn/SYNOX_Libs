# -*- coding: utf-8 -*-
"""scripts/release_merge.py：沒改版的工具沿用發佈頁上的檔與 index 那一筆，只合併改版的。
全部在暫存資料夾、假的 pack／index；不連網、不簽章、不呼叫 gh／git。"""
import hashlib
import json
import shutil
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import build  # noqa: E402
import links  # noqa: E402
import release_merge  # noqa: E402

LIB = "9.9.9"


def make_pack(path, name, version, signed, salt=""):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{name}/pack.json", json.dumps({"name": name, "version": version}))
        z.writestr(f"{name}/main.py", f"print('{name}{salt}')\n")
        if signed:
            z.writestr(f"{name}/pack.sig.json", "{}")


def entry(name, version, path, kind="cli"):
    with open(path, "rb") as f:
        data = f.read()
    return {"name": name, "version": version, "kind": kind, "file": os.path.basename(path),
            "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def make_set(folder, versions, salt="", signed=True):
    """一組「發佈頁檔」：帶版本的檔＋別名＋index.json。versions: {name: version}；gamma 是外觀。"""
    os.makedirs(folder, exist_ok=True)
    packs = []
    for n, v in versions.items():
        path = os.path.join(folder, f"{n}-{v}.synoxpack")
        make_pack(path, n, v, signed, salt)
        packs.append(entry(n, v, path, "theme" if n == "gamma" else "cli"))
    index = {"library": "SYNOX_Libs", "library_version": LIB, "packs": packs, "bundles": {}}
    with open(os.path.join(folder, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(build.index_text(index))
    return index


@pytest.fixture
def env(tmp_path):
    class E:
        pass
    e = E()
    e.prev_files = str(tmp_path / "released")
    e.dist = str(tmp_path / "dist")
    e.out = str(tmp_path / "out")
    e.prev = make_set(e.prev_files, {"alpha": "1.0.0", "beta": "0.2.0", "gamma": "1.0.0"}, salt="old")
    e.prev_index = os.path.join(e.prev_files, "index.json")
    # 新 dist：全部重 build（沒改版的檔位元組不同），beta 升到 0.3.0
    e.new = make_set(e.dist, {"alpha": "1.0.0", "beta": "0.3.0", "gamma": "1.0.0"}, salt="new")
    for p in e.new["packs"]:
        with open(os.path.join(e.dist, p["file"]), "rb") as s, open(os.path.join(e.dist, links.alias_file(p["name"])), "wb") as d:
            d.write(s.read())
    return e


def run(e, *names):
    return release_merge.stage(e.prev_index, e.prev_files, e.dist, e.out, list(names))


def test_auto_detect_merges_only_changed(env):
    r = release_merge.stage(env.prev_index, env.prev_files, env.dist, env.out)
    assert r["released"] == ["beta"]
    by = {e["name"]: e for e in r["index"]["packs"]}
    prev = {e["name"]: e for e in env.prev["packs"]}
    assert by["alpha"] == prev["alpha"] and by["gamma"] == prev["gamma"]          # 沿用舊的一筆
    assert by["beta"]["version"] == "0.3.0"
    assert by["beta"] == {e["name"]: e for e in env.new["packs"]}["beta"]
    up = os.path.join(env.out, "upload")
    assert r["upload"] == ["beta-0.3.0.synoxpack", "beta.synoxpack", f"tools-{LIB}.zip", "tools.zip", "SHA256SUMS", "index.json"]
    assert sorted(os.listdir(up)) == sorted(r["upload"])                           # 沒有 alpha／gamma 的檔
    with open(os.path.join(up, "index.json"), encoding="utf-8", newline="") as f:
        assert f.read() == build.index_text(r["index"])


def test_sums_and_zip_consistent_with_merged_index(env):
    r = run(env, "beta")
    up = os.path.join(env.out, "upload")
    sums = dict(reversed(line.rstrip("\n").split("  ", 1)) for line in open(os.path.join(up, "SHA256SUMS"), encoding="utf-8"))
    by = {e["name"]: e for e in r["index"]["packs"]}
    for e in by.values():
        assert sums[e["file"]] == e["sha256"] and sums[links.alias_file(e["name"])] == e["sha256"]
    for f in (f"tools-{LIB}.zip", "tools.zip", "index.json"):
        assert sums[f] == hashlib.sha256(open(os.path.join(up, f), "rb").read()).hexdigest()
    with zipfile.ZipFile(os.path.join(up, "tools.zip")) as z:
        names = set(z.namelist())
        assert names == {"tools/alpha-1.0.0.synoxpack", "tools/beta-0.3.0.synoxpack", "tools/index.json"}   # 外觀不進
        for n in ("alpha-1.0.0.synoxpack", "beta-0.3.0.synoxpack"):
            assert hashlib.sha256(z.read("tools/" + n)).hexdigest() == by[n.split("-")[0]]["sha256"]
        assert [p["name"] for p in json.loads(z.read("tools/index.json"))["packs"]] == ["alpha", "beta"]


def test_same_version_different_sha_refused(env):
    # alpha 沒升版、卻被列為要發佈：sha256 不同＝不可變被打破
    with pytest.raises(release_merge.MergeError, match="不可變"):
        run(env, "alpha")
    assert not os.path.exists(env.out)


def test_released_pack_without_version_change_refused(env):
    # 同版本同 sha256：沒東西要發
    prev = {e["name"]: e for e in env.prev["packs"]}
    new = json.loads(json.dumps(env.new))
    for e in new["packs"]:
        if e["name"] == "alpha":
            e.update(sha256=prev["alpha"]["sha256"])
    with open(os.path.join(env.dist, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(build.index_text(new))
    with pytest.raises(release_merge.MergeError, match="沒有東西要發佈"):
        run(env, "alpha")


def test_changed_pack_not_listed_refused(env):
    _bump(env, "alpha", "1.1.0")
    with pytest.raises(release_merge.MergeError, match="沒列進"):
        run(env, "beta")


def _bump(env, name, version):
    path = os.path.join(env.dist, f"{name}-{version}.synoxpack")
    make_pack(path, name, version, True)
    shutil.copyfile(path, os.path.join(env.dist, links.alias_file(name)))
    new = json.loads(open(os.path.join(env.dist, "index.json"), encoding="utf-8").read())
    for i, e in enumerate(new["packs"]):
        if e["name"] == name:
            new["packs"][i] = entry(name, version, path)
    with open(os.path.join(env.dist, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(build.index_text(new))
    return True


def test_no_changes_at_all(env):
    shutil.rmtree(env.dist)
    shutil.copytree(env.prev_files, env.dist)
    with pytest.raises(release_merge.MergeError, match="沒有任何工具改版"):
        release_merge.stage(env.prev_index, env.prev_files, env.dist, env.out)


def test_missing_prev_file_stops_with_clear_message(env):
    os.remove(os.path.join(env.prev_files, "alpha-1.0.0.synoxpack"))
    with pytest.raises(release_merge.MergeError, match="alpha-1.0.0.synoxpack"):
        run(env, "beta")
    assert not os.path.exists(env.out)


def test_prev_file_sha_mismatch_refused(env):
    make_pack(os.path.join(env.prev_files, "alpha-1.0.0.synoxpack"), "alpha", "1.0.0", True, salt="tampered")
    with pytest.raises(release_merge.MergeError, match="sha256"):
        run(env, "beta")


def test_unsigned_new_pack_refused(env):
    path = os.path.join(env.dist, "beta-0.3.0.synoxpack")
    make_pack(path, "beta", "0.3.0", False)
    shutil.copyfile(path, os.path.join(env.dist, "beta.synoxpack"))
    new = json.loads(open(os.path.join(env.dist, "index.json"), encoding="utf-8").read())
    for i, e in enumerate(new["packs"]):
        if e["name"] == "beta":
            new["packs"][i] = entry("beta", "0.3.0", path)
    with open(os.path.join(env.dist, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(build.index_text(new))
    with pytest.raises(release_merge.MergeError, match="沒簽章"):
        run(env, "beta")


def test_unsigned_allowed_only_with_flag(env):
    path = os.path.join(env.dist, "beta-0.3.0.synoxpack")
    make_pack(path, "beta", "0.3.0", False)
    shutil.copyfile(path, os.path.join(env.dist, "beta.synoxpack"))
    new = json.loads(open(os.path.join(env.dist, "index.json"), encoding="utf-8").read())
    for i, e in enumerate(new["packs"]):
        if e["name"] == "beta":
            new["packs"][i] = entry("beta", "0.3.0", path)
    with open(os.path.join(env.dist, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(build.index_text(new))
    with pytest.raises(release_merge.MergeError, match="沒簽章"):
        run(env, "beta")
    rc = release_merge.main(["--prev-index", env.prev_index, "--prev-files", env.prev_files, "--dist", env.dist,
                             "--out", env.out, "--allow-unsigned", "beta"])
    assert rc == 0 and os.path.isfile(os.path.join(env.out, "upload", "beta-0.3.0.synoxpack"))


def test_library_version_change_refused(env):
    new = json.loads(open(os.path.join(env.dist, "index.json"), encoding="utf-8").read())
    new["library_version"] = "9.9.10"
    with open(os.path.join(env.dist, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(build.index_text(new))
    with pytest.raises(release_merge.MergeError, match="目錄版本"):
        run(env, "beta")


def test_nonempty_out_refused(env):
    os.makedirs(env.out)
    open(os.path.join(env.out, "x"), "w").close()
    with pytest.raises(release_merge.MergeError, match="不是空的"):
        run(env, "beta")


def test_main_prints_upload_and_tag_steps(env, capsys):
    rc = release_merge.main(["--prev-index", env.prev_index, "--prev-files", env.prev_files, "--dist", env.dist, "--out", env.out])
    out = capsys.readouterr().out
    assert rc == 0
    assert "beta-0.3.0.synoxpack" in out and "git tag -s beta/v0.3.0" in out and "pack_tags.py" in out
    assert "alpha/v" not in out
    assert out.index("SHA256SUMS") < out.rindex("index.json")


def test_main_error_exit_code(env, capsys):
    rc = release_merge.main(["--prev-index", env.prev_index, "--prev-files", env.prev_files, "--dist", env.dist, "--out", env.out, "alpha"])
    assert rc == 2 and "不可變" in capsys.readouterr().out
