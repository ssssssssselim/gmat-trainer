import { useEffect, useRef, useState } from 'react'
import type { Choice, Item } from '../api'
import { Html } from './parts'

const LETTERS = 'ABCDE'

type Props = {
  item: Item
  choice: Choice | null
  onChoose: (c: Choice) => void
  locked?: boolean
  reveal?: boolean // practice: mark the right answer and a wrong choice
  below?: React.ReactNode // practice panels under the question
}

/** One question, laid out the way the exam lays out its type. */
export function ItemView(p: Props) {
  const tabs = p.item.content.tabs
  if (p.item.type === 'RC' || tabs) {
    return (
      <div className="ex-split">
        <div className="ex-pane">
          {tabs ? <Tabs tabs={tabs} key={p.item.set_id ?? p.item.id} /> :
            <Html className={'ex-passage' + (p.item.passage_lines ? ' lines' : '')} html={p.item.passage_html} />}
        </div>
        <div className="ex-divider" />
        <div className="ex-pane">
          <Question {...p} />
          {p.below}
        </div>
      </div>
    )
  }
  return (
    <div className="ex-page">
      <Question {...p} />
      {p.below}
    </div>
  )
}

function Question({ item, choice, onChoose, locked, reveal }: Props) {
  if (item.content.grid === 'rows') return <RowGrid item={item} choice={choice} onChoose={onChoose} locked={locked} reveal={reveal} />
  if (item.type === 'TPA') return <TwoPart item={item} choice={choice} onChoose={onChoose} locked={locked} reveal={reveal} />
  if (item.type === 'GI') return <Dropdowns item={item} choice={choice} onChoose={onChoose} locked={locked} reveal={reveal} />
  const choices = item.content.choices ?? []
  return (
    <form onSubmit={(e) => e.preventDefault()}>
      <Stem item={item} />
      {item.type === 'DS' && (
        <div className="ex-statements">
          {(item.content.statements ?? []).map((s, i) => (
            <div className="ex-statement" key={i}>
              <span>({i + 1})</span>
              <Html html={s} />
            </div>
          ))}
        </div>
      )}
      <div className="ex-opts" role="radiogroup">
        {choices.map((c, i) => {
          const letter = LETTERS[i]
          const cls =
            'ex-opt' +
            (reveal && item.answer === letter ? ' px-correct' : '') +
            (reveal && choice === letter && item.answer !== letter ? ' px-chosen-wrong' : '')
          return (
            <label className={cls} key={i}>
              <input type="radio" name={'opt-' + item.id} checked={choice === letter} disabled={locked}
                onChange={() => onChoose(letter)} />
              <Html className="ex-opt-text" html={c} />
            </label>
          )
        })}
      </div>
    </form>
  )
}

