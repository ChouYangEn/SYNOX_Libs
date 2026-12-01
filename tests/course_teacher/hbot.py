"""自學家教的整合測試工具：真的 SYNOX（host_bot：真的 loader、保管箱、權限、callers）＋固定劇本的假 AI。

- Rig.say(text)：本人打字；回這一次之後新送出的訊息（純文字）。
- Rig.press(data)：本人按按鈕（data＝callback_data）。
- Rig.ai(*steps)：假 AI 這一輪依序叫這些工具（{"tool": …, "args": …}），最後說一句話；回 AI 這一輪拿到的全部工具結果。
- 「現在」固定（pack 模組的 now）。課程、題目都是假的。"""
import re
import sys
from datetime import datetime, timedelta

from isdtelekit.testing import OWNER_ID

NAME = "course-teacher"
NOW = datetime(2030, 3, 5, 9, 30)


class Rig:
    def __init__(self, bot, user=OWNER_ID):
        self.bot = bot
        self.user = user
        self.module = sys.modules["synox_pack_course_teacher"]
        self.set_now(NOW)

    def set_now(self, when):
        self.when = when
        self.module.now = lambda: self.when

    def later(self, **kw):
        self.set_now(self.when + timedelta(**kw))

    @property
    def api(self):
        return self.bot.api

    def _new_since(self, n):
        return [m for m in self.api.sent[n:] if m.chat_id == self.user]

    def say(self, text):
        n = len(self.api.sent)
        self.bot.say(self.user, text, chat_id=self.user)
        return "\n".join(m.text for m in self._new_since(n))

    def press(self, data):
        n = len(self.api.sent)
        self.bot.press(self.user, data, chat_id=self.user)
        return "\n".join(m.text for m in self._new_since(n))

    def buttons(self):
        return self.bot.buttons(chat_id=self.user)

    def question(self):
        """最後一則出題的訊息（帶 mt: 按鈕的）→ (text, buttons)。"""
        for m in reversed(self.api.sent):
            if m.chat_id == self.user and m.reply_markup:
                data = [b.get("callback_data", "") for row in m.reply_markup.get("inline_keyboard", []) for b in row]
                if any(d.startswith("mt:") and d.count(":") == 3 for d in data):
                    return m.text, data
        return "", []

    def button(self, act):
        _text, data = self.question()
        return next(d for d in data if d.endswith(":" + act))

    def letters(self, *wanted):
        """出題訊息上（打亂過的）選項 → 本人看到的字母（例 "B,D"）。"""
        text, _data = self.question()
        shown = {line[3:]: line[0] for line in text.splitlines() if re.match(r"^[A-J]\. ", line)}
        return ",".join(shown[w] for w in wanted)

    def choice_button(self, wanted):
        text, data = self.question()
        letter = next(line.split(".")[0] for line in text.splitlines() if re.match(r"^[A-J]\. ", line)
                      and line[3:] == wanted)
        return next(d for d in data if d.endswith(":a" + str("ABCDEFGHIJ".index(letter))))

    @property
    def adapter(self):
        return self.bot.app.extras["synox_agent"].adapter

    def ai(self, *steps, user_text="請幫我"):
        adapter = self.adapter
        before = len(adapter.calls)
        adapter.script.extend(list(steps) + ["好"])
        self.bot.talk(self.user, user_text)
        out = []
        for messages, _tools in adapter.calls[before:]:
            if messages and messages[-1].role == "tool":
                out.append(messages[-1].content)
        return out

    def tool_names(self):
        return {t.name for t in self.adapter.calls[-1][1]}

    def store(self):
        pack = next(p for p in self.bot.app.extras["synox_packs"] if p.name == NAME)
        return pack.store.of(self.bot.app.users.get_or_create(self.user))


def rig(host_bot, script=None):
    return Rig(host_bot(list(script or [])))


def q(tool, **args):
    return {"tool": f"mentor__{tool}", "args": {k: str(v) for k, v in args.items()}}
