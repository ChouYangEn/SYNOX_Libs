"""A0.4：交答案、自評、作保、設定、刪整門課只收本人——經 AI 呼叫被 SYNOX 擋（pack.json 的 callers），AI 的工具清單看不到；
手機入口（remote）只收得到 ans、rate、approve；危險的指令不准 remote。工具自己也再檢查一次（AI 硬叫進來一樣拒）。"""
from isdtelekit.core.registry import AI, TYPED

from synox import policy
from synox.guard.testing import as_origin
from synox.packs import manifest as synox_manifest

from conftest import OWNER_ID, PACKS

from .hbot import q, rig

HUMAN_ONLY = {"ans", "rate", "giveup", "approve", "settings", "course_rm"}
REMOTE_OK = {"ans", "rate", "giveup", "approve"}
AI_HIDDEN = {"courses", "concept_add", "demo"}      # 人打得到；AI 的清單沒有（小模型每輪 12 個工具，0.1.0-alpha.3 起由 outline、unit_add 代替）


def test_manifest_callers():
    m = synox_manifest.read(f"{PACKS}/course-teacher", strict=True)
    callers = m.raw["callers"]
    assert set(callers) == HUMAN_ONLY
    assert {k for k, v in callers.items() if "remote" in v} == REMOTE_OK
    assert all("ai" not in v for v in callers.values())


def test_policy_blocks_ai_for_human_only_commands(host_bot):
    r = rig(host_bot)
    app = r.bot.app
    leaves = {n.name: n for n in app.registry.node("mentor").walk() if not n.is_group}
    assert HUMAN_ONLY < set(leaves)
    owner = app.users.get_or_create(OWNER_ID)
    for name, node in leaves.items():
        assert policy.decide(app, owner, node, via=AI).allowed == (name not in HUMAN_ONLY | AI_HIDDEN), name
        assert node.ai == (name not in HUMAN_ONLY | AI_HIDDEN), name
        with as_origin("telegram", OWNER_ID):
            assert policy.decide(app, owner, node, via=TYPED, chat_id=OWNER_ID).allowed, name
    dangerous = {n for n, node in leaves.items() if str(node.effect).upper() == "DANGER"}
    assert dangerous == {"q_rm", "course_rm"}


def test_ai_cannot_answer_even_if_it_tries(host_bot):
    r = rig(host_bot)
    r.say("/mentor_new 假的課")
    r.say("/mentor_unit_add c1 假單元")
    r.say("/mentor_q_add unit=u1 kind=num stem=假題：1 加 1？ answer=2 check=2 bloom=apply level=1")
    r.press("mt:go")
    results = r.ai(q("ans", text="2"), q("rate", grade="easy"), q("settings", strictness="gentle"),
                   q("approve", ids="q1"), q("course_rm", course="c1"))
    names = r.tool_names()
    assert not names & {f"mentor__{n}" for n in HUMAN_ONLY}
    store = r.store()
    session = store.load({})["session"]
    assert session["cur"]["state"] == "open" and session["cur"]["tries"] == []          # 沒有被 AI 交掉
    assert store.load({})["settings"]["strictness"] == "normal"
    assert "c1" in store.load({}, key="courses")["courses"]
    assert all("✅ 對了" not in x for x in results)


def test_tool_refuses_human_only_commands_from_ai_by_itself(make_bot):
    """第二層（不是邊界）：就算 SYNOX 沒擋，經 AI 的呼叫（api.via_ai）進到工具也拒。"""
    bot = make_bot("course-teacher")
    handler = bot.app.registry.node("mentor.ans").fn           # kit.command 包好的 run(api, chat_id, user, args)

    class ViaAI:
        via_ai = True

        def __init__(self, real):
            self.real = real
            self.sent = []

        def send_message(self, chat_id, text, reply_markup=None, **kw):
            self.sent.append(text)

    api = ViaAI(bot.api)
    handler(api, OWNER_ID, bot.app.users.get_or_create(OWNER_ID), ["2"])
    assert api.sent and "本人" in api.sent[-1]
