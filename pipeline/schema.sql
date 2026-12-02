-- GMAT Trainer database. Content tables are rebuilt by the pipeline; history tables are never dropped.
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS items (
  id            TEXT PRIMARY KEY,             -- OG0001..OG0850 (book), QB<id> (Question Bank), SY#### (synthetic)
  source        TEXT NOT NULL CHECK (source IN ('book','oqb','synthetic')),
  book_no       INTEGER UNIQUE,
  oqb_id        TEXT,                         -- GMAC question ID from the book index (not unique: the index repeats some)
  section       TEXT NOT NULL CHECK (section IN ('Q','V','DI')),
  type          TEXT NOT NULL CHECK (type IN ('PS','DS','CR','RC','TPA','MSR','TA','GI')),
  difficulty    TEXT NOT NULL CHECK (difficulty IN ('E','M','H')),
  b             REAL NOT NULL,                -- Rasch difficulty
  set_id        TEXT REFERENCES sets(id),
  set_pos       INTEGER,
  concept       TEXT,                         -- concept named in the book index
  topic         TEXT,                         -- topic line from the explanation
  stem_html     TEXT NOT NULL,
  content_json  TEXT NOT NULL,                -- choices / statements / TPA columns + options / etc.
  answer_json   TEXT NOT NULL,                -- "B" or [i, j] for TPA
  explanation_html TEXT,
  wrong_analysis_json TEXT,                   -- Claude's analysis of wrong options (Quant/DI), labelled as such
  hint          TEXT,                         -- Claude's practice hint (a nudge, not the answer)
  page          INTEGER,
  expl_page     INTEGER,
  norm_text     TEXT NOT NULL,                -- normalised text, for de-duplication and the burn check
  pool          TEXT NOT NULL DEFAULT 'fresh'
                CHECK (pool IN ('fresh','reserve','practice_used','exam_used','burned')),
  verify_status TEXT NOT NULL DEFAULT 'key_agrees'
);
CREATE INDEX IF NOT EXISTS items_pool ON items(section, type, pool);

CREATE TABLE IF NOT EXISTS sets (
  id            TEXT PRIMARY KEY,             -- RC505, MSR..., one unit that moves and displays together
  type          TEXT NOT NULL,
  passage_html  TEXT,                          -- flowing paragraphs, as the exam shows them
  passage_book_html TEXT,                     -- the book's numbered lines (used when a question cites a line)
  tabs_json     TEXT,
  meta_json     TEXT                          -- e.g. {"line_refs": true}
);

CREATE TABLE IF NOT EXISTS concepts (
  id            TEXT PRIMARY KEY,             -- e.g. 3.2.1
  chapter       TEXT NOT NULL,
  heading       TEXT NOT NULL,
  html          TEXT
);
CREATE TABLE IF NOT EXISTS item_concepts (
  item_id       TEXT NOT NULL REFERENCES items(id),
  concept_id    TEXT NOT NULL REFERENCES concepts(id),
  PRIMARY KEY (item_id, concept_id)
);

-- History. Never rebuilt.
CREATE TABLE IF NOT EXISTS runs (
  id            INTEGER PRIMARY KEY,
  mode          TEXT NOT NULL CHECK (mode IN ('exam','practice')),
  section_order TEXT,                         -- e.g. "Q,V,DI"
  started_at    TEXT NOT NULL,
  ended_at      TEXT,
  break_after   INTEGER,                      -- section number the break followed, or NULL
  pause_seconds INTEGER NOT NULL DEFAULT 0,
  state_json    TEXT,                         -- resumable state
  score_json    TEXT
);
CREATE TABLE IF NOT EXISTS responses (
  id            INTEGER PRIMARY KEY,
  run_id        INTEGER NOT NULL REFERENCES runs(id),
  item_id       TEXT NOT NULL REFERENCES items(id),
  section       TEXT NOT NULL,
  position      INTEGER NOT NULL,
  choice_json   TEXT,
  correct       INTEGER,
  time_ms       INTEGER,
  changes       INTEGER NOT NULL DEFAULT 0,
  bookmarked    INTEGER NOT NULL DEFAULT 0,
  edited        INTEGER NOT NULL DEFAULT 0,
  assisted      INTEGER NOT NULL DEFAULT 0,
  confidence    TEXT,
  miss_reason   TEXT,
  answered_at   TEXT,
  UNIQUE (run_id, item_id)
);
CREATE TABLE IF NOT EXISTS exposures (
  id            INTEGER PRIMARY KEY,
  item_id       TEXT NOT NULL REFERENCES items(id),
  run_id        INTEGER REFERENCES runs(id),
  mode          TEXT NOT NULL CHECK (mode IN ('exam','practice','learning')),
  shown_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS photos (
  id            INTEGER PRIMARY KEY,
  run_id        INTEGER REFERENCES runs(id),
  item_id       TEXT REFERENCES items(id),
  path          TEXT NOT NULL,
  match_method  TEXT CHECK (match_method IN ('label','order','manual')),
  created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Pool rules, enforced here rather than by remembering to check.
-- Exam exposure: only fresh or reserve items, which then become exam_used.
CREATE TRIGGER IF NOT EXISTS exposure_exam_check BEFORE INSERT ON exposures
WHEN NEW.mode = 'exam' AND (SELECT pool FROM items WHERE id = NEW.item_id) NOT IN ('fresh','reserve')
BEGIN SELECT RAISE(ABORT, 'item not eligible for an exam'); END;
CREATE TRIGGER IF NOT EXISTS exposure_exam_mark AFTER INSERT ON exposures WHEN NEW.mode = 'exam'
BEGIN UPDATE items SET pool = 'exam_used' WHERE id = NEW.item_id; END;
-- Practice (or a learning session) never sees reserve items; a fresh item becomes practice_used.
CREATE TRIGGER IF NOT EXISTS exposure_practice_check BEFORE INSERT ON exposures
WHEN NEW.mode <> 'exam' AND (SELECT pool FROM items WHERE id = NEW.item_id) = 'reserve'
BEGIN SELECT RAISE(ABORT, 'reserve items are for exams only'); END;
CREATE TRIGGER IF NOT EXISTS exposure_practice_mark AFTER INSERT ON exposures WHEN NEW.mode <> 'exam'
BEGIN UPDATE items SET pool = 'practice_used' WHERE id = NEW.item_id AND pool = 'fresh'; END;

-- The old app's data, read-only reference.
CREATE TABLE IF NOT EXISTS archive_questions (id TEXT PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS archive_attempts (row_no INTEGER PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS archive_runs (row_no INTEGER PRIMARY KEY, json TEXT NOT NULL);
