export type Section = 'Q' | 'V' | 'DI'
export type Choice = string | number[]

export type Item = {
  id: string
  section: Section
  type: 'PS' | 'DS' | 'CR' | 'RC' | 'TPA' | 'MSR' | 'TA' | 'GI'
  stem_html: string
  content: {
    choices?: string[]
    statements?: string[]
    columns?: string[]
    option_headers?: string[]
    options?: string[][]
    stem_after_html?: string
    grid?: 'rows'
    dropdowns?: string[][]
    gi_html?: string
    tabs?: { title: string; html: string }[]
    ta_sort?: { labels: string[]; views: string[] }
  }
  set_id?: string | null
  set_pos?: number | null
  set_size?: number
  passage_html?: string
  passage_lines?: boolean
  // practice / review only
  answer?: Choice
  explanation_html?: string
  topic?: string | null
  concept?: string | null
  difficulty?: string
  book_no?: number
}

export type Help = {
  level: number
  levels?: number
  topic?: string | null
  concept?: string | null
  hint?: string | null
  explanation_html?: string | null
}

export type SectionScore = {
  theta: number
  sd: number
  score: number
  low: number
  high: number
  answered: number
  correct: number
  unanswered: number
}

export type Score = {
  sections: Partial<Record<Section, SectionScore>>
  total: { score: number; low: number; high: number } | null
  calibrated: boolean
}

export type RunView = {
  run_id: number
  mode: 'exam' | 'practice'
  phase: 'order' | 'intro' | 'item' | 'review' | 'review_item' | 'break_offer' | 'break' | 'done'
  order: (Section | 'MIX')[]
  sections: Section[]
  options: Record<string, unknown>
  now: number
  section?: Section | 'MIX'
  section_name?: string
  section_index?: number
  n_total?: number
  deadline?: number
  time_left_ms?: number
  paused?: boolean
  clock_stopped?: boolean // paused, or practice is showing an answer
  edits_left?: number
  bookmarks?: string[]
  position?: number
  item?: Item
  choice?: Choice | null
  bookmarked?: boolean
  revealed?: boolean
  help_level?: number
  help?: Help
  review?: { n: number; id: string; bookmarked: boolean; answered: boolean }[]
  break_until?: number | null
  break_number?: number
  score?: Score
}

async function call<T>(method: string, url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method,
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!r.ok) {
    let msg = r.statusText
    try {
      msg = (await r.json()).detail ?? msg
    } catch {
      /* keep status text */
    }
    throw new Error(msg)
  }
  return r.json()
}

export const api = {
  newRun: (mode: 'exam' | 'practice', order?: Section[], options: Record<string, unknown> = {}) =>
    call<RunView>('POST', '/api/runs', { mode, order, options }),
  run: (id: number) => call<RunView>('GET', `/api/runs/${id}`),
  act: (id: number, action: string, body: Record<string, unknown> = {}) =>
    call<RunView>('POST', `/api/runs/${id}/${action}`, body),
  runs: () => call<RunSummary[]>('GET', '/api/runs'),
  review: (id: number) => call<RunReview>('GET', `/api/runs/${id}/review`),
  stats: () => call<{ pools: { section: string; type: string; pool: string; n: number }[] }>('GET', '/api/stats'),
}

export type RunSummary = {
  id: number
  mode: string
  section_order: string
  started_at: string
  ended_at: string | null
  score_json: string | null
}

export type ReviewRow = {
  n: number
  item: Item
  choice: Choice | null
  first_choice: Choice | null
  correct: boolean
  time_ms: number | null
  bookmarked: boolean
  edited: boolean
  assisted: boolean
}

export type RunReview = {
  score: Score
  sections: { code: Section; name: string; items: ReviewRow[]; score: SectionScore | null }[]
}

export const SECTION_NAMES: Record<Section, string> = {
  Q: 'Quantitative Reasoning',
  V: 'Verbal Reasoning',
  DI: 'Data Insights',
}
