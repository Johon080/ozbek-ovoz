"""Suhbat miyasi: Claude Messages API (streaming + tools).

Jonli telefon suhbatida har bir navbat 1-2 soniyada javob berishi kerak, shuning uchun agent sikli shu
serverning o'zida (Messages API) aylanadi: matn oqim bilan keladi, har bir tugagan gap darhol ovozga
beriladi, vositalar (yozilish, va'da, yakunlash) shu yerda bajariladi.
"""
from __future__ import annotations

import difflib
import json
import logging
import re
from typing import Awaitable, Callable

from ..config import settings
from .tools import ToolContext, ToolInputError, run_tool

log = logging.getLogger("ozbek-ovoz.brain")

FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1",
                   "claude-fable-5", "claude-mythos-5-2", "claude-mythos-5-1"}
REFUSAL_LINE = "[mehribon] Kechirasiz, bu masalada yordam bera olmayman. Mutaxassisimiz siz bilan bogʻlanadi."
ERROR_LINE = "[mehribon] Kechirasiz, aloqada uzilish boʻldi. Keyinroq sizga qayta qoʻngʻiroq qilamiz."


class SentenceChunker:
    """Oqim bilan kelayotgan matnni tugagan gaplarga bo'ladi (TTS'ga tezroq berish uchun)."""

    _END = re.compile(r"([.!?…]+[\"'»)]?)(\s+)|\n+")

    def __init__(self, min_chars: int = 18):
        self.buf = ""
        self.scan_from = 0
        self.min_chars = min_chars
        self.count = 0

    def feed(self, text: str) -> list[str]:
        self.buf += text
        out: list[str] = []
        while True:
            m = self._END.search(self.buf, self.scan_from)
            if not m:
                break
            cut = m.end(1) if m.group(1) else m.start()
            candidate = self.buf[:cut].strip()
            if not candidate:
                self.buf, self.scan_from = self.buf[m.end():], 0
                continue
            # birinchi gapni darhol aytamiz; keyingi juda qisqa gaplar keyingisi bilan birga ketadi
            if self.count == 0 or len(candidate) >= self.min_chars:
                out.append(candidate)
                self.count += 1
                self.buf, self.scan_from = self.buf[m.end():], 0
            else:
                self.scan_from = m.end()
        return out

    def flush(self) -> list[str]:
        rest, self.buf, self.scan_from = self.buf.strip(), "", 0
        if rest:
            self.count += 1
            return [rest]
        return []


def clean_assistant_content(content: list) -> list:
    """Server-side fallback bo'lsa, oxirgi `fallback` blokidan oldingi thinking/tool_use bloklarini tashlaymiz."""
    idx = max((i for i, b in enumerate(content) if getattr(b, "type", None) == "fallback"), default=None)
    if idx is None:
        return list(content)
    return [b for i, b in enumerate(content) if i >= idx or getattr(b, "type", None) == "text"]


def _plain(text: str) -> str:
    return re.sub(r"[^\w ]+", "", re.sub(r"\[[^\]]*\]", "", text.lower())).strip()


def already_said(sentence: str, spoken: list[str]) -> bool:
    """Model xayrlashuvni ham matn, ham `say` maydonida yozib yuborgan bo'lsa, ikki marta aytmaymiz."""
    target = _plain(sentence)
    if not target:
        return True
    tail = _plain(" ".join(spoken[-3:]))
    return target in tail or difflib.SequenceMatcher(None, target, tail[-len(target) * 2:]).ratio() > 0.8


def _client():
    import anthropic                        # og'ir kutubxona: faqat agent ulangan bo'lsa yuklanadi
    return anthropic.AsyncAnthropic(timeout=45.0, max_retries=2)


