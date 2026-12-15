"""Agent vositalari (Claude tool use): yozilish, to'lov va'dasi, qayta qo'ng'iroq, rad etish, yakunlash."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from ..config import settings
from ..db import DB, normalize_phone

OUTCOMES = ["promise_to_pay", "paid_already", "booked", "confirmed", "rescheduled", "cancelled", "callback",
            "wrong_person", "refused", "opted_out", "transferred", "no_interest", "info_given", "other"]


def _tool(name: str, description: str, props: dict, required: list[str] | None = None) -> dict:
    return {
        "name": name,
        "description": description,
        "eager_input_streaming": True,
        "input_schema": {"type": "object", "properties": props,
                         "required": required if required is not None else list(props),
                         "additionalProperties": False},
    }


TOOL_DEFS: dict[str, dict] = {
    "end_call": _tool(
        "end_call",
        "End the conversation. Put your short goodbye sentence in `say`: it is spoken aloud, then the line closes. "
        "Do not also write the goodbye as normal text.",
        {"say": {"type": "string", "description": "Goodbye sentence in Uzbek, spoken aloud before closing."},
         "outcome": {"type": "string", "enum": OUTCOMES, "description": "Result of the call."},
         "summary": {"type": "string", "description": "One-sentence summary in Uzbek for the business owner."}}),
    "record_payment_promise": _tool(
        "record_payment_promise",
        "Save the customer's promise to pay. Call it after the customer confirms a specific date.",
        {"date": {"type": "string", "description": "Promised payment date, YYYY-MM-DD."},
         "amount": {"type": "number", "description": "Promised amount in so'm; 0 if the full amount."},
         "note": {"type": "string", "description": "Short note in Uzbek, or empty string."}}),
    "get_free_slots": _tool(
        "get_free_slots",
        "List free appointment times for a date. Always call before offering times.",
        {"date": {"type": "string", "description": "Date YYYY-MM-DD (resolve 'ertaga' etc. using NOW)."},
         "service": {"type": "string", "description": "Service name."}}),
    "book_appointment": _tool(
        "book_appointment",
        "Book an appointment after the customer confirmed service, date and time.",
        {"customer_name": {"type": "string"},
         "phone": {"type": "string", "description": "Customer phone; empty string to use the caller's number."},
         "service": {"type": "string"},
         "start": {"type": "string", "description": "Start time 'YYYY-MM-DD HH:MM' (local time), from get_free_slots."},
         "note": {"type": "string", "description": "Optional note or empty string."}}),
    "schedule_callback": _tool(
        "schedule_callback",
        "Schedule a later call back to this customer: by the assistant (the customer is busy now, or the right person "
        "can be reached later) or by a human operator (disputes, hardship, questions you cannot answer).",
        {"by": {"type": "string", "enum": ["assistant", "operator"], "description": "Who calls back."},
         "when": {"type": "string", "description": "Local time 'YYYY-MM-DD HH:MM'."},
         "reason": {"type": "string", "description": "Why, in Uzbek."},
         "phone": {"type": "string", "description": "Phone if not known yet (web chat), else empty string."},
         "name": {"type": "string", "description": "Name if not known yet, else empty string."}}),
    "opt_out": _tool(
        "opt_out",
        "The customer asked not to be called again. Adds the number to the do-not-call list.",
        {"reason": {"type": "string"}}),
    "transfer_to_human": _tool(
        "transfer_to_human",
        "Transfer the call to a human operator (customer asks for a person, disputes, complex questions). "
        "Put one short sentence for the customer in `say` (e.g. asking them to stay on the line); it is spoken "
        "aloud if the transfer starts.",
        {"say": {"type": "string", "description": "Sentence in Uzbek spoken before the transfer."},
         "reason": {"type": "string"}}),
    "confirm_reminder": _tool(
        "confirm_reminder",
        "Record the customer's answer to the reminder.",
        {"status": {"type": "string", "enum": ["confirmed", "rescheduled", "cancelled"]},
         "note": {"type": "string", "description": "Short note in Uzbek, or empty string."}}),
    "save_note": _tool(
        "save_note",
        "Save an important answer or fact from the conversation for the business owner.",
        {"text": {"type": "string"}}),
}


def tool_schemas(names: list[str]) -> list[dict]:
    return [TOOL_DEFS[n] for n in names if n in TOOL_DEFS]


class ToolInputError(ValueError):
    pass


def validate(name: str, args: Any) -> dict:
    """Streaming paytida (eager_input_streaming) server kirishni tekshirmaydi - shuning uchun o'zimiz tekshiramiz."""
    schema = TOOL_DEFS[name]["input_schema"]
    if not isinstance(args, dict):
        raise ToolInputError("input must be an object")
    for key in schema["required"]:
        if key not in args:
            raise ToolInputError(f"missing field: {key}")
    for key, val in args.items():
        spec = schema["properties"].get(key)
        if spec is None:
            raise ToolInputError(f"unknown field: {key}")
        if spec["type"] == "string" and not isinstance(val, str):
            raise ToolInputError(f"{key} must be a string")
        if spec["type"] == "number" and (isinstance(val, bool) or not isinstance(val, (int, float))):
            raise ToolInputError(f"{key} must be a number")
        if "enum" in spec and val not in spec["enum"]:
            raise ToolInputError(f"{key} must be one of {spec['enum']}")
    return args


