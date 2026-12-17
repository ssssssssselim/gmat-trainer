"""Run engine: section flow, adaptive item selection, Review & Edit, breaks, timing and scoring.

All state for a run lives in runs.state_json, so a crash or reload resumes where it was.
Times are epoch milliseconds. The server owns the clock; the screen only displays it.
"""
from __future__ import annotations

import json
import math
import random
import time
from typing import Any

from server import live
from server.db import connect, is_correct, item_row, public_item

SECTION_NAMES = {"Q": "Quantitative Reasoning", "V": "Verbal Reasoning", "DI": "Data Insights",
                 "MIX": "Mixed practice"}
MIX = "MIX"  # unstructured practice: one run of questions drawn from every chosen section
SECTION_ITEMS = {"Q": 21, "V": 23, "DI": 20}
SECTION_MS = 45 * 60 * 1000
BREAK_MS = 10 * 60 * 1000
EDITS_PER_SECTION = 3
EXAM_POOLS = ("fresh", "reserve")
PRACTICE_POOLS = ("fresh", "practice_used", "exam_used", "burned")
GRID = [x / 10 for x in range(-40, 41)]  # theta grid for EAP
TOP_K = 5
SET_CAP = {"RC": 4, "MSR": 3}
HELP_LEVELS = 3


class EngineError(Exception):
    pass


def _stable(code: str) -> int:
    return sum(ord(c) * 7 ** i for i, c in enumerate(code))


def now_ms() -> int:
    return int(time.time() * 1000)


# ---------------------------------------------------------------- Rasch model

def p_correct(theta: float, b: float) -> float:
    return 1.0 / (1.0 + math.exp(-(theta - b)))


def eap(responses: list[tuple[float, bool]]) -> tuple[float, float]:
    """Posterior mean and SD of ability on a grid, standard normal prior (same prior every run)."""
    w = []
    for t in GRID:
        lp = -0.5 * t * t
        for b, ok in responses:
            p = p_correct(t, b)
            lp += math.log(p if ok else 1 - p)
        w.append(lp)
    m = max(w)
    w = [math.exp(x - m) for x in w]
    s = sum(w)
    mean = sum(t * x for t, x in zip(GRID, w)) / s
    var = sum((t - mean) ** 2 * x for t, x in zip(GRID, w)) / s
    return mean, math.sqrt(var)


def section_score(theta: float, sd: float) -> dict:
    """θ → 60–90. Uncalibrated until paired with Official Practice Exam results (Phase 4)."""
    def scale(t: float) -> int:
        return int(round(min(90, max(60, 75 + 5 * t))))
    return {"theta": round(theta, 3), "sd": round(sd, 3), "score": scale(theta),
            "low": scale(theta - sd), "high": scale(theta + sd)}


def total_score(scores: dict[str, dict]) -> dict | None:
    if set(scores) != {"Q", "V", "DI"}:
        return None

    def tot(vals: list[int]) -> int:
        raw = 205 + (sum(vals) - 180) / 90 * 600
        return int(min(805, max(205, round((raw - 5) / 10) * 10 + 5)))
    return {"score": tot([s["score"] for s in scores.values()]),
            "low": tot([s["low"] for s in scores.values()]),
            "high": tot([s["high"] for s in scores.values()])}


# ---------------------------------------------------------------- runs

def create_run(mode: str, order: list[str] | None, options: dict) -> int:
    if mode not in ("exam", "practice"):
        raise EngineError("mode must be exam or practice")
    sections = options.get("sections") or ["Q", "V", "DI"]
    counts: dict[str, int] = {}
    if mode == "exam":
        sections = ["Q", "V", "DI"]
    else:
        sections, counts, order = _practice_setup(sections, options, order)
    state: dict[str, Any] = {
        "mode": mode, "order": order or [], "sections": sections, "options": options, "counts": counts,
        "phase": "order" if (mode == "exam" and not order) else "intro", "si": 0,
        "break_after": None, "break_until": None, "sec": {}, "seed": random.randrange(1 << 30),
    }
    if order and order != [MIX]:
        _check_order(state, order)
    with connect() as con:
        cur = con.execute("INSERT INTO runs(mode, section_order, started_at, state_json) VALUES (?,?,datetime('now'),?)",
                          (mode, ",".join(order or []), json.dumps(state)))
        run_id = cur.lastrowid
    live.write(run_id, state, None)
    return run_id


