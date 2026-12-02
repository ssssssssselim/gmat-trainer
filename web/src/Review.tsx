import { Fragment, useEffect, useState } from 'react'
import { api, type RunReview } from './api'
import { ItemView, choiceText } from './exam/ItemView'
import './exam/exam.css'

/** After a run: every question with the right answer, your choice, time and the book explanation. */
export function RunReviewPage({ runId }: { runId: number }) {
  const [r, setR] = useState<RunReview | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  useEffect(() => {
    api.review(runId).then(setR).catch((e) => setErr(String(e)))
  }, [runId])
  if (err) return <main className="home"><p className="err">{err}</p><a href="#/">Back</a></main>
  if (!r) return <main className="home">Loading…</main>
  return (
    <main className="home review">
      <p><a href="#/">← Home</a></p>
      <h1>Run {runId} review</h1>
      {r.sections.map((s) => (
        <section key={s.code}>
          <h2>{s.name}{s.score ? ` — ${s.score.score} (${s.score.low}–${s.score.high}), ${s.score.correct} of ${s.score.answered} correct` : ''}</h2>
          <table className="grid">
            <thead><tr><th>#</th><th>Type</th><th>Band</th><th>Yours</th><th>Answer</th><th>Time</th><th>Flags</th><th /></tr></thead>
            <tbody>
              {s.items.map((x) => (
                <Fragment key={x.item.id}>
                  <tr className={x.correct ? 'ok' : 'bad'}>
                    <td>{x.n}</td>
                    <td>{x.item.type}</td>
                    <td>{x.item.difficulty}</td>
                    <td>{choiceText(x.item, x.choice)}{x.edited ? ` (was ${choiceText(x.item, x.first_choice)})` : ''}</td>
                    <td>{choiceText(x.item, x.item.answer)}</td>
                    <td>{x.time_ms != null ? `${Math.round(x.time_ms / 1000)}s` : '—'}</td>
                    <td>{[x.bookmarked && 'bookmarked', x.edited && 'edited', x.assisted && 'help used'].filter(Boolean).join(', ')}</td>
                    <td><button onClick={() => setOpen(open === x.item.id ? null : x.item.id)}>{open === x.item.id ? 'Hide' : 'Show'}</button></td>
                  </tr>
                  {open === x.item.id && (
                    <tr>
                      <td colSpan={8} className="review-open">
                        <div className="review-item" style={{ position: 'relative', minHeight: x.item.type === 'RC' ? 520 : undefined }}>
                          <ItemView item={x.item} choice={x.choice} onChoose={() => {}} locked reveal />
                        </div>
                        <p><b>{x.item.topic}</b>{x.item.concept ? ` · ${x.item.concept}` : ''} · book question {x.item.book_no}</p>
                        <div dangerouslySetInnerHTML={{ __html: x.item.explanation_html ?? '' }} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </section>
      ))}
    </main>
  )
}