@dataclass
class ToolContext:
    db: DB
    call_id: str = ""
    channel: str = "phone"                 # phone | web
    phone: str = ""
    name: str = ""
    scenario: str = ""
    campaign_id: int | None = None
    vars: dict = field(default_factory=dict)
    ended: bool = False
    outcome: str = ""
    summary: str = ""
    notes: list[str] = field(default_factory=list)
    transfer_requested: bool = False
    can_transfer: bool = False
    events: list[dict] = field(default_factory=list)   # UI uchun
    pending_say: list[str] = field(default_factory=list)  # vosita so'ragan, ovoz chiqarib aytiladigan gaplar
    now: Callable[[], datetime] = lambda: datetime.now(settings.tz)


def _parse_local(value: str, fmt: str) -> datetime:
    return datetime.strptime(value.strip(), fmt).replace(tzinfo=settings.tz)


def _work_window(day: datetime) -> tuple[datetime, datetime]:
    a, b = settings.WORK_HOURS.split("-")
    h1, m1 = map(int, a.split(":"))
    h2, m2 = map(int, b.split(":"))
    return day.replace(hour=h1, minute=m1, second=0, microsecond=0), day.replace(hour=h2, minute=m2, second=0, microsecond=0)


def free_slots(db: DB, day: datetime, service: str, now: datetime) -> list[str]:
    if day.isoweekday() not in settings.work_days:
        return []
    start, end = _work_window(day)
    booked: dict[str, int] = {}
    for a in db.appointments(day.strftime("%Y-%m-%d")):
        if not service or not a["service"] or a["service"].lower() == service.lower():
            booked[a["start"][11:16]] = booked.get(a["start"][11:16], 0) + 1
    out, t = [], start
    step = timedelta(minutes=settings.SLOT_MINUTES)
    while t + step <= end:
        hhmm = t.strftime("%H:%M")
        if t > now + timedelta(minutes=30) and booked.get(hhmm, 0) < settings.SLOT_CAPACITY:
            out.append(hhmm)
        t += step
    return out


async def run_tool(ctx: ToolContext, name: str, args: dict) -> str:
    handler: Callable[[ToolContext, dict], Awaitable[str]] | None = HANDLERS.get(name)
    if handler is None:
        raise ToolInputError(f"unknown tool {name}")
    result = await handler(ctx, validate(name, args))
    ctx.events.append({"tool": name, "input": args, "result": result})
    return result


async def _end_call(ctx: ToolContext, a: dict) -> str:
    ctx.ended = True
    ctx.outcome = a["outcome"] if not ctx.outcome or a["outcome"] != "other" else ctx.outcome
    ctx.summary = a["summary"]
    if a["say"].strip():
        ctx.pending_say.append(a["say"].strip())
    return "OK. Your goodbye is spoken and the conversation closes. Do not say anything else."


async def _promise(ctx: ToolContext, a: dict) -> str:
    try:
        d = _parse_local(a["date"], "%Y-%m-%d")
    except ValueError:
        return "ERROR: date must be YYYY-MM-DD"
    today = ctx.now().replace(hour=0, minute=0, second=0, microsecond=0)
    if d < today:
        return "ERROR: that date is in the past; ask again"
    if d > today + timedelta(days=366):
        return "ERROR: date too far; confirm the date with the customer"
    ctx.db.add_promise(ctx.call_id, ctx.phone, ctx.name, float(a["amount"]), d.strftime("%Y-%m-%d"), a.get("note", ""))
    ctx.outcome = "promise_to_pay"
    return f"Saved: payment promise {d:%Y-%m-%d}" + (f", {a['amount']:.0f} so'm" if a["amount"] else ", full amount")


