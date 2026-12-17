import { useEffect, useState } from 'react'
import { api, SECTION_NAMES, type RunSummary, type Section } from './api'
import { Exam } from './exam/Exam'
import { RunReviewPage } from './Review'
import './App.css'

function useHash() {
  const [h, setH] = useState(window.location.hash)
  useEffect(() => {
    const f = () => setH(window.location.hash)
    window.addEventListener('hashchange', f)
    return () => window.removeEventListener('hashchange', f)
  }, [])
  return h
}

/** Every order the given sections can run in; the first is the order given. */
function permutations(xs: Section[]): Section[][] {
  if (xs.length < 2) return [xs]
  return xs.flatMap((x) => permutations(xs.filter((y) => y !== x)).map((rest) => [x, ...rest]))
}

export default function App() {
  const hash = useHash()
  const run = hash.match(/^#\/run\/(\d+)/)
  const review = hash.match(/^#\/review\/(\d+)/)
  if (run) return <Exam key={run[1]} runId={Number(run[1])} onExit={() => (window.location.hash = '#/')} />
  if (review) return <RunReviewPage runId={Number(review[1])} />
  return <Home />
}

function Home() {
  const [runs, setRuns] = useState<RunSummary[]>([])
  const [pools, setPools] = useState<Record<string, Record<string, number>>>({})
  const [sections, setSections] = useState<Section[]>(['Q'])
  const [adaptive, setAdaptive] = useState(false)
  const [cap, setCap] = useState('')
  const [structure, setStructure] = useState<'structured' | 'unstructured'>('unstructured')
  const [counts, setCounts] = useState<Partial<Record<Section, string>>>({})
  const [order, setOrder] = useState<Section[] | null>(null) // null = the usual Q, V, DI order
  const structured = structure === 'structured'
  const missingCount = structured && sections.some((s) => !(Number(counts[s]) >= 1))
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => {
    api.runs().then(setRuns).catch((e) => setErr(String(e)))
    api.stats().then((s) => {
      const out: Record<string, Record<string, number>> = {}
      for (const r of s.pools) {
        out[r.section] ??= {}
        out[r.section][r.pool] = (out[r.section][r.pool] ?? 0) + r.n
      }
      setPools(out)
    })
  }, [])

  const start = async (mode: 'exam' | 'practice') => {
    try {
      const v = mode === 'exam'
        ? await api.newRun('exam')
        : await api.newRun('practice', structured ? order ?? sections : sections, {
          sections, adaptive, structure, time_cap_min: cap ? Number(cap) : undefined,
          counts: Object.fromEntries(sections.filter((s) => counts[s]).map((s) => [s, Number(counts[s])])),
        })
      window.location.hash = `#/run/${v.run_id}`
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e))
    }
  }

  const toggle = (s: Section) => {
    setOrder(null) // a chosen order only fits the sections it was chosen for
    setSections((cur) => (cur.includes(s) ? cur.filter((x) => x !== s) : [...cur, s].sort((a, b) => 'QVDI'.indexOf(a) - 'QVDI'.indexOf(b))))
  }

  return (
    <main className="home">
      <h1>GMAT Trainer</h1>
      {err && <p className="err">{err}</p>}
      <section className="cards">
        <div className="card">
          <h2>Exam simulation</h2>
          <p>All three sections, real timing, section order choice, optional break, Review &amp; Edit. No pause and no
            help. Draws only exam-fresh and reserve questions; every question used becomes exam-used.</p>
          <button onClick={() => start('exam')}>Start a full sim</button>
        </div>
        <div className="card">
          <h2>Practice</h2>
          <div className="row" role="radiogroup" aria-label="Practice structure">
            <label><input type="radio" name="structure" checked={!structured} onChange={() => setStructure('unstructured')} /> Unstructured (sections mixed)</label>
            <label><input type="radio" name="structure" checked={structured} onChange={() => setStructure('structured')} /> Structured (each section on its own)</label>
          </div>
          <div className="sections">
            {(['Q', 'V', 'DI'] as Section[]).map((s) => (
              <div key={s} className="section-row">
                <label><input type="checkbox" checked={sections.includes(s)} onChange={() => toggle(s)} /> {SECTION_NAMES[s]}</label>
                {sections.includes(s) && (
                  <label className="count">Questions{' '}
                    <input className="num count-in" inputMode="numeric" aria-label={`Questions of ${SECTION_NAMES[s]}`}
                      value={counts[s] ?? ''} placeholder={structured ? 'needed' : 'no limit'}
                      onChange={(e) => setCounts({ ...counts, [s]: e.target.value.replace(/\D/g, '') })} />
                  </label>
                )}
              </div>
            ))}
          </div>
          {structured && sections.length > 1 && (
            <div className="row">
              <label>Section order{' '}
                <select className="order" value={(order ?? sections).join(',')}
                  onChange={(e) => setOrder(e.target.value.split(',') as Section[])}>
                  {permutations(sections).map((p) => (
                    <option key={p.join(',')} value={p.join(',')}>{p.map((s) => SECTION_NAMES[s]).join(' → ')}</option>
                  ))}
                </select>
              </label>
            </div>
          )}
          <div className="row">
            <label><input type="checkbox" checked={adaptive} onChange={(e) => setAdaptive(e.target.checked)} /> Adaptive difficulty</label>
            <label>Time cap (minutes{structured ? ', per section' : ', whole set'}) <input className="num" value={cap} onChange={(e) => setCap(e.target.value.replace(/\D/g, ''))} placeholder="45" /></label>
          </div>
          <p className="hint">{structured
            ? `Each ticked section runs on its own, one after another${sections.length > 1 ? ' in the order you choose' : ''}, for the number of questions you enter.`
            : 'Questions from the ticked sections come mixed together. A section with a number stops at that number; with no number, the set runs until the time cap or until you stop it.'}</p>
          <p>Pause, help in layers, the answer and book explanation after each question. Practice never uses reserve
            questions, and any exam-fresh question it shows leaves the exam pool.</p>
          <button disabled={!sections.length || missingCount} onClick={() => start('practice')}>Start practice</button>
          {missingCount && <span className="hint need"> Enter at least 1 question for each ticked section.</span>}
        </div>
      </section>

      <h2>Question pools</h2>
      <table className="grid">
        <thead><tr><th>Section</th><th>Exam-fresh</th><th>Reserve</th><th>Practice-used</th><th>Exam-used</th><th>Burned</th></tr></thead>
        <tbody>
          {(['Q', 'V', 'DI'] as Section[]).map((s) => (
            <tr key={s}>
              <td>{SECTION_NAMES[s]}</td>
              {['fresh', 'reserve', 'practice_used', 'exam_used', 'burned'].map((p) => <td key={p}>{pools[s]?.[p] ?? 0}</td>)}
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Runs</h2>
      {runs.length === 0 ? <p>No runs yet.</p> : (
        <table className="grid">
          <thead><tr><th>#</th><th>Mode</th><th>Sections</th><th>Started</th><th>Score</th><th /></tr></thead>
          <tbody>
            {runs.map((r) => {
              const sc = r.score_json ? JSON.parse(r.score_json) : null
              return (
                <tr key={r.id}>
                  <td>{r.id}</td>
                  <td>{r.mode}</td>
                  <td>{r.section_order}</td>
                  <td>{r.started_at}</td>
                  <td>{sc?.total ? `${sc.total.score} (${sc.total.low}–${sc.total.high})` :
                    sc ? Object.entries(sc.sections).map(([k, x]) => `${k} ${(x as { score: number }).score}`).join(', ') : '—'}</td>
                  <td>{r.ended_at ? <a href={`#/review/${r.id}`}>Review</a> : <a href={`#/run/${r.id}`}>Resume</a>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </main>
  )
}
