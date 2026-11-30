# GMAT Trainer (rebuild)

Local web app that trains Mustafa for the GMAT Focus Edition using every official question
(GMAT Official Guide 2026–27 + its Online Question Bank, ~1,290 items). Build plan (source of truth):
https://claude.ai/artifact/EEBPFUNB3f7br2pGUzsBiA

## Working rules
- UK English in all UI text and docs. LaTeX (KaTeX `\( \)`) for any maths Claude writes; book maths stays as the book's images.
- Never write test runs to real data. Tests use a temp DB (`GMAT_DB=...`); `data/trainer.db` is real data.
- Verify every answer key with code where possible (SymPy / brute force); log disagreements in `pipeline/review/`.
- Check generated text for stray `\$`. Balance answer letters only for synthetic questions.
- Content is Mustafa's licensed copy: repo stays private, app runs on localhost/LAN only, never hosted.
- Never show or quote exam-fresh or reserve questions anywhere outside the app (chat, logs, commits messages).
- Commit small, descriptive commits. Back-ups are git history; do not delete data files without asking.

## Stack
- Server: Python 3 + FastAPI, SQLite (`data/trainer.db`), CSV export.
- Front end: React + TypeScript (Vite). Chrome app-mode window. Phone upload page via QR on the LAN.
- Launch: `Start GMAT Trainer.command` (starts server, opens window).

## Sources (relative to this repo's parent folder, `GMAT Practice/`)
- `GMAT Book/eBook/*.html` — Wiley eReader SingleFile pages. Book lives inside `<iframe id=wiley-ereader-frame srcdoc="...">`:
  `html.unescape` srcdoc first. Maths = base64 PNGs with alt text. Parse from HTML, not the PDF.
- `GMAT Book/GMATOfficial2627.pdf` (full, 1,102 pp) — cross-check only.
- `GMAT Book/GMATOfficial2627_lean.pdf` — Mustafa reads this; any question whose text appears in it = BURNED (practice only).
- Online Question Bank (starttest.com via mba.com) — pulled by Claude in the Claude app's built-in browser after Mustafa signs in;
  he must never see the items. Dedupe against the book by normalised text.
- `GMAT Trainer/` — OLD app. Archive only: import `data/questions.json`, `attempts.csv`, `runs.csv` into read-only `archive_*` tables.
  Old questions never enter any pool. `GMAT Trainer/reference/` = screenshots + saved HTML of the real exam UI (copy these exactly).

## Book counts (must match after extraction)
PS 293 (E 1–103, M 104–191, H 192–293), DS 294–439 (146), TPA 440–504 (65), RC 505–644 (140), CR 645–850 (206).
OQB DI listing: MSR 55, GI 47, TA 34, DS 176, TPA 74. OQB total ≈ 1,290.

## Pool rules
- States: exam-fresh, reserve (40% per type, same E/M/H mix as practice, fixed seed, frozen), practice-used, exam-used, burned, synthetic.
- Practice use → never eligible for exams. Exam use → never in another sim, allowed in practice. Reserve → exams only.
- RC passages and MSR sets move and display as whole units, consecutively.
- No selection bias from Mustafa's history. Sims follow the real section blueprint.

## Exam fidelity (exam mode)
Section order choice; one optional 10-min break after section 1 or 2; 45 min per section (Q 21, V 23, DI 20);
bookmark + Review & Edit (max 3 changes per section); calculator in DI only; no skipping; unanswered-at-time-out penalty;
end = score screen, then prompt to bulk-upload working photos. No pause, no explanations, Claude summon locked.

## Practice mode
Pause; layered help (hint → approach → book explanation → why each wrong option fails); help opened before answering marks
the attempt "assisted"; confidence + miss reason tags; optional checkpoints (Q7 ≈ 30 min left, Q14 ≈ 15 min left) and time cap;
blind review; per-question photo upload (Quant/DI only; Q number highlighted orange top-left).

## Claude summon
App keeps `live/state.json` current: mode, section, item id, timer, current choice, answer history, `locked` (true in exam mode).
Claude reads it, finds the item, follows `item_concepts` to the review-chapter section, answers.

## Adaptive model
1PL/Rasch. b init: E −1, M 0, H +1, spread within band by book position. θ per section, EAP update, same prior every run.
Next item: max information subject to blueprint, set and pool constraints; random among top 5.
Score: θ → 60–90 per section, total from sections; shown as a range; anchored on in-app sim vs Official Practice Exam pairs.
