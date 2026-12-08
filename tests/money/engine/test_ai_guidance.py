"""給小模型的說明（不需要 SYNOX）：list 的編號放最前面、rm／list 的情境寫明鏈、SKILL 有「隨機刪」。"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3] / "packs" / "money"


def test_list_and_rm_scenarios_chain():
    src = (ROOT / "bridge" / "ledger.py").read_text(encoding="utf-8")
    assert "def list_line" in src and 'f"#{t[\'id\']} "' in src
    assert "money__list" in re.search(r'Cmd\("rm".*?positional=1', src, re.S).group(0)
    assert "#編號" in re.search(r'Cmd\("list".*?positional=1\)', src, re.S).group(0)
    for m in re.finditer(r'ai=\{"scenario": "([^"]+)"', src):
        assert len(m.group(1)) <= 120


def test_skill_guides_random_delete():
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert "隨機刪" in skill and "money__list" in skill
    assert "重新 `money__list`" in (ROOT / "skills" / "record.md").read_text(encoding="utf-8")
