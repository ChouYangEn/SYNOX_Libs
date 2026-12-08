# -*- coding: utf-8 -*-
"""scripts/pack_tags.py：每個工具各自的版本 tag、同名同版本 sha256 不可變。
全部在暫存資料夾、假的 index.json、暫存 git repo；不連網、不開埠、不簽章。"""
import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import pack_tags  # noqa: E402


def entry(name, version, sha="a" * 64, **extra):
    return {"name": name, "version": version, "sha256": sha, **extra}


def write_pack(root, name, version, **extra):
    d = os.path.join(root, "packs", name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "pack.json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "version": version, **extra}, f)


@pytest.fixture
def repo(tmp_path):
    root = str(tmp_path)
    write_pack(root, "alpha", "1.0.0")
    write_pack(root, "beta", "0.2.0-alpha.1")
    write_pack(root, "secret", "0.1.0", publish=False)
    os.makedirs(os.path.join(root, "packs", "_shared"))
    git = lambda *a: subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@example.com",
                                     "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *a],
                                    check=True, capture_output=True)
    git("init", "-q")
    git("add", ".")
    git("commit", "-q", "-m", "release")
    return root, git


def test_current_versions_skips_private_and_shared(repo):
    root, _ = repo
    assert pack_tags.current_versions(root) == {"alpha": "1.0.0", "beta": "0.2.0-alpha.1"}


def test_new_tags_only_changed_or_new():
    prev = {"packs": [entry("alpha", "1.0.0"), entry("beta", "0.1.0"), entry("w", "1.0.0", kind="theme")]}
    got = pack_tags.new_tags(prev, {"alpha": "1.0.0", "beta": "0.2.0", "gamma": "0.1.0"})
    assert got == [("beta", "0.2.0", "beta/v0.2.0"), ("gamma", "0.1.0", "gamma/v0.1.0")]


def test_theme_in_prev_index_does_not_count_as_released_pack():
    prev = {"packs": [entry("tw", "1.0.0", kind="theme")]}
    assert pack_tags.new_tags(prev, {"tw": "1.0.0"}) == [("tw", "1.0.0", "tw/v1.0.0")]


def test_immutable_same_version_same_sha_ok_and_changed_sha_fails():
    prev = {"packs": [entry("alpha", "1.0.0", "a" * 64), entry("beta", "0.1.0", "b" * 64)]}
    ok = {"packs": [entry("alpha", "1.0.0", "a" * 64), entry("beta", "0.2.0", "c" * 64)]}   # beta 升版：sha 變是正常的
    assert pack_tags.immutable_problems(prev, ok) == []
    bad = {"packs": [entry("alpha", "1.0.0", "d" * 64)]}
    got = pack_tags.immutable_problems(prev, bad)
    assert len(got) == 1 and "alpha 1.0.0" in got[0]


def test_tag_problems_missing_wrong_and_right(repo):
    root, git = repo
    tags = [("alpha", "1.0.0", "alpha/v1.0.0"), ("beta", "0.2.0-alpha.1", "beta/v0.2.0-alpha.1")]
    assert [p.split("：")[1] for p in pack_tags.tag_problems(tags, "HEAD", root)] == ["tag 不存在"] * 2
    git("tag", "alpha/v1.0.0")
    git("commit", "-q", "--allow-empty", "-m", "later")
    git("tag", "beta/v0.2.0-alpha.1")
    got = pack_tags.tag_problems(tags, "HEAD", root)
    assert len(got) == 1 and got[0].startswith("alpha/v1.0.0") and "不是發佈 commit" in got[0]
    git("tag", "-f", "alpha/v1.0.0")
    assert pack_tags.tag_problems(tags, "HEAD", root) == []


def test_tag_problems_unknown_commit(repo):
    root, _ = repo
    assert "找不到發佈 commit" in pack_tags.tag_problems([("a", "1", "a/v1")], "no-such-rev", root)[0]


def test_main_lists_commands_and_check_exit_codes(repo, tmp_path, capsys):
    root, git = repo
    prev = tmp_path / "prev.json"
    prev.write_text(json.dumps({"packs": [entry("alpha", "1.0.0"), entry("beta", "0.1.0")]}), encoding="utf-8")
    base = ["--prev", str(prev), "--root", root]
    assert pack_tags.main(base) == 0
    out = capsys.readouterr().out
    assert "git tag -s beta/v0.2.0-alpha.1 HEAD" in out and "alpha/v1.0.0" not in out
    assert pack_tags.main(base + ["--check"]) == 2                     # tag 還沒建
    git("tag", "beta/v0.2.0-alpha.1")
    assert pack_tags.main(base + ["--check"]) == 0
    idx = tmp_path / "index.json"
    idx.write_text(json.dumps({"packs": [entry("alpha", "1.0.0", "f" * 64)]}), encoding="utf-8")
    assert pack_tags.main(base + ["--index", str(idx)]) == 2           # alpha 1.0.0 的 sha 變了