def _practice_setup(sections: list[str], options: dict, order: list[str] | None):
    """Practice set size and structure.

    structured   – each chosen section runs on its own, one after another; every section needs a count of 1 or more.
    unstructured – one mixed run across the chosen sections. A section with a count stops drawing once that many of
                   its questions have been shown; a section without one keeps going until its pool or the time cap ends.
    Runs created without "counts" (older screens) keep the real section lengths.
    """
    bad = [c for c in sections if c not in ("Q", "V", "DI")]
    if bad or not sections:
        raise EngineError("choose at least one of Q, V and DI")
    sections = [c for c in ("Q", "V", "DI") if c in sections]
    structure = options.get("structure", "structured")
    if structure not in ("structured", "unstructured"):
        raise EngineError("structure must be structured or unstructured")
    raw = options.get("counts")
    counts: dict[str, int] = {}
    for c, k in (raw or {}).items():
        if c in sections and k not in (None, ""):
            try:
                k = int(k)
            except (TypeError, ValueError):
                raise EngineError(f"question count for {SECTION_NAMES.get(c, c)} must be a whole number")
            if k < 0:
                raise EngineError("question counts can't be negative")
            if k > 0:
                counts[c] = k
    if structure == "structured":
        if raw is None:
            counts = {c: SECTION_ITEMS[c] for c in sections}
        missing = [SECTION_NAMES[c] for c in sections if counts.get(c, 0) < 1]
        if missing:
            raise EngineError("structured practice needs at least 1 question for: " + ", ".join(missing))
        return sections, counts, order or sections
    return sections, counts, [MIX]


def _target(state: dict, code: str) -> int | None:
    """How many questions this section shows, or None for no limit (unstructured practice)."""
    if state["mode"] == "exam":
        return SECTION_ITEMS[code]
    counts = state.get("counts")
    if code == MIX:
        counts = counts or {}
        return sum(counts[c] for c in state["sections"]) if all(c in counts for c in state["sections"]) else None
    if counts is None:  # runs started before set sizes existed
        return SECTION_ITEMS[code]
    return counts.get(code, SECTION_ITEMS[code])


def _check_order(state: dict, order: list[str]) -> None:
    if sorted(order) != sorted(state["sections"]):
        raise EngineError("order must list each chosen section once")


def load(con, run_id: int) -> dict:
    r = con.execute("SELECT state_json FROM runs WHERE id = ?", (run_id,)).fetchone()
    if r is None:
        raise EngineError("no such run")
    return json.loads(r["state_json"])


def save(con, run_id: int, state: dict) -> None:
    con.execute("UPDATE runs SET state_json = ?, section_order = ? WHERE id = ?",
                (json.dumps(state), ",".join(state["order"]), run_id))


def cur_sec(state: dict) -> tuple[str, dict]:
    if not state["order"] or state["order"][state["si"]] not in state["sec"]:
        raise EngineError("no section in progress")
    code = state["order"][state["si"]]
    return code, state["sec"][code]


# ---------------------------------------------------------------- views

def view(run_id: int) -> dict:
    """Current screen. Applies time-outs first."""
    with connect() as con:
        state = load(con, run_id)
        _tick(con, run_id, state)
        save(con, run_id, state)
        return _view(con, run_id, state)


