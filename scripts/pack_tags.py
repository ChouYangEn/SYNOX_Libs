"""每個工具各自的版本 tag（docs/RELEASING.md「兩層版本」）：

    python scripts/pack_tags.py --prev <上一版發佈的 index.json>              列出這次發佈要建的 <name>/v<version> 與 `git tag -s` 指令
    python scripts/pack_tags.py --prev <上一版 index.json> --index dist/index.json   另外檢查「同名同版本，sha256 不能變」
    python scripts/pack_tags.py --prev <上一版 index.json> --check [--commit <發佈 commit>]   檢查這些 tag 都存在、都指到發佈 commit

規則：
- 「這次要建的 tag」＝ pack.json 的 version 跟上一版 index.json 裡同名工具的 version 不同（或上一版沒有這個工具）。
  只看 packs/ 的公開工具（私人工具 "publish": false 不發佈、不打 tag）；外觀（costumes/）不打 tag。
- 不可變（immutability）：上一版 index.json 已經有 <name> <version>，這次同名同版本的 sha256 就不能變。
  `--index` 要給**簽過、sign_dist.py 重算後**的 dist/index.json（沒簽的檔 sha256 本來就不同，不能拿來比）。
- 上一版 index.json：從發佈頁下載的那一份（RELEASING.md 上傳步驟 a 會備份在 release-backup/）；這支不連網。
- 這支不簽章、不建 tag：只印指令，由擁有者在自己電腦執行。唯一呼叫的外部程式是唯讀的 git（--check）。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tag_name(name: str, version: str) -> str:
    return f"{name}/v{version}"


def current_versions(root: str = ROOT) -> dict:
    """{name: version}：packs/ 的公開工具（略過 _ 開頭的資料夾與 "publish": false 的私人工具）。"""
    out = {}
    packs = os.path.join(root, "packs")
    for n in sorted(os.listdir(packs)):
        path = os.path.join(packs, n, "pack.json")
        if n.startswith("_") or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        if raw.get("publish", True) is not True:
            continue
        out[raw["name"]] = raw["version"]
    return out


def load_index(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def released_versions(index: dict) -> dict:
    """{name: version}：index.json 裡的工具（略過外觀 kind=theme）。"""
    return {e["name"]: e["version"] for e in index.get("packs", []) if e.get("kind") != "theme"}


def new_tags(prev_index: dict, versions: dict) -> list:
    """這次發佈要建的 [(name, version, tag)]：版本跟上一版不同、或上一版沒有。"""
    prev = released_versions(prev_index)
    return [(n, v, tag_name(n, v)) for n, v in sorted(versions.items()) if prev.get(n) != v]


def immutable_problems(prev_index: dict, index: dict) -> list:
    """同名同版本、sha256 卻變了的工具（已發佈的 <name> <version> 不能換內容）。"""
    prev = {(e["name"], e["version"]): e.get("sha256") for e in prev_index.get("packs", [])}
    return [f"{e['name']} {e['version']}：sha256 跟上一版發佈的不同（已發佈的版本不能換內容；要改就升 version）"
            for e in index.get("packs", [])
            if (e["name"], e["version"]) in prev and prev[(e["name"], e["version"])] != e.get("sha256")]


def _git(args: list, root: str) -> str:
    done = subprocess.run(["git", "-C", root] + args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True)
    return done.stdout.strip() if done.returncode == 0 else ""


def tag_problems(tags: list, commit: str, root: str = ROOT) -> list:
    """每個 tag 都要存在、而且指到發佈 commit。"""
    want = _git(["rev-parse", commit + "^{commit}"], root)
    if not want:
        return [f"找不到發佈 commit：{commit}"]
    out = []
    for _n, _v, tag in tags:
        got = _git(["rev-parse", "--verify", "-q", f"refs/tags/{tag}^{{commit}}"], root)
        if not got:
            out.append(f"{tag}：tag 不存在")
        elif got != want:
            out.append(f"{tag}：指到 {got[:12]}，不是發佈 commit {want[:12]}")
    return out


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    p = argparse.ArgumentParser(description="每個工具各自的版本 tag：列出、檢查、不可變檢查")
    p.add_argument("--prev", required=True, help="上一版發佈的 index.json（發佈頁下載、或 release-backup/ 裡的備份）")
    p.add_argument("--index", default=None, help="這次簽過的 dist/index.json：同名同版本的 sha256 不能跟 --prev 不同")
    p.add_argument("--check", action="store_true", help="檢查這些 tag 都存在、都指到發佈 commit")
    p.add_argument("--commit", default="HEAD", help="發佈 commit（預設 HEAD）")
    p.add_argument("--root", default=ROOT, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    prev = load_index(args.prev)
    tags = new_tags(prev, current_versions(args.root))
    bad = []
    if args.index:
        bad += immutable_problems(prev, load_index(args.index))
    if args.check:
        bad += tag_problems(tags, args.commit, args.root)
    for line in bad:
        print("  - " + line)
    if bad:
        print("❌ 有問題（上面）")
        return 2
    if args.check:
        print(f"✅ {len(tags)} 個工具 tag 都在、都指到 {args.commit}" if tags else "✅ 這次沒有工具改版，不用建工具 tag")
        return 0
    if not tags:
        print("這次沒有工具改版：不用建工具 tag。")
        return 0
    print(f"這次要建的工具 tag（{len(tags)} 個；在擁有者電腦、發佈 commit 上簽，指令照抄）：")
    for n, v, tag in tags:
        print(f"git tag -s {tag} {args.commit} -m \"{n} {v}\"")
    print("推上去：git push origin " + " ".join(t for _n, _v, t in tags))
    return 0


if __name__ == "__main__":
    sys.exit(main())
