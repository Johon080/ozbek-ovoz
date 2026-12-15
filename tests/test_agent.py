"""Agent miyasi (Claude oqimi soxta), vositalar va ssenariylar."""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from app.agent import brain as brain_mod
from app.agent.brain import ERROR_LINE, REFUSAL_LINE, AgentBrain, SentenceChunker, already_said, clean_assistant_content
from app.agent.scenarios import SCENARIOS, build_system_prompt
from app.agent.tools import TOOL_DEFS, ToolContext, ToolInputError, free_slots, run_tool, tool_schemas, validate
from app.config import settings
from conftest import FakeClient, response, text_block, tool_block

TZ = settings.tz
NOW = datetime(2026, 12, 14, 10, 0, tzinfo=TZ)   # dushanba


def ctx_for(db, **kw):
    return ToolContext(db=db, call_id="c1", phone="+998901234567", name="Aziz", scenario=kw.pop("scenario", "zapis"),
                       now=lambda: NOW, **kw)


# ---------------------------------------------------------------- gap bo'luvchi
def test_sentence_chunker_streams_first_sentence_fast():
    ch = SentenceChunker()
    out = ch.feed("Assalomu alaykum! Men Madina, ")
    assert out == ["Assalomu alaykum!"]
    out = ch.feed("kompaniya yordamchisiman. Ha. Sizga qanday yordam bera olaman?")
    # qisqa "Ha." keyingi gap bilan birlashadi; oxirgi gap oqim tugagach (flush) chiqadi
    assert out == ["Men Madina, kompaniya yordamchisiman."]
    assert ch.flush() == ["Ha. Sizga qanday yordam bera olaman?"]
    assert ch.flush() == []
    ch.feed("Oxirgi gap")
    assert ch.flush() == ["Oxirgi gap"]


def test_already_said():
    assert already_said("Xayr, salomat boʻling!", ["Rahmat.", "[mehribon] Xayr, salomat boʻling!"])
    assert already_said("Xayr!", ["Rahmat, xayr!"])
    assert not already_said("Xayr, salomat boʻling!", ["Ertaga soat oʻnda kutamiz."])


# ---------------------------------------------------------------- so'rov parametrlari
def test_request_kwargs_opus_has_fallbacks(db):
    b = AgentBrain("sys", tool_schemas(["end_call"]), ctx_for(db), client=FakeClient([]))
    kw = b._request_kwargs()
    assert kw["model"] == "claude-opus-5-5"
    assert kw["fallbacks"] == "default" and kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert kw["output_config"] == {"effort": "low"}
    assert kw["cache_control"] == {"type": "ephemeral"}
    assert "thinking" not in kw and "temperature" not in kw
    assert all(t["eager_input_streaming"] for t in kw["tools"])


def test_request_kwargs_haiku_no_fallbacks(db):
    b = AgentBrain("sys", [], ctx_for(db), client=FakeClient([]), model="claude-haiku-5-5")
    kw = b._request_kwargs()
    assert "fallbacks" not in kw and "betas" not in kw and "tools" not in kw


def test_clean_assistant_content_drops_blocks_before_fallback():
    blocks = [SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text="Salom"),
              SimpleNamespace(type="tool_use"), SimpleNamespace(type="fallback"), SimpleNamespace(type="thinking"),
              SimpleNamespace(type="text", text="Davomi")]
    kinds = [b.type for b in clean_assistant_content(blocks)]
    assert kinds == ["text", "fallback", "thinking", "text"]


# ---------------------------------------------------------------- javob sikli
def run(coro):
    return asyncio.run(coro)


def test_plain_reply_streams_sentences(db):
    client = FakeClient([response([text_block("Assalomu alaykum! Sizga qanday yordam bera olaman?")])])
    b = AgentBrain("sys", [], ctx_for(db), client=client)
    said = []

    async def on_sentence(s):
        said.append(s)
    run(b.respond("Salom", on_sentence))
    assert said == ["Assalomu alaykum!", "Sizga qanday yordam bera olaman?"]
    assert [m["role"] for m in b.messages] == ["user", "assistant"]