def _view(con, run_id: int, state: dict) -> dict:
    t = now_ms()
    v: dict[str, Any] = {"run_id": run_id, "mode": state["mode"], "phase": state["phase"],
                         "order": state["order"], "sections": state["sections"], "now": t,
                         "options": state["options"]}
    if state["phase"] in ("order", "done"):
        if state["phase"] == "done":
            v["score"] = json.loads(con.execute("SELECT score_json FROM runs WHERE id=?", (run_id,)).fetchone()[0] or "{}")
        return v
    if state["phase"] in ("break_offer", "break"):
        v["break_until"] = state["break_until"]
        v["break_number"] = state["si"]
        return v
    code = state["order"][state["si"]]
    v["section"] = code
    v["section_name"] = SECTION_NAMES[code]
    v["section_index"] = state["si"]
    v["n_total"] = _target(state, code)
    if state["phase"] == "intro":
        return v
    s = state["sec"][code]
    v["deadline"] = s["deadline"]
    v["paused"] = s.get("paused_at") is not None
    v["clock_stopped"] = v["paused"] or s.get("held_at") is not None
    v["time_left_ms"] = max(0, s["deadline"] - (s.get("paused_at") or s.get("held_at") or t))
    v["edits_left"] = s["edits_left"]
    v["bookmarks"] = s["bookmarks"]
    practice = state["mode"] == "practice"
    if state["phase"] == "item":
        iid = s["items"][s["pos"]]
        v["position"] = s["pos"] + 1
        v["item"] = public_item(con, iid, with_answer=practice and iid in s.get("revealed", []))
        if code == MIX:
            v["section_name"] = f"{SECTION_NAMES[MIX]}: {SECTION_NAMES[v['item']['section']]}"
        v["choice"] = s["answers"].get(iid)
        v["bookmarked"] = iid in s["bookmarks"]
        v["revealed"] = iid in s.get("revealed", [])
        v["help_level"] = s.get("help", {}).get(iid, 0)
        if practice and s.get("help", {}).get(iid, 0) > 0:
            v["help"] = _help(con, iid, s["help"][iid])
    elif state["phase"] == "review":
        v["review"] = [{"n": i + 1, "id": iid, "bookmarked": iid in s["bookmarks"],
                        "answered": iid in s["answers"]} for i, iid in enumerate(s["items"])]
    elif state["phase"] == "review_item":
        iid = s["review_item"]
        v["position"] = s["items"].index(iid) + 1
        v["item"] = public_item(con, iid)
        if code == MIX:
            v["section_name"] = f"{SECTION_NAMES[MIX]}: {SECTION_NAMES[v['item']['section']]}"
        v["choice"] = s["answers"].get(iid)
        v["bookmarked"] = iid in s["bookmarks"]
    return v


def _help(con, iid: str, level: int) -> dict:
    """Practice help layers: 1 = topic and concept, 2 = Claude's hint (a nudge), 3 = the book's explanation."""
    full = public_item(con, iid, with_answer=True)
    out = {"level": level, "levels": HELP_LEVELS, "topic": full["topic"], "concept": full["concept"]}
    if level >= 2:
        out["hint"] = item_row(con, iid)["hint"]
    if level >= 3:
        out["explanation_html"] = full["explanation_html"]
        out["wrong_analysis"] = full["wrong_analysis"]
    return out


# ---------------------------------------------------------------- actions

def act(run_id: int, action: str, body: dict) -> dict:
    with connect() as con:
        state = load(con, run_id)
        _tick(con, run_id, state)
        fn = ACTIONS.get(action)
        if fn is None:
            raise EngineError(f"unknown action {action}")
        fn(con, run_id, state, body)
        save(con, run_id, state)
        v = _view(con, run_id, state)
    live.write(run_id, state, v)
    return v


def a_order(con, run_id, state, body):
    if state["phase"] != "order":
        raise EngineError("section order already chosen")
    order = body.get("order") or ["Q", "V", "DI"]
    _check_order(state, order)
    state["order"] = order
    state["phase"] = "intro"


