"""live/state.json: what is on screen right now, for Claude to read when summoned.

In exam mode the file is marked locked and carries no answer data until the run ends.
"""
import json
import os
import time
from pathlib import Path

from server import config

LIVE = Path(os.environ.get("GMAT_LIVE", config.ROOT / "live" / "state.json"))


def write(run_id: int, state: dict, view: dict | None) -> None:
    if os.environ.get("GMAT_DB") and not os.environ.get("GMAT_LIVE"):
        return  # tests never touch the real live file
    exam = state["mode"] == "exam"
    out = {"updated": time.strftime("%Y-%m-%dT%H:%M:%S"), "run_id": run_id, "mode": state["mode"],
           "phase": state["phase"], "locked": exam and state["phase"] != "done"}
    if view:
        out.update({k: view.get(k) for k in ("section", "section_name", "position", "n_total", "time_left_ms")})
        item = view.get("item")
        if item:
            out["item_id"] = item["id"]
            out["item_type"] = item["type"]
        if not out["locked"]:
            out["choice"] = view.get("choice")
            if state["order"] and state["phase"] not in ("order", "done", "break", "break_offer"):
                sec = state["sec"].get(state["order"][state["si"]], {})
                out["history"] = [{"item_id": i, "choice": sec.get("answers", {}).get(i),
                                   "time_ms": sec.get("times", {}).get(i)} for i in sec.get("items", [])]
    LIVE.parent.mkdir(parents=True, exist_ok=True)
    tmp = LIVE.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(LIVE)
