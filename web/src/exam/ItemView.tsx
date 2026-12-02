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
  if (p.item.type === 'RC') {
    return (
      <div className="ex-split">
        <div className="ex-pane">
          <Html className={'ex-passage' + (p.item.passage_lines ? ' lines' : '')} html={p.item.passage_html} />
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
  if (item.type === 'TPA') return <TwoPart item={item} choice={choice} onChoose={onChoose} locked={locked} reveal={reveal} />
  const choices = item.content.choices ?? []
  return (
    <form onSubmit={(e) => e.preventDefault()}>
      <Html className="ex-stem" html={item.stem_html} />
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
  if (item.type === 'TPA') return Array.isArray(c) && c.length === 2 && c.every((x) => x >= 0)
  return typeof c === 'string'
}

export function choiceText(_item: Item, c: Choice | null | undefined) {
  if (c == null) return '—'
  if (Array.isArray(c)) return c.map((i) => (i >= 0 ? String(i + 1) : '—')).join(' / ')
  return c
}