def a_begin(con, run_id, state, body):
    if state["phase"] != "intro":
        raise EngineError("not at a section start")
    code = state["order"][state["si"]]
    t = now_ms()
    cap = state["options"].get("time_cap_min")
    ms = SECTION_MS if state["mode"] == "exam" or not cap else int(cap) * 60 * 1000
    state["sec"][code] = {"items": [], "answers": {}, "first_answers": {}, "times": {}, "bookmarks": [],
                          "edits_left": EDITS_PER_SECTION, "edited": [], "pos": -1, "deadline": t + ms,
                          "started": t, "ended": None, "shown_at": None, "paused_at": None, "pause_ms": 0,
                          "queue": [], "theta": 0.0, "help": {}, "revealed": [], "assisted": [],
                          "plan": [] if code == MIX else _plan(con, state, code, _target(state, code)),
                          "timed_out": False}
    if code == MIX:
        sec = state["sec"][code]
        sec["base"] = {c: _blueprint(con, state, c) for c in state["sections"]}
        sec["plans"] = {c: _plan(con, state, c, state["counts"].get(c)) for c in state["sections"]}
        sec["per"] = {c: 0 for c in state["sections"]}
        sec["thetas"] = {c: 0.0 for c in state["sections"]}
        sec["done"] = []
    state["phase"] = "item"
    _advance(con, run_id, state)


def a_answer(con, run_id, state, body):
    code, s = cur_sec(state)
    choice = body.get("choice")
    if state["phase"] == "review_item":
        iid = s["review_item"]
        if choice is None:
            raise EngineError("select an answer")
        if choice != s["answers"].get(iid):
            if s["edits_left"] <= 0:
                raise EngineError("no answer edits left in this section")
            s["edits_left"] -= 1
            s["answers"][iid] = choice
            if iid not in s["edited"]:
                s["edited"].append(iid)
            _record(con, run_id, state, code, iid)
        state["phase"] = "review"
        s.pop("review_item", None)
        return
    if state["phase"] != "item":
        raise EngineError("no question on screen")
    iid = s["items"][s["pos"]]
    if choice is None:
        raise EngineError("select an answer to continue")  # no skipping
    t = now_ms()
    s["answers"][iid] = choice
    s["first_answers"].setdefault(iid, choice)
    s["times"][iid] = s["times"].get(iid, 0) + max(0, t - (s["shown_at"] or t))
    for k in ("confidence", "miss_reason"):
        if body.get(k):
            s.setdefault(k, {})[iid] = body[k]
    _record(con, run_id, state, code, iid)
    if state["mode"] == "practice" and state["options"].get("show_answers", True) and iid not in s["revealed"]:
        s["revealed"].append(iid)  # practice: show the result before moving on
        s["held_at"] = t  # reading the answer is free: the clock stops until the next question
        return
    _update_theta(con, s)
    _advance(con, run_id, state)


def a_next(con, run_id, state, body):
    """Practice: move on after looking at the revealed answer."""
    code, s = cur_sec(state)
    if state["phase"] != "item":
        raise EngineError("no question on screen")
    iid = s["items"][s["pos"]]
    if iid not in s["answers"]:
        raise EngineError("select an answer to continue")
    for k in ("confidence", "miss_reason"):
        if body.get(k):
            s.setdefault(k, {})[iid] = body[k]
            _record(con, run_id, state, code, iid)
    _update_theta(con, s)
    _advance(con, run_id, state)


def a_bookmark(con, run_id, state, body):
    code, s = cur_sec(state)
    iid = body.get("item_id") or (s["items"][s["pos"]] if state["phase"] == "item" else s.get("review_item"))
    if iid not in s["items"]:
        raise EngineError("not in this section")
    if iid in s["bookmarks"]:
        s["bookmarks"].remove(iid)
    else:
        s["bookmarks"].append(iid)
    con.execute("UPDATE responses SET bookmarked=? WHERE run_id=? AND item_id=?", (int(iid in s["bookmarks"]), run_id, iid))


def a_review_open(con, run_id, state, body):
    code, s = cur_sec(state)
    if state["phase"] != "review":
        raise EngineError("not in Review & Edit")
    iid = body.get("item_id")
    if iid not in s["items"]:
        raise EngineError("not in this section")
    s["review_item"] = iid
    state["phase"] = "review_item"