def test_tool_round_trip_and_history(db):
    client = FakeClient([
        response([text_block("Bir daqiqa, tekshirib koʻraman."),
                  tool_block("get_free_slots", {"date": "2026-12-15", "service": "Konsultatsiya"})], "tool_use"),
        response([text_block("Ertaga soat toʻqqizda boʻsh joy bor.")]),
    ])
    b = AgentBrain("sys", tool_schemas(SCENARIOS["zapis"]["tools"]), ctx_for(db), client=client)
    said = []

    async def on_sentence(s):
        said.append(s)
    run(b.respond("Ertaga yozilsam boʻladimi?", on_sentence))
    assert said == ["Bir daqiqa, tekshirib koʻraman.", "Ertaga soat toʻqqizda boʻsh joy bor."]
    roles = [m["role"] for m in b.messages]
    assert roles == ["user", "assistant", "user", "assistant"]
    result = b.messages[2]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "toolu_1"
    assert "09:00" in result["content"]
    # ikkinchi so'rov birinchisining tarixini o'zgartirmasdan davom ettiradi (append-only)
    assert client.calls[1]["messages"][:2] == client.calls[0]["messages"][:1] + [b.messages[1]]


def test_end_call_say_spoken_once(db):
    ctx = ctx_for(db)
    client = FakeClient([response([tool_block("end_call", {"say": "Xayr, salomat boʻling!", "outcome": "booked",
                                                           "summary": "Yozildi"})], "tool_use")])
    b = AgentBrain("sys", tool_schemas(["end_call"]), ctx, client=client)
    said = []

    async def on_sentence(s):
        said.append(s)
    run(b.respond("Rahmat", on_sentence))
    assert said == ["Xayr, salomat boʻling!"]
    assert ctx.ended and ctx.outcome == "booked"


def test_end_call_duplicate_goodbye_not_repeated(db):
    ctx = ctx_for(db)
    client = FakeClient([response([text_block("Xayr, salomat boʻling!"),
                                   tool_block("end_call", {"say": "Xayr, salomat boʻling!", "outcome": "other",
                                                           "summary": "-"})], "tool_use")])
    b = AgentBrain("sys", tool_schemas(["end_call"]), ctx, client=client)
    said = []

    async def on_sentence(s):
        said.append(s)
    run(b.respond("Boʻldi", on_sentence))
    assert said == ["Xayr, salomat boʻling!"]


def test_invalid_tool_input_returns_error_result(db):
    client = FakeClient([
        response([tool_block("book_appointment", {"customer_name": "Aziz"})], "tool_use"),
        response([text_block("Qaysi xizmat kerak?")]),
    ])
    b = AgentBrain("sys", tool_schemas(SCENARIOS["zapis"]["tools"]), ctx_for(db), client=client)
    run(b.respond("Yozib qoʻying"))
    result = b.messages[2]["content"][0]
    assert result["is_error"] is True and "INVALID_INPUT" in result["content"]


def test_refusal_not_added_to_history(db):
    ctx = ctx_for(db)
    client = FakeClient([response([text_block("Qisman")], "refusal")])
    b = AgentBrain("sys", [], ctx, client=client)
    said = []

    async def on_sentence(s):
        said.append(s)
    run(b.respond("...", on_sentence))
    assert said[-1] == REFUSAL_LINE and ctx.ended
    assert [m["role"] for m in b.messages] == ["user"]


def test_value_error_retries_turn(db):
    client = FakeClient([ValueError("bad json"), response([text_block("Mana javob.")])])
    b = AgentBrain("sys", [], ctx_for(db), client=client)
    out = run(b.respond("Salom"))
    assert out == "Mana javob." and len(client.calls) == 2


def test_api_error_ends_politely(db):
    ctx = ctx_for(db)
    err = anthropic.APIStatusError("boom", response=httpx.Response(529, request=httpx.Request("POST", "https://x")),
                                   body=None)
    b = AgentBrain("sys", [], ctx, client=FakeClient([err]))
    said = []

    async def on_sentence(s):
        said.append(s)
    run(b.respond("Salom", on_sentence))
    assert said == [ERROR_LINE] and ctx.ended and "529" in ctx.summary


# ---------------------------------------------------------------- vositalar
def test_tool_schemas_valid():
    for name, tool in TOOL_DEFS.items():
        schema = tool["input_schema"]
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])
    for sc in SCENARIOS.values():
        assert "end_call" in sc["tools"]
        assert len(tool_schemas(sc["tools"])) == len(sc["tools"])


def test_validate():
    with pytest.raises(ToolInputError):
        validate("opt_out", {})
    with pytest.raises(ToolInputError):
        validate("record_payment_promise", {"date": "2026-12-20", "amount": "100", "note": ""})
    with pytest.raises(ToolInputError):
        validate("end_call", {"say": "", "outcome": "nope", "summary": ""})
    with pytest.raises(ToolInputError):
        validate("opt_out", {"reason": "x", "extra": 1})
    assert validate("opt_out", {"reason": "x"}) == {"reason": "x"}