function TwoPart({ item, choice, onChoose, locked, reveal }: Props) {
  const cols = item.content.columns ?? ['', '']
  const opts = item.content.options ?? []
  const heads = item.content.option_headers ?? []
  const cur = Array.isArray(choice) ? choice : [-1, -1]
  const pick = (col: number, row: number) => {
    const next = [...cur]
    next[col] = row
    onChoose(next)
  }
  const ans = Array.isArray(item.answer) ? item.answer : null
  return (
    <form onSubmit={(e) => e.preventDefault()}>
      <Html className="ex-stem" html={item.stem_html} />
      <table className="ex-tpa">
        <thead>
          <tr>
            {cols.map((c, i) => (
              <th key={i} className="c" dangerouslySetInnerHTML={{ __html: c }} />
            ))}
            {(heads.length ? heads : ['']).map((h, i) => (
              <th key={'h' + i} dangerouslySetInnerHTML={{ __html: h }} />
            ))}
          </tr>
        </thead>
        <tbody>
          {opts.map((cells, r) => (
            <tr key={r}>
              {[0, 1].map((col) => (
                <td key={col} className="c"
                  style={reveal && ans && ans[col] === r ? { background: 'rgb(210,240,210)' } : undefined}>
                  <input type="radio" name={`tpa-${item.id}-${col}`} checked={cur[col] === r} disabled={locked}
                    onChange={() => pick(col, r)} aria-label={`column ${col + 1}, option ${r + 1}`} />
                </td>
              ))}
              {cells.map((c, k) => (
                <td key={k} dangerouslySetInnerHTML={{ __html: c }} />
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {item.content.stem_after_html && <Html className="ex-stem" html={item.content.stem_after_html} />}
    </form>
  )
}

export function isComplete(item: Item, c: Choice | null | undefined) {
  if (c == null) return false
  if (item.content.grid === 'rows') return Array.isArray(c) && c.length === (item.content.options ?? []).length && c.every((x) => x >= 0)
  if (item.type === 'GI') return Array.isArray(c) && c.length === (item.content.dropdowns ?? []).length && c.every((x) => x >= 0)
  if (item.type === 'TPA') return Array.isArray(c) && c.length === 2 && c.every((x) => x >= 0)
  return typeof c === 'string'
}

/** Stem; for Table Analysis the data table is a set of images, one per sort order, chosen with "Sort by". */
function Stem({ item }: { item: Item }) {
  const ta = item.content.ta_sort
  if (!ta) return <Html className="ex-stem" html={item.stem_html} />
  const [before, after = ''] = item.stem_html.split(/<div class="ta-table"><\/div>/)
  return (
    <div className="ex-stem">
      <Html html={before} />
      <TaTable labels={ta.labels} views={ta.views} />
      <Html html={after} />
    </div>
  )
}

function TaTable({ labels, views }: { labels: string[]; views: string[] }) {
  const [k, setK] = useState(0)
  return (
    <div className="ex-ta">
      <div className="ex-ta-sort">
        <b>Sort by:</b>
        <select value={k} onChange={(e) => setK(Number(e.target.value))}>
          {labels.map((l, i) => <option key={i} value={i}>{l}</option>)}
        </select>
      </div>
      <Html html={views[k] ?? views[0]} />
    </div>
  )
}

/** Multi-Source Reasoning sources: tabs across the top of the left pane. */
function Tabs({ tabs }: { tabs: { title: string; html: string }[] }) {
  const [k, setK] = useState(0)
  return (
    <div className="ex-tabs">
      <div className="ex-tab-bar" role="tablist">
        {tabs.map((t, i) => (
          <button key={i} role="tab" aria-selected={i === k} className={i === k ? 'on' : ''} onClick={() => setK(i)}>{t.title}</button>
        ))}
      </div>
      <Html className="ex-passage ex-tab-body" html={tabs[k]?.html} />
    </div>
  )
}

/** One choice per statement row (Yes/No, True/False, ...): Table Analysis and some MSR questions. */
function RowGrid({ item, choice, onChoose, locked, reveal }: Props) {
  const cols = item.content.columns ?? ['Yes', 'No']
  const rows = item.content.options ?? []
  const cur = Array.isArray(choice) && choice.length === rows.length ? choice : rows.map(() => -1)
  const ans = Array.isArray(item.answer) ? item.answer : null
  return (
    <form onSubmit={(e) => e.preventDefault()}>
      <Stem item={item} />
      <table className="ex-tpa">
        <thead>
          <tr>
            {cols.map((c, i) => <th key={i} className="c" dangerouslySetInnerHTML={{ __html: c }} />)}
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((cells, r) => (
            <tr key={r}>
              {cols.map((_, col) => (
                <td key={col} className="c" style={reveal && ans && ans[r] === col ? { background: 'rgb(210,240,210)' } : undefined}>
                  <input type="radio" name={`grid-${item.id}-${r}`} checked={cur[r] === col} disabled={locked}
                    onChange={() => { const n = [...cur]; n[r] = col; onChoose(n) }} aria-label={`row ${r + 1}, ${cols[col]}`} />
                </td>
              ))}
              <td dangerouslySetInnerHTML={{ __html: cells.join(' ') }} />
            </tr>
          ))}
        </tbody>
      </table>
    </form>
  )
}

/** Graphics Interpretation: drop-down menus inside the statements. */
function Dropdowns({ item, choice, onChoose, locked, reveal }: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const dds = item.content.dropdowns ?? []
  const cur = Array.isArray(choice) && choice.length === dds.length ? choice : dds.map(() => -1)
  const ans = Array.isArray(item.answer) ? item.answer : null
  useEffect(() => {
    const root = ref.current
    if (!root) return
    root.querySelectorAll<HTMLSpanElement>('span.gi-dd').forEach((span) => {
      const i = Number(span.dataset.i)
      span.innerHTML = ''
      const sel = document.createElement('select')
      sel.disabled = !!locked
      sel.appendChild(new Option('Select...', '-1'))
      dds[i]?.forEach((o, k) => sel.appendChild(new Option(o, String(k))))
      sel.value = String(cur[i] ?? -1)
      if (reveal && ans) sel.style.outline = ans[i] === cur[i] ? '2px solid rgb(0,150,0)' : '2px solid rgb(210,0,0)'
      sel.onchange = () => { const n = [...cur]; n[i] = Number(sel.value); onChoose(n) }
      span.appendChild(sel)
    })
  })
  return (
    <form onSubmit={(e) => e.preventDefault()}>
      <Stem item={item} />
      <div className="ex-gi" ref={ref} dangerouslySetInnerHTML={{ __html: item.content.gi_html ?? '' }} />
      {reveal && ans && <p className="px-right">Answer: {ans.map((k, i) => dds[i]?.[k]).join(' · ')}</p>}
    </form>
  )
}

export function choiceText(_item: Item, c: Choice | null | undefined) {
  if (c == null) return '—'
  if (Array.isArray(c)) return c.map((i) => (i >= 0 ? String(i + 1) : '—')).join(' / ')
  return c
}