def a_review_back(con, run_id, state, body):
    if state["phase"] == "review_item":
        state["phase"] = "review"
        cur_sec(state)[1].pop("review_item", None)


def a_end_section(con, run_id, state, body):
    if state["phase"] not in ("review", "review_item"):
        raise EngineError("finish the section's questions first")
    _end_section(con, run_id, state)


def a_break(con, run_id, state, body):
    if state["phase"] == "break_offer":
        if body.get("take"):
            state["phase"] = "break"
            state["break_until"] = now_ms() + BREAK_MS
            state["break_after"] = state["si"]
            con.execute("UPDATE runs SET break_after=? WHERE id=?", (state["si"], run_id))
        else:
            state["phase"] = "intro"
    elif state["phase"] == "break":
        state["phase"] = "intro"  # break ended early
        state["break_until"] = None
    else:
        raise EngineError("no break available now")


def a_pause(con, run_id, state, body):
    if state["mode"] != "practice":
        raise EngineError("pause is for practice only")
    code, s = cur_sec(state)
    t = now_ms()
    if s.get("held_at") is not None:
        raise EngineError("the clock is already stopped while you read the answer")
    if s.get("paused_at") is None:
        s["paused_at"] = t
    else:
        d = t - s["paused_at"]
        s["deadline"] += d
        s["pause_ms"] += d
        if s.get("shown_at"):
            s["shown_at"] += d
        s["paused_at"] = None
        if state["phase"] == "item" and s["items"][s["pos"]] in s.get("revealed", []):
            s["held_at"] = t  # paused on a shown answer: the clock stays stopped until the next question
        con.execute("UPDATE runs SET pause_seconds = pause_seconds + ? WHERE id=?", (d // 1000, run_id))


def a_help(con, run_id, state, body):
    """Practice: open the next help layer. Opening help before answering marks the attempt assisted."""
    if state["mode"] != "practice":
        raise EngineError("help is off in exam mode")
    code, s = cur_sec(state)
    if state["phase"] != "item":
        raise EngineError("no question on screen")
    iid = s["items"][s["pos"]]
    lvl = min(HELP_LEVELS, s["help"].get(iid, 0) + 1)
    s["help"][iid] = lvl
    if iid not in s["answers"] and iid not in s["assisted"]:
        s["assisted"].append(iid)


def a_quit(con, run_id, state, body):
    """Practice: stop early and score what was answered."""
    if state["mode"] != "practice":
        raise EngineError("an exam can't be stopped early")
    if state["phase"] in ("item", "review", "review_item"):
        _end_section(con, run_id, state, final=True)
    _finish(con, run_id, state)


ACTIONS = {"order": a_order, "begin": a_begin, "answer": a_answer, "next": a_next, "bookmark": a_bookmark,
           "review_open": a_review_open, "review_back": a_review_back, "end_section": a_end_section,
           "break": a_break, "pause": a_pause, "help": a_help, "quit": a_quit}


# ---------------------------------------------------------------- internals

def _tick(con, run_id: int, state: dict) -> None:
    """Apply the clock: section time-outs and the end of a break."""
    t = now_ms()
    if state["phase"] == "break" and state["break_until"] and t >= state["break_until"]:
        state["phase"] = "intro"
        state["break_until"] = None
    if state["phase"] in ("item", "review", "review_item"):
        code, s = cur_sec(state)
        if s.get("paused_at") is None and s.get("held_at") is None and t >= s["deadline"]:
            s["timed_out"] = True
            _end_section(con, run_id, state)


def _record(con, run_id: int, state: dict, code: str, iid: str) -> None:
    s = state["sec"][code]
    r = item_row(con, iid)
    choice = s["answers"].get(iid)
    ok = is_correct(json.loads(r["answer_json"]), choice)
    con.execute(
        """INSERT INTO responses(run_id, item_id, section, position, choice_json, correct, time_ms, changes,
           bookmarked, edited, assisted, confidence, miss_reason, answered_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'))
           ON CONFLICT(run_id, item_id) DO UPDATE SET choice_json=excluded.choice_json, correct=excluded.correct,
           time_ms=excluded.time_ms, changes=excluded.changes, bookmarked=excluded.bookmarked,
           edited=excluded.edited, assisted=excluded.assisted, confidence=excluded.confidence,
           miss_reason=excluded.miss_reason""",
        (run_id, iid, r["section"], s["items"].index(iid) + 1, json.dumps(choice), None if ok is None else int(ok),
         s["times"].get(iid), int(iid in s["edited"]), int(iid in s["bookmarks"]), int(iid in s["edited"]),
         int(iid in s.get("assisted", [])), s.get("confidence", {}).get(iid), s.get("miss_reason", {}).get(iid)))


def _responses(con, s: dict, answers: dict, section: str | None = None) -> list[tuple[float, bool]]:
    out = []
    for iid in s["items"]:
        if iid in answers:
            r = item_row(con, iid)
            if section and r["section"] != section:
                continue
            out.append((r["b"], json.loads(r["answer_json"]) == answers[iid]))
    return out


def _update_theta(con, s: dict) -> None:
    if "thetas" in s:  # mixed run: one ability estimate per section
        for c in s["thetas"]:
            s["thetas"][c] = eap(_responses(con, s, s["answers"], c))[0]
        return
    s["theta"] = eap(_responses(con, s, s["answers"]))[0]


def _eligible(con, state: dict, code: str, types: tuple[str, ...]) -> list:
    pools = EXAM_POOLS if state["mode"] == "exam" else PRACTICE_POOLS
    shown = {i for sec in state["sec"].values() for i in sec["items"]}
    q = f"""SELECT i.id, i.type, i.b, i.set_id, i.set_pos,
            (SELECT COUNT(*) FROM exposures e WHERE e.item_id = i.id) AS seen
            FROM items i WHERE i.section = ? AND i.type IN ({",".join("?" * len(types))})
            AND i.pool IN ({",".join("?" * len(pools))})"""
    rows = [r for r in con.execute(q, (code, *types, *pools)) if r["id"] not in shown]
    if state["mode"] == "practice":
        unseen = [r for r in rows if r["seen"] == 0]
        rows = unseen or rows  # unseen first
    return rows


def _plan(con, state: dict, code: str, n: int | None) -> list[str]:
    """Type for each position, following the section blueprint. RC/MSR positions start a whole set.

    n: positions wanted. The blueprint is repeated or cut to fit; None (no limit) gives one blueprint,
    which the mixed run extends as it goes. A full-length section gets the blueprint unchanged.
    """
    base = _blueprint(con, state, code)
    if n is None or n == SECTION_ITEMS[code]:
        return base
    return (base * (n // len(base) + 1))[:n]


def _blueprint(con, state: dict, code: str) -> list[str]:
    rng = random.Random(state["seed"] + _stable(code))
    n = SECTION_ITEMS[code]
    if code == "Q":
        return ["PS"] * n
    if code == "V":
        # about 14 RC (four passages) and 9 CR, passages spread through the section
        return ["RC" if i in (1, 6, 12, 18) else "CR" for i in range(n)]
    have = {t for (t,) in con.execute(
        "SELECT DISTINCT type FROM items WHERE section='DI' AND pool IN ('fresh','reserve','practice_used','exam_used','burned')")}
    want = {"DS": 5, "TPA": 4, "TA": 4, "GI": 4, "MSR": 3}
    missing = sum(v for t, v in want.items() if t not in have)
    for t in list(want):
        if t not in have:
            del want[t]
    # Until the Question Bank types are loaded, their places go to DS and TPA in a 3:2 ratio.
    if missing and want:
        want["DS"] = want.get("DS", 0) + round(missing * 0.6)
        want["TPA"] = want.get("TPA", 0) + missing - round(missing * 0.6)
    plan = [t for t, k in want.items() if t != "MSR" for _ in range(k)]
    rng.shuffle(plan)
    if "MSR" in want:
        at = rng.randrange(0, len(plan) + 1)
        plan[at:at] = ["MSR"]  # one set; its other questions follow it
    return plan


def _advance(con, run_id: int, state: dict) -> None:
    code, s = cur_sec(state)
    if s.get("held_at") is not None:  # leaving a shown answer: restart the clock where it stopped
        s["deadline"] += now_ms() - s["held_at"]
        s["held_at"] = None
    n = _target(state, code)
    if n is not None and len(s["items"]) >= n and s["pos"] >= len(s["items"]) - 1:
        state["phase"] = "review"
        return
    if s["pos"] < len(s["items"]) - 1:
        s["pos"] += 1
    else:
        nxt = s["queue"].pop(0) if s["queue"] else _choose(con, state, code, s)
        if nxt is None:  # nothing eligible left: end the section here
            state["phase"] = "review"
            return
        s["items"].append(nxt)
        s["pos"] = len(s["items"]) - 1
        if code == MIX:
            s["per"][_section(con, nxt)] += 1
        mode = state["mode"]
        con.execute("INSERT INTO exposures(item_id, run_id, mode) VALUES (?,?,?)", (nxt, run_id, mode))
    s["shown_at"] = now_ms()


def _choose(con, state: dict, code: str, s: dict) -> str | None:
    if code == MIX:
        return _choose_mix(con, state, s)
    return _pick(con, state, code, s, s["plan"], len(s["items"]), _target(state, code), s["theta"])


def _choose_mix(con, state: dict, s: dict) -> str | None:
    """Unstructured practice: pick a section at random among those still open, then a question from it."""
    counts = state.get("counts") or {}
    open_ = [c for c in state["sections"] if c not in s["done"] and (c not in counts or s["per"][c] < counts[c])]
    rng = random.Random(state["seed"] * 17 + len(s["items"]))
    rng.shuffle(open_)
    for c in open_:
        pos, plan, n = s["per"][c], s["plans"][c], counts.get(c)
        while n is None and pos >= len(plan) - 1:
            plan.extend(s["base"][c])
        got = _pick(con, state, c, s, plan, pos, n, s["thetas"][c])
        if got is not None:
            return got
        s["done"].append(c)  # nothing eligible left in this section
    return None


def _pick(con, state: dict, code: str, s: dict, plan: list[str], pos: int, n: int | None,
          theta: float) -> str | None:
    """Next question for one section at section position pos. n is the section's length, None for no limit."""
    t = plan[pos] if pos < len(plan) else plan[-1]
    rng = random.Random(state["seed"] * 31 + pos + _stable(code))
    adaptive = state["mode"] == "exam" or state["options"].get("adaptive", False)
    if t in ("RC", "MSR"):
        rows = _eligible(con, state, code, (t,))
        sets: dict[str, list] = {}
        for r in rows:
            sets.setdefault(r["set_id"], []).append(r)
        room = (n - pos) if n is not None else 10 ** 6
        full = {sid: con.execute("SELECT COUNT(*) FROM items WHERE set_id=?", (sid,)).fetchone()[0] for sid in sets}
        # The exam shows 3–4 questions per passage and 3 per Multi-Source set; bank sets can hold more.
        cap = SET_CAP[t]
        sizes = {sid: min(k, cap) for sid, k in full.items()}
        whole = [sid for sid, m in sets.items() if len(m) == full[sid] and sizes[sid] <= room]
        if code == "V" and n is not None:
            rc_left = sum(1 for x in plan[pos:n] if x == "RC")
            rc_goal = round(14 * n / SECTION_ITEMS["V"])  # about 14 RC in 23; scaled for other set sizes
            target = max(2, round((rc_goal - sum(1 for i in s["items"] if _type(con, i) == "RC")) / max(1, rc_left)))
            whole.sort(key=lambda sid: abs(sizes[sid] - target))
            whole = [sid for sid in whole if abs(sizes[sid] - target) <= abs(sizes[whole[0]] - target)] if whole else []
        if whole:
            if adaptive:
                whole.sort(key=lambda sid: abs(sum(r["b"] for r in sets[sid]) / len(sets[sid]) - theta))
                pick = rng.choice(whole[:TOP_K])
            else:
                pick = rng.choice(whole)
            members = sorted(sets[pick], key=lambda r: r["set_pos"])
            members, extra = members[:sizes[pick]], members[sizes[pick]:]
            if state["mode"] == "exam":
                # The passage has now been seen, so its unshown questions can't appear in a later sim.
                for r in extra:
                    con.execute("INSERT INTO exposures(item_id, run_id, mode) VALUES (?,?,?)", (r["id"], None, "exam"))
            s["queue"] = [r["id"] for r in members[1:]]
            # The set takes the plan places after it; push the remaining plan back by its length.
            plan[pos + 1:pos + 1] = [t + "+"] * (len(members) - 1)
            if n is not None:
                del plan[n:]
            return members[0]["id"]
        t = "CR" if code == "V" else "DS"  # no whole set fits: fall back to a single question
    rows = _eligible(con, state, code, (t,))
    if not rows:
        rows = _eligible(con, state, code, ("PS",) if code == "Q" else (("CR",) if code == "V" else ("DS", "TPA")))
        rows = [r for r in rows if not r["set_id"]]
    if not rows:
        return None
    if adaptive:
        rows = sorted(rows, key=lambda r: abs(r["b"] - theta))[:TOP_K]
    return rng.choice(rows)["id"]


def _type(con, iid: str) -> str:
    return con.execute("SELECT type FROM items WHERE id=?", (iid,)).fetchone()[0]


def _section(con, iid: str) -> str:
    return con.execute("SELECT section FROM items WHERE id=?", (iid,)).fetchone()[0]


def _end_section(con, run_id: int, state: dict, final: bool = False) -> None:
    code, s = cur_sec(state)
    if s.get("ended"):
        return
    s["ended"] = now_ms()
    s.pop("review_item", None)
    if code == MIX:  # one score per section that appeared in the mixed run
        s["scores"] = {}
        for c in state["sections"]:
            r = _responses(con, s, s["answers"], c)
            if not r:
                continue
            th, sd = eap(r)
            sc = section_score(th, sd)
            sc.update(answered=len(r), correct=sum(1 for _, ok in r if ok), unanswered=0)
            s["scores"][c] = sc
        if not final:
            _finish(con, run_id, state)
        return
    resp = _responses(con, s, s["answers"])
    unanswered = max(0, (_target(state, code) or 0) - len(resp))
    if state["mode"] == "exam" and unanswered > 0:
        # Time-out penalty: each unanswered question counts as a miss at the current ability level.
        th = eap(resp)[0]
        resp += [(th, False)] * unanswered
    th, sd = eap(resp)
    s["score"] = section_score(th, sd)
    s["score"]["answered"] = len(s["answers"])
    s["score"]["correct"] = sum(1 for _, ok in _responses(con, s, s["answers"]) if ok)
    s["score"]["unanswered"] = unanswered
    if final:
        return
    last = state["si"] >= len(state["order"]) - 1
    if last:
        _finish(con, run_id, state)
        return
    state["si"] += 1
    offer_break = state["break_after"] is None and state["si"] in (1, 2) and (
        state["mode"] == "exam" or state["options"].get("break", False))
    state["phase"] = "break_offer" if offer_break else "intro"


def _finish(con, run_id: int, state: dict) -> None:
    scores = {c: s["score"] for c, s in state["sec"].items() if s.get("score")}
    for s in state["sec"].values():
        scores.update(s.get("scores") or {})
    out = {"sections": scores, "total": total_score(scores), "calibrated": False}
    state["phase"] = "done"
    con.execute("UPDATE runs SET ended_at=datetime('now'), score_json=? WHERE id=?", (json.dumps(out), run_id))
