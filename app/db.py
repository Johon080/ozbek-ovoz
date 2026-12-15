"""SQLite ma'lumotlar bazasi: kampaniyalar, qo'ng'iroqlar, yozilishlar, va'dalar, ovozlar."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    scenario TEXT NOT NULL,
    instructions TEXT DEFAULT '',
    tts_engine TEXT DEFAULT '',
    tts_voice TEXT DEFAULT '',
    status TEXT DEFAULT 'paused',          -- running | paused | done
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS calls (
    id TEXT PRIMARY KEY,                   -- uuid
    token TEXT NOT NULL,
    campaign_id INTEGER,
    direction TEXT DEFAULT 'outbound',
    scenario TEXT NOT NULL,
    phone TEXT DEFAULT '',
    name TEXT DEFAULT '',
    vars TEXT DEFAULT '{}',
    status TEXT DEFAULT 'pending',         -- pending|retry|calling|in_progress|completed|failed|opted_out|cancelled|operator_task
    attempts INTEGER DEFAULT 0,
    next_attempt_at TEXT,
    last_attempt_at TEXT,
    provider_id TEXT DEFAULT '',
    outcome TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    transcript TEXT DEFAULT '[]',
    duration REAL DEFAULT 0,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_calls_due ON calls(status, next_attempt_at);
CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_name TEXT, phone TEXT, service TEXT,
    start TEXT,                            -- 'YYYY-MM-DD HH:MM' mahalliy vaqt
    note TEXT DEFAULT '', call_id TEXT DEFAULT '', status TEXT DEFAULT 'booked',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS promises (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    call_id TEXT, phone TEXT, name TEXT, amount REAL, date TEXT, note TEXT DEFAULT '', created_at TEXT
);
CREATE TABLE IF NOT EXISTS optouts (
    phone TEXT PRIMARY KEY, reason TEXT DEFAULT '', created_at TEXT
);
CREATE TABLE IF NOT EXISTS voices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    engine TEXT NOT NULL, voice_id TEXT NOT NULL, name TEXT NOT NULL,
    consent_by TEXT NOT NULL, consent_text TEXT NOT NULL, created_at TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def normalize_phone(phone: str) -> str:
    digits = "".join(c for c in str(phone) if c.isdigit())
    if len(digits) == 9:          # 901234567 -> 998901234567
        digits = "998" + digits
    return "+" + digits if digits else ""


class DB:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    # ---------------------------------------------------------------- umumiy
    def q(self, sql: str, args: tuple = ()) -> list[dict]:
        with self.lock:
            rows = self.conn.execute(sql, args).fetchall()
        return [dict(r) for r in rows]

    def one(self, sql: str, args: tuple = ()) -> dict | None:
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def x(self, sql: str, args: tuple = ()) -> int:
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid

    # ---------------------------------------------------------------- kampaniyalar
    def create_campaign(self, name: str, scenario: str, instructions: str = "", tts_engine: str = "",
                        tts_voice: str = "") -> int:
        return self.x("INSERT INTO campaigns(name, scenario, instructions, tts_engine, tts_voice, status, created_at)"
                      " VALUES (?,?,?,?,?, 'paused', ?)",
                      (name, scenario, instructions, tts_engine, tts_voice, now_iso()))

    def campaigns(self) -> list[dict]:
        rows = self.q("SELECT * FROM campaigns ORDER BY id DESC")
        for r in rows:
            stats = self.q("SELECT status, COUNT(*) n FROM calls WHERE campaign_id=? GROUP BY status", (r["id"],))
            r["stats"] = {s["status"]: s["n"] for s in stats}
            r["total"] = sum(r["stats"].values())
        return rows

    def campaign(self, cid: int) -> dict | None:
        return self.one("SELECT * FROM campaigns WHERE id=?", (cid,))

    def set_campaign_status(self, cid: int, status: str) -> None:
        self.x("UPDATE campaigns SET status=? WHERE id=?", (status, cid))

    # ---------------------------------------------------------------- qo'ng'iroqlar
    def create_call(self, scenario: str, phone: str = "", name: str = "", vars: dict | None = None,
                    campaign_id: int | None = None, direction: str = "outbound", status: str = "pending",
                    call_id: str | None = None) -> dict:
        cid = call_id or str(uuid.uuid4())
        token = uuid.uuid4().hex
        ts = now_iso()
        self.x("INSERT INTO calls(id, token, campaign_id, direction, scenario, phone, name, vars, status,"
               " next_attempt_at, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (cid, token, campaign_id, direction, scenario, normalize_phone(phone) if phone else "",
                name, json.dumps(vars or {}, ensure_ascii=False), status, ts, ts, ts))
        return self.call(cid)

    def call(self, call_id: str) -> dict | None:
        row = self.one("SELECT * FROM calls WHERE id=?", (call_id,))
        if row:
            row["vars"] = json.loads(row["vars"] or "{}")
            row["transcript"] = json.loads(row["transcript"] or "[]")
        return row

    def calls(self, campaign_id: int | None = None, limit: int = 500, status: str | None = None) -> list[dict]:
        where, args = [], []
        if campaign_id is not None:
            where.append("campaign_id=?")
            args.append(campaign_id)
        if status:
            where.append("status=?")
            args.append(status)
        sql = "SELECT * FROM calls" + (" WHERE " + " AND ".join(where) if where else "")
        rows = self.q(sql + " ORDER BY updated_at DESC LIMIT ?", (*args, limit))
        for r in rows:
            r["vars"] = json.loads(r["vars"] or "{}")
            r.pop("transcript", None)
            r.pop("token", None)
        return rows

    def update_call(self, call_id: str, **fields) -> None:
        if not fields:
            return
        if "transcript" in fields and not isinstance(fields["transcript"], str):
            fields["transcript"] = json.dumps(fields["transcript"], ensure_ascii=False)
        if "vars" in fields and not isinstance(fields["vars"], str):
            fields["vars"] = json.dumps(fields["vars"], ensure_ascii=False)
        fields["updated_at"] = now_iso()
        cols = ", ".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE calls SET {cols} WHERE id=?", (*fields.values(), call_id))

    def due_calls(self, now_utc: str, limit: int) -> list[dict]:
        rows = self.q(
            "SELECT c.* FROM calls c LEFT JOIN campaigns k ON k.id=c.campaign_id "
            "WHERE c.status IN ('pending','retry') AND c.direction='outbound' AND c.next_attempt_at<=? "
            "AND (c.campaign_id IS NULL OR k.status='running') "
            "AND c.phone NOT IN (SELECT phone FROM optouts) ORDER BY c.next_attempt_at LIMIT ?",
            (now_utc, limit))
        for r in rows:
            r["vars"] = json.loads(r["vars"] or "{}")
        return rows

    def attempts_today(self, phone: str, day_start_utc: str) -> int:
        row = self.one("SELECT COUNT(*) n FROM calls WHERE phone=? AND last_attempt_at>=?", (phone, day_start_utc))
        return row["n"] if row else 0

    # ---------------------------------------------------------------- yozilish, va'da, rad etish
    def appointments(self, date: str | None = None) -> list[dict]:
        if date:
            return self.q("SELECT * FROM appointments WHERE start LIKE ? AND status='booked' ORDER BY start",
                          (date + "%",))
        return self.q("SELECT * FROM appointments ORDER BY start DESC LIMIT 500")

    def add_appointment(self, customer_name: str, phone: str, service: str, start: str, note: str = "",
                        call_id: str = "") -> int:
        return self.x("INSERT INTO appointments(customer_name, phone, service, start, note, call_id, created_at)"
                      " VALUES (?,?,?,?,?,?,?)", (customer_name, phone, service, start, note, call_id, now_iso()))

    def add_promise(self, call_id: str, phone: str, name: str, amount: float, date: str, note: str = "") -> int:
        return self.x("INSERT INTO promises(call_id, phone, name, amount, date, note, created_at) VALUES (?,?,?,?,?,?,?)",
                      (call_id, phone, name, amount, date, note, now_iso()))

    def promises(self) -> list[dict]:
        return self.q("SELECT * FROM promises ORDER BY id DESC LIMIT 500")

    def add_optout(self, phone: str, reason: str = "") -> None:
        if phone:
            self.x("INSERT OR REPLACE INTO optouts(phone, reason, created_at) VALUES (?,?,?)",
                   (phone, reason, now_iso()))
            self.x("UPDATE calls SET status='opted_out' WHERE phone=? AND status IN ('pending','retry')", (phone,))

    def is_opted_out(self, phone: str) -> bool:
        return bool(self.one("SELECT 1 FROM optouts WHERE phone=?", (phone,)))

    # ---------------------------------------------------------------- ovozlar (klon / maxsus)
    def add_voice(self, engine: str, voice_id: str, name: str, consent_by: str, consent_text: str) -> int:
        return self.x("INSERT INTO voices(engine, voice_id, name, consent_by, consent_text, created_at)"
                      " VALUES (?,?,?,?,?,?)", (engine, voice_id, name, consent_by, consent_text, now_iso()))

    def voices(self, engine: str | None = None) -> list[dict]:
        if engine:
            return self.q("SELECT * FROM voices WHERE engine=? ORDER BY id DESC", (engine,))
        return self.q("SELECT * FROM voices ORDER BY id DESC")