def test_free_slots_and_booking(db):
    day = datetime(2026, 12, 15, tzinfo=TZ)
    slots = free_slots(db, day, "Konsultatsiya", NOW)
    assert slots[0] == "09:00" and slots[-1] == "17:30" and len(slots) == 18
    today = free_slots(db, NOW, "", NOW)
    assert today[0] == "11:00"   # 30 daqiqalik zaxira, 10:00 dan keyin

    ctx = ctx_for(db)
    ok = run(run_tool(ctx, "book_appointment", {"customer_name": "Aziz", "phone": "", "service": "Konsultatsiya",
                                                "start": "2026-12-15 09:00", "note": ""}))
    assert ok.startswith("Booked") and ctx.outcome == "booked"
    again = run(run_tool(ctx, "book_appointment", {"customer_name": "Bek", "phone": "901112233",
                                                   "service": "Konsultatsiya", "start": "2026-12-15 09:00", "note": ""}))
    assert again.startswith("ERROR")
    assert "09:00" not in free_slots(db, day, "Konsultatsiya", NOW)
    sunday = run(run_tool(ctx, "get_free_slots", {"date": "2026-12-20", "service": ""}))
    assert "Nearest free day 2026-12-21" in sunday


def test_payment_promise(db):
    ctx = ctx_for(db, scenario="qarz")
    assert run(run_tool(ctx, "record_payment_promise", {"date": "2026-12-01", "amount": 0, "note": ""})).startswith("ERROR")
    out = run(run_tool(ctx, "record_payment_promise", {"date": "2026-12-20", "amount": 500000, "note": "qisman"}))
    assert "2026-12-20" in out and ctx.outcome == "promise_to_pay"
    assert db.promises()[0]["amount"] == 500000


def test_callbacks_assistant_vs_operator(db):
    ctx = ctx_for(db, scenario="qarz")
    run(run_tool(ctx, "schedule_callback", {"by": "assistant", "when": "2026-12-14 18:00", "reason": "band",
                                            "phone": "", "name": ""}))
    run(run_tool(ctx, "schedule_callback", {"by": "operator", "when": "2026-12-15 11:00", "reason": "nizo",
                                            "phone": "", "name": ""}))
    rows = {r["status"]: r for r in db.calls()}
    assert set(rows) == {"retry", "operator_task"}
    assert rows["retry"]["next_attempt_at"] == "2026-12-14T13:00:00+00:00"   # Toshkent UTC+5
    assert rows["operator_task"]["summary"] == "nizo"
    past = run(run_tool(ctx, "schedule_callback", {"by": "assistant", "when": "2026-12-13 18:00", "reason": "x",
                                                   "phone": "", "name": ""}))
    assert past.startswith("ERROR")


def test_opt_out_blocks_pending_calls(db):
    db.create_call("qarz", "+998901234567", "Aziz")
    ctx = ctx_for(db, scenario="qarz")
    run(run_tool(ctx, "opt_out", {"reason": "bezovta qilmang"}))
    assert db.is_opted_out("+998901234567")
    assert db.calls()[0]["status"] == "opted_out"


def test_transfer(db, monkeypatch):
    ctx = ctx_for(db)
    out = run(run_tool(ctx, "transfer_to_human", {"say": "Kuting", "reason": "savol"}))
    assert "No operator" in out and not ctx.transfer_requested and not ctx.pending_say
    monkeypatch.setattr(settings, "OPERATOR_PHONE", "+998901112233")
    ctx = ctx_for(db, can_transfer=True)
    run(run_tool(ctx, "transfer_to_human", {"say": "Iltimos, kuting.", "reason": "savol"}))
    assert ctx.transfer_requested and ctx.pending_say == ["Iltimos, kuting."]


# ---------------------------------------------------------------- ssenariylar
def test_system_prompts():
    p = build_system_prompt("qarz", phone="+998901234567", name="Aziz", vars={"summa": "1 200 000", "_secret": "x"},
                            now=NOW)
    assert "Identity first" in p and "summa: 1 200 000" in p and "_secret" not in p
    assert "2026-12-14 (dushanba)" in p
    web = build_system_prompt("maslahatchi", channel="web")
    assert "website" in web
    for key in SCENARIOS:
        assert build_system_prompt(key, now=NOW)


def test_brain_module_constants():
    assert "claude-haiku-5-5" not in brain_mod.FALLBACK_MODELS
