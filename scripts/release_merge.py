"""單一（或幾個）工具發佈：把「發佈頁上現在的」跟「這次簽過的 dist/」合併成這次要上傳的那一組檔。

build.py 每次全部重打包，沒改版的工具 sha256 也會變；不可變規則（docs/RELEASING.md）要求沒改版的工具沿用發佈頁上原本的檔與
index.json 那一筆。這支把這件事自動化：不連網、不簽章、不呼叫 gh／git，只讀檔、寫暫存資料夾、印出下一步的指令。

    python scripts/release_merge.py --prev-index release-backup/index-backup-<STAMP>.json \\
        --prev-files <發佈頁上現有檔的資料夾> [--dist dist] [--out release-merge] [guitar ...]

- 不列工具名＝自動偵測：新 index 裡 version 跟舊 index 不同（或舊的沒有）的工具；列了就只發這幾個（而且每個都得真的改版）。
- 輸出（--out，預設 release-merge/，已存在而且不是空的就停）：
    upload/   這次要上傳的檔：改版工具的 <name>-<version>.synoxpack＋別名、tools-<VERSION>.zip、tools.zip、SHA256SUMS、index.json
    index.json 的備份不在這裡（發佈前你自己備份的那份就是 --prev-index）
- index.json：沒改版的每一筆照抄舊的（逐位元組同樣的值），改版的換成新的；其餘欄位照新的 dist/index.json。
- tools zip 與 SHA256SUMS 要「整個發佈頁的檔」才算得出來：沒改版的檔從 --prev-files 拿（sha256 要跟舊 index 那一筆一樣），
  缺了就停並說缺哪個。
- 擋下：改版工具沒簽章、新檔的 sha256 跟新 index 對不上；「發佈」的工具版本沒變（同版本 sha256 不同＝不可變被打破；
  一樣＝本來就沒東西要發）；新工具沒列進名單；目錄版本 library_version 跟舊的不同（那是新的目錄發佈，不走這支）。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import build  # noqa: E402  （只用 index_text、write_tools_zips、write_sums、sha256_of；不 import SYNOX）
import links  # noqa: E402
import sign_dist  # noqa: E402  （has_signature）


class MergeError(Exception):
    """要停下來的問題：訊息直接給人看。"""


def _entries(index: dict) -> dict:
    return {e["name"]: e for e in index["packs"]}


def load_index(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            index = json.load(f)
    except OSError as e:
        raise MergeError(f"讀不到 {path}：{e}")
    except ValueError as e:
        raise MergeError(f"{path} 看不懂：{e}")
    if not isinstance(index, dict) or not isinstance(index.get("packs"), list):
        raise MergeError(f"{path} 沒有 packs 清單：不是 index.json")
    return index


def detect(prev: dict, new: dict) -> list:
    """新 index 裡版本跟舊的不同（或舊的沒有）的工具名，照新 index 的順序。"""
    old = _entries(prev)
    return [e["name"] for e in new["packs"] if e["name"] not in old or old[e["name"]]["version"] != e["version"]]


def release_problems(prev: dict, new: dict, names: list) -> list:
    old, cur = _entries(prev), _entries(new)
    out = []
    for n in names:
        if n not in cur:
            out.append(f"{n}：新的 dist/index.json 裡沒有這個工具")
        elif n in old and old[n]["version"] == cur[n]["version"]:
            if old[n]["sha256"] != cur[n]["sha256"]:
                out.append(f"{n} {cur[n]['version']}：版本沒變但 sha256 不同（不可變被打破）。要改內容就升 pack.json 的 version；"
                           "沒改內容就不要列它，沿用發佈頁上的檔")
            else:
                out.append(f"{n} {cur[n]['version']}：版本沒變，沒有東西要發佈（要發就先升 pack.json 的 version）")
    for n in detect(prev, new):
        if n not in names and n in cur:
            out.append(f"{n} {cur[n]['version']}：版本跟發佈頁上的不同（新工具或改版）但沒列進要發佈的名單；列進來，或確認它不該改版")
    return out


def merge_index(prev: dict, new: dict, names: list) -> dict:
    """舊的沒改版的筆照抄、發佈的換新的；順序跟新 index 一樣，只在舊 index 的（例如已下架）接在最後。"""
    old, cur = _entries(prev), _entries(new)
    merged = dict(new)
    packs = [cur[e["name"]] if e["name"] in names else old.get(e["name"], e) for e in new["packs"]]
    packs += [e for e in prev["packs"] if e["name"] not in cur]
    merged["packs"] = packs
    return merged


def stage(prev_index: str, prev_files: str, dist: str, out: str, names: list = None, say=print, allow_unsigned: bool = False) -> dict:
    """合併。出任何問題丟 MergeError、不留下半成品。回 {"released": [...], "upload": [...], "out": 資料夾, "index": 合併後的 index}。"""
    prev, new = load_index(prev_index), load_index(os.path.join(dist, links.INDEX_FILE))
    if prev.get("library_version") != new.get("library_version"):
        raise MergeError(f"目錄版本不同（舊 {prev.get('library_version')}、新 {new.get('library_version')}）：這是新的目錄發佈，不走 release_merge；"
                         "單一工具發佈時 VERSION 不動")
    auto = not names
    names = detect(prev, new) if auto else list(dict.fromkeys(names))
    if not names:
        raise MergeError("沒有任何工具改版（新舊 index 的版本都一樣）：沒東西要發佈")
    problems = release_problems(prev, new, names)
    if problems:
        raise MergeError("不能發佈：\n" + "\n".join("  - " + p for p in problems))
    cur = _entries(new)
    for n in names:                                    # 新檔要簽過、跟新 index 對得上
        for f in (cur[n]["file"], links.alias_file(n)):
            path = os.path.join(dist, f)
            if not os.path.isfile(path):
                raise MergeError(f"{dist} 裡缺 {f}（先 build.py、sign_dist.py）")
            if build.sha256_of(path) != cur[n]["sha256"]:
                raise MergeError(f"{f} 的 sha256 跟新 index.json 對不上：先跑 sign_dist.py --check")
            if not allow_unsigned and not sign_dist.has_signature(path):
                raise MergeError(f"{f} 沒簽章：先 sign_dist.py 簽（擁有者電腦）")
    merged = merge_index(prev, new, names)
    old = _entries(prev)
    missing = []
    for e in merged["packs"]:                          # 沒改版的檔要在 --prev-files、而且 sha256 跟舊 index 一樣
        if e["name"] in names:
            continue
        path = os.path.join(prev_files, e["file"])
        if not os.path.isfile(path):
            missing.append(e["file"])
        elif build.sha256_of(path) != old[e["name"]]["sha256"]:
            raise MergeError(f"{path} 的 sha256 跟舊 index.json 那一筆不同：--prev-files 要放發佈頁上原本的檔（gh release download）")
    if missing:
        raise MergeError(f"--prev-files（{prev_files}）缺沒改版工具的檔，tools zip／SHA256SUMS 算不出來：\n"
                         + "\n".join("  - " + m for m in missing)
                         + "\n把發佈頁上的 .synoxpack 全部下載到那個資料夾再跑（gh release download <TAG> -p '*.synoxpack'）")
    if os.path.exists(out) and os.listdir(out):
        raise MergeError(f"{out} 已存在而且不是空的：換個 --out 或先刪掉")
    work = tempfile.mkdtemp(prefix="release-merge-")
    try:
        for e in merged["packs"]:                      # 完整的發佈頁檔組：改版的來自 dist，其餘來自 prev-files
            src = dist if e["name"] in names else prev_files
            shutil.copyfile(os.path.join(src, e["file"]), os.path.join(work, e["file"]))
            shutil.copyfile(os.path.join(src, e["file"]), os.path.join(work, links.alias_file(e["name"])))
        with open(os.path.join(work, links.INDEX_FILE), "w", encoding="utf-8", newline="\n") as f:
            f.write(build.index_text(merged))
        zip_name = f"tools-{merged.get('library_version')}.zip"
        build.write_tools_zips(merged, work, zip_name)
        files = {e["file"] for e in merged["packs"]} | {links.alias_file(e["name"]) for e in merged["packs"]}
        build.write_sums(work, files | {zip_name, links.TOOLS_ALIAS, links.INDEX_FILE})
        upload = []
        for n in names:
            upload += [cur[n]["file"], links.alias_file(n)]
        upload += [zip_name, links.TOOLS_ALIAS, links.SUMS_FILE, links.INDEX_FILE]   # index.json 最後
        up_dir = os.path.join(out, "upload")
        os.makedirs(up_dir, exist_ok=True)
        for f in upload:
            shutil.copyfile(os.path.join(work, f), os.path.join(up_dir, f))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return {"released": names, "upload": upload, "out": out, "index": merged}


def next_steps(result: dict, prev_index: str) -> list:
    up = os.path.join(result["out"], "upload")
    last = result["upload"][-1]
    body = [os.path.join(up, f) for f in result["upload"][:-1]]
    lines = ["", "上傳（擁有者；順序：先備份舊 index.json，index.json 最後才換）：",
             "  gh release upload \"$TAG\" -R \"$REPO\" --clobber " + " ".join(body),
             f"  gh release upload \"$TAG\" -R \"$REPO\" --clobber {os.path.join(up, last)}",
             "", "工具 tag（簽章、發佈 commit 由你填）：",
             f"  python scripts/pack_tags.py --prev {prev_index} --index {os.path.join(up, links.INDEX_FILE)} --commit \"$RELEASE_COMMIT\""]
    for e in result["index"]["packs"]:
        if e["name"] in result["released"]:
            lines.append(f"  git tag -s {e['name']}/v{e['version']} \"$RELEASE_COMMIT\" -m \"{e['name']} {e['version']}\"")
    lines += [f"  python scripts/pack_tags.py --prev {prev_index} --check --commit \"$RELEASE_COMMIT\"",
              "  （git tag -v、git push origin <tag> 照 docs/RELEASING.md）"]
    return lines


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    p = argparse.ArgumentParser(description="合併發佈頁現有檔與這次簽過的 dist/，只留下要上傳的檔")
    p.add_argument("names", nargs="*", help="這次要發佈的工具（預設：自動偵測版本有變的）")
    p.add_argument("--prev-index", required=True, help="發佈前備份的 index.json（發佈頁上現在的）")
    p.add_argument("--prev-files", required=True, help="發佈頁上現有 .synoxpack 的資料夾（沒改版的檔從這裡拿）")
    p.add_argument("--dist", default="dist", help="簽過的 dist/（預設 dist）")
    p.add_argument("--out", default="release-merge", help="輸出資料夾（預設 release-merge）")
    p.add_argument("--allow-unsigned", action="store_true",
                   help="允許改版工具還沒簽章（先上傳未簽的檔、之後簽了再覆蓋；預設不允許）")
    a = p.parse_args(argv)
    try:
        result = stage(a.prev_index, a.prev_files, a.dist, a.out, a.names, allow_unsigned=a.allow_unsigned)
    except MergeError as e:
        print(f"❌ {e}")
        return 2
    print("✅ 發佈：" + "、".join(f"{e['name']} {e['version']}" for e in result["index"]["packs"] if e["name"] in result["released"]))
    print(f"要上傳的檔（{os.path.join(result['out'], 'upload')}）：")
    for f in result["upload"]:
        print("  " + f)
    print("\n".join(next_steps(result, a.prev_index)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
