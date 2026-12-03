# GMAT Trainer

Local web app for GMAT Focus Edition practice and exam simulation.

## Start and quit
1. Open **GMAT Practice → GMAT_Trainer_v2** in Finder.
2. Double-click **Start GMAT Trainer.command**. A Terminal window starts the server and Chrome opens the app.
3. To quit, close the app window, then close the Terminal window.

If macOS blocks the file the first time, right-click it and choose **Open**.

## Home screen
The home screen starts a sim or a practice set, shows what is left in each question pool, and lists past runs. An unfinished run has a **Resume** link; a finished one has a **Review** link.

The app holds 1,297 questions. Each sits in one pool, which controls where it can appear.

| Pool | Used in exam sims | Used in practice |
| --- | --- | --- |
| Exam-fresh | Yes | Yes, and it then leaves the exam pool |
| Reserve | Yes | Never |
| Practice-used | Never | Yes |
| Exam-used | Never again | Yes |
| Burned (already seen in your lean PDF) | Never | Yes |

Every fresh question you practise is one fewer for future sims.

## Exam simulation
**Start a full sim** runs all three sections with real timing, no pause and no help.

| Section | Questions | Time |
| --- | --- | --- |
| Quantitative Reasoning | 21 | 45 min |
| Verbal Reasoning | 23 | 45 min |
| Data Insights | 20 | 45 min |

1. Pick one of the six section orders.
2. Read the section instructions and click **Next** to start the clock.
3. Answer each question, click **Next**, and confirm. You cannot skip.
4. Use the bookmark icon at the top right to flag a question.
5. After the last question, the **Review Center** lets you reopen any question and change up to 3 answers while time remains.
6. Click **End Section Review** to move on. One optional 10-minute break is offered after the first or second section.
7. The score report appears at the end.

- The clock icon hides or shows the timer, and a warning appears with 5 minutes left.
- The calculator is available in Data Insights only. You can drag it around the screen.
- Difficulty adapts to your answers as you go.
- Unanswered questions at time-out are penalised.
- Closing the window does not stop the clock.

## Practice mode
Practice shows the answer and explanation after each question, and lets you pause and ask for help.

To set up a set, tick the sections you want. Turn on **Adaptive difficulty** if wanted, and set a time cap per section (45 minutes if left blank). Then click **Start practice**.

**Help** opens in three steps:

1. Topic and concept.
2. A hint written by Claude (book questions only for now).
3. The book or bank explanation.

Opening help before you answer marks the attempt as help used. After answering, tag your **confidence** and, if you missed it, **why**. Then click **Next**.

- **Pause** stops the clock.
- **Photo** (Quant and Data Insights) shows a QR code for uploading your working for that question.
- **Save for Later** ends the set and scores what you answered. Despite its name, you cannot resume that set afterwards. To continue later, press **Pause** and close the window, then use **Resume** on the home screen.

## Results, review and photos
The score report gives each section a score with a likely range and the number correct. A total appears only when all three sections were taken.

**Review** lists every question with its type, difficulty band, your answer, the right answer, time taken and flags (bookmarked, edited, help used). Click **Show** to see the question, explanation and any photos.

Uploading working:

1. Put your phone on the same Wi-Fi as the Mac.
2. Scan the QR code, on the score report or from the **Photo** button.
3. Take or choose your photos.

For end-of-run uploads, write each question number at the top left of the page and highlight it in orange. Then ask Claude to match the photos to their questions.

## Asking Claude
Open Claude in the app's folder and ask about the question on screen. The app records which question is showing. During an exam sim this is locked and carries no answers.

## Your data
Your history lives in `data/trainer.db` inside GMAT_Trainer_v2. Run only this copy, so your history stays in one place. That file is not backed up to GitHub.

## Current limits
- Scores are uncalibrated estimates until paired with Official Practice Exams.
- The 447 bank-only questions have no Claude hint yet.
- 124 bank-only questions have no difficulty label in the bank and are treated as Medium.
- Time checkpoints, blind review and CSV export are not built.
- The underlined letters on exam buttons do not work as keyboard shortcuts.

## For developers

Local web app for GMAT Focus Edition practice and exam simulation. See `CLAUDE.md` for rules and the build plan link.

### Run
Double-click `Start GMAT Trainer.command`. It builds the front end if needed, starts the server on port 8765 and opens a Chrome app-mode window.

Development:
```
.venv/bin/uvicorn server.main:app --reload --port 8765
cd web && npm run dev        # http://localhost:5173, proxies /api to 8765
.venv/bin/pytest
```

### Content pipeline
```
.venv/bin/python pipeline/decode_ebook.py   # eBook pages -> pipeline/cache/
.venv/bin/python pipeline/extract_book.py   # 850 items -> pipeline/out/book_items.json, images -> content/images/
.venv/bin/python pipeline/build_db.py       # -> data/trainer.db (keeps history and pool states), report in pipeline/review/
```
The reserve split is frozen in `pipeline/reserve_split.json` (ids only). Delete it only to re-split on purpose.

### Layout
- `server/` FastAPI app
- `web/` React + TypeScript (Vite)
- `pipeline/` extraction, checks, DB build
- `content/images/` images extracted from the book
- `data/trainer.db` real data (not committed; rebuildable)

### Remote
Private GitHub repository `gmat-trainer`. Question content, images, the database and the exam reference files are gitignored.