class AgentBrain:
    def __init__(self, system: str, tools: list[dict], ctx: ToolContext, client=None, model: str | None = None,
                 effort: str | None = None, max_tool_rounds: int = 6):
        self.system = system
        self.tools = tools
        self.ctx = ctx
        self.client = client or _client()
        self.model = model or settings.AGENT_MODEL
        self.effort = effort or settings.AGENT_EFFORT
        self.max_tool_rounds = max_tool_rounds
        self.messages: list[dict] = []

    def _request_kwargs(self) -> dict:
        kwargs: dict = {
            "model": self.model,
            "max_tokens": 16000,
            "system": self.system,
            "messages": self.messages,
            "output_config": {"effort": self.effort},
            "cache_control": {"type": "ephemeral"},
        }
        if self.tools:
            kwargs["tools"] = self.tools
        if self.model in FALLBACK_MODELS:
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"
        if settings.AGENT_FAST and self.model == "claude-opus-5-5":
            kwargs["speed"] = "fast"
        return kwargs

    async def respond(self, user_text: str, on_sentence: Callable[[str], Awaitable[None]] | None = None) -> str:
        """Foydalanuvchi gapiga javob beradi. Har bir tugagan gap on_sentence orqali darhol aytiladi."""
        import anthropic
        self.messages.append({"role": "user", "content": user_text})
        spoken: list[str] = []

        async def emit(sentence: str) -> None:
            spoken.append(sentence)
            if on_sentence:
                await on_sentence(sentence)

        for _round in range(self.max_tool_rounds):
            chunker = SentenceChunker()
            final = None
            for attempt in range(3):
                try:
                    async with self.client.beta.messages.stream(**self._request_kwargs()) as stream:
                        async for event in stream:
                            if event.type == "text":
                                for s in chunker.feed(event.text):
                                    await emit(s)
                        final = await stream.get_final_message()
                    break
                except ValueError:
                    # vosita kirishidagi buzilgan JSON: navbatni qayta so'raymiz (javob beradigan tool_use_id yo'q)
                    log.warning("tool input JSON parse failed, retrying turn")
                    chunker = SentenceChunker()
                    continue
                except anthropic.APIConnectionError:
                    log.exception("Claude connection error")
                    await emit(ERROR_LINE)
                    self.ctx.ended, self.ctx.outcome = True, self.ctx.outcome or "other"
                    self.ctx.summary = self.ctx.summary or "Texnik uzilish (Claude bilan aloqa yo'q)"
                    return " ".join(spoken)
                except anthropic.APIStatusError as e:
                    log.error("Claude API error %s: %s", e.status_code, e.message)
                    await emit(ERROR_LINE)
                    self.ctx.ended, self.ctx.outcome = True, self.ctx.outcome or "other"
                    self.ctx.summary = self.ctx.summary or f"Texnik xato (Claude API {e.status_code})"
                    return " ".join(spoken)
            if final is None:
                await emit(ERROR_LINE)
                self.ctx.ended = True
                return " ".join(spoken)

            if final.stop_reason == "refusal":
                # qisman javobni tarixga qo'shmaymiz
                await emit(REFUSAL_LINE)
                self.ctx.ended, self.ctx.outcome = True, self.ctx.outcome or "other"
                self.ctx.summary = self.ctx.summary or "Model javob berishdan bosh tortdi; operator bog'lanishi kerak."
                return " ".join(spoken)

            for s in chunker.flush():
                await emit(s)

            content = clean_assistant_content(final.content)
            self.messages.append({"role": "assistant", "content": content})
            tool_uses = [b for b in content if getattr(b, "type", None) == "tool_use"]
            if not tool_uses:
                return " ".join(spoken)
            if final.stop_reason == "max_tokens":
                log.error("tool input truncated by max_tokens")
                self.ctx.ended = True
                return " ".join(spoken)

            results = []
            for block in tool_uses:
                try:
                    out = await run_tool(self.ctx, block.name, block.input)
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": out})
                except ToolInputError as e:
                    results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                                    "content": json.dumps({"INVALID_INPUT": str(e)})})
                except Exception as e:  # vosita ichidagi kutilmagan xato
                    log.exception("tool %s failed", block.name)
                    results.append({"type": "tool_result", "tool_use_id": block.id, "is_error": True,
                                    "content": f"Tool error: {e}"})
            self.messages.append({"role": "user", "content": results})
            while self.ctx.pending_say:
                sentence = self.ctx.pending_say.pop(0)
                if not already_said(sentence, spoken):
                    await emit(sentence)
            if self.ctx.ended or self.ctx.transfer_requested:
                return " ".join(spoken)
        return " ".join(spoken)