async def _slots(ctx: ToolContext, a: dict) -> str:
    try:
        day = _parse_local(a["date"], "%Y-%m-%d")
    except ValueError:
        return "ERROR: date must be YYYY-MM-DD"
    now = ctx.now()
    if day.date() < now.date():
        return "ERROR: that date is in the past"
    slots = free_slots(ctx.db, day, a["service"], now)
    if slots:
        return f"Free times on {day:%Y-%m-%d}: " + ", ".join(slots[:10])
    # yaqin kunlardan bo'sh vaqt qidiramiz
    for i in range(1, 15):
        d2 = day + timedelta(days=i)
        s2 = free_slots(ctx.db, d2, a["service"], now)
        if s2:
            return (f"No free times on {day:%Y-%m-%d}. Nearest free day {d2:%Y-%m-%d}: " + ", ".join(s2[:6]))
    return "No free times in the next two weeks. Offer a callback from an operator."


async def _book(ctx: ToolContext, a: dict) -> str:
    try:
        start = _parse_local(a["start"], "%Y-%m-%d %H:%M")
    except ValueError:
        return "ERROR: start must be 'YYYY-MM-DD HH:MM'"
    if start.strftime("%H:%M") not in free_slots(ctx.db, start, a["service"], ctx.now()):
        return "ERROR: this time is not free or outside working hours. Call get_free_slots again."
    phone = normalize_phone(a["phone"]) if a.get("phone") else ctx.phone
    if not phone:
        return "ERROR: phone number is required; ask the customer for it"
    name = a["customer_name"].strip() or ctx.name
    appt_id = ctx.db.add_appointment(name, phone, a["service"], start.strftime("%Y-%m-%d %H:%M"),
                                     a.get("note", ""), ctx.call_id)
    ctx.outcome = "rescheduled" if ctx.scenario == "eslatma" else "booked"
    if not ctx.phone:
        ctx.phone = phone
    return f"Booked #{appt_id}: {name}, {a['service']}, {start:%Y-%m-%d %H:%M}"


async def _callback(ctx: ToolContext, a: dict) -> str:
    try:
        when = _parse_local(a["when"], "%Y-%m-%d %H:%M")
    except ValueError:
        return "ERROR: when must be 'YYYY-MM-DD HH:MM'"
    if when < ctx.now():
        return "ERROR: that time is in the past"
    phone = normalize_phone(a["phone"]) if a.get("phone") else ctx.phone
    if not phone:
        return "ERROR: ask for the customer's phone number first"
    name = a.get("name") or ctx.name
    when_utc = when.astimezone(timezone.utc).isoformat(timespec="seconds")
    by_operator = a["by"] == "operator"
    # operator vazifasi avtomatik terilmaydi (status operator_task) - u "Qo'ng'iroqlar" sahifasida ko'rinadi
    row = ctx.db.create_call(ctx.scenario or "erkin", phone, name, {**ctx.vars, "qayta_qongiroq_sababi": a["reason"]},
                             campaign_id=ctx.campaign_id, status="operator_task" if by_operator else "retry")
    ctx.db.update_call(row["id"], next_attempt_at=when_utc, summary=a["reason"])
    ctx.outcome = ctx.outcome or "callback"
    who = "An operator will call" if by_operator else "The assistant will call"
    return f"Callback scheduled: {who} on {when:%Y-%m-%d %H:%M}."


async def _opt_out(ctx: ToolContext, a: dict) -> str:
    if ctx.phone:
        ctx.db.add_optout(ctx.phone, a["reason"])
    ctx.outcome = "opted_out"
    return "Number added to the do-not-call list. Apologize briefly, say goodbye and end the call."


async def _transfer(ctx: ToolContext, a: dict) -> str:
    if ctx.can_transfer and settings.OPERATOR_PHONE:
        ctx.transfer_requested = True
        ctx.outcome = "transferred"
        ctx.summary = ctx.summary or f"Operatorga ulandi: {a['reason']}"
        ctx.pending_say.append(a["say"].strip() or "Iltimos, kuting, sizni operatorga ulayman.")
        return "Transfer started. Do not say anything else and do not call end_call."
    return ("No operator is available right now. Do not tell the customer you are transferring. Offer a callback "
            "from an operator instead: ask for a convenient time and call schedule_callback.")


async def _reminder(ctx: ToolContext, a: dict) -> str:
    ctx.outcome = a["status"]
    if a.get("note"):
        ctx.notes.append(a["note"])
    return f"Recorded: {a['status']}"


async def _note(ctx: ToolContext, a: dict) -> str:
    ctx.notes.append(a["text"])
    return "Saved."


HANDLERS = {
    "end_call": _end_call, "record_payment_promise": _promise, "get_free_slots": _slots,
    "book_appointment": _book, "schedule_callback": _callback, "opt_out": _opt_out,
    "transfer_to_human": _transfer, "confirm_reminder": _reminder, "save_note": _note,
}
