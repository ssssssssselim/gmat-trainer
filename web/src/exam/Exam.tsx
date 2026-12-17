import { useCallback, useEffect, useRef, useState } from 'react'
import { api, SECTION_NAMES, type Choice, type RunView, type Section } from '../api'
import { ItemView, isComplete } from './ItemView'
import { Footer, Header, Html, Icon, Modal, WhiteboardIcon, fmtClock, useCountdown, type FootButton } from './parts'
import { INSTRUCTIONS, BREAK_OFFER, BREAK_ON } from './copy'
import { PhotoQR } from './PhotoQR'
import { Calculator } from './Calculator'
import './exam.css'

const ORDERS: Section[][] = [
  ['Q', 'V', 'DI'], ['Q', 'DI', 'V'], ['V', 'DI', 'Q'], ['V', 'Q', 'DI'], ['DI', 'V', 'Q'], ['DI', 'Q', 'V'],
]
const CONFIDENCE = ['Sure', 'Fairly sure', 'Guess']
const MISS = ['Concept gap', 'Misread', 'Careless slip', 'Too slow', 'Trap answer', 'Ran out of time']

type Dialog = null | 'confirm' | 'required' | 'end_review' | 'five_min' | 'edit' | 'quit' | 'photo'

export function Exam({ runId, onExit }: { runId: number; onExit: () => void }) {
  const [v, setV] = useState<RunView | null>(null)
  const [choice, setChoice] = useState<Choice | null>(null)
  const [dialog, setDialog] = useState<Dialog>(null)
  const [err, setErr] = useState<string | null>(null)
  const [orderPick, setOrderPick] = useState(0)
  const [tags, setTags] = useState<{ confidence?: string; miss_reason?: string }>({})
  const [calc, setCalc] = useState(false)
  const warned = useRef<Record<string, boolean>>({})

  const apply = useCallback((nv: RunView) => {
    setV(nv)
    setChoice(nv.choice ?? null)
    setErr(null)
  }, [])

  useEffect(() => {
    api.run(runId).then(apply).catch((e) => setErr(String(e)))
  }, [runId, apply])

  const act = useCallback(
    async (action: string, body: Record<string, unknown> = {}) => {
      try {
        apply(await api.act(runId, action, body))
      } catch (e) {
        setErr(e instanceof Error ? e.message : String(e))
      }
    },
    [runId, apply],
  )

  // While stopped (paused, or showing an answer in practice) the clock shows the server's frozen time left. Before, any re-render (the break countdown ticked
  // every 250 ms, even outside a break) recomputed deadline minus now, so a paused clock kept counting down.
  const timeLeft = useCountdown(v?.deadline, v?.now ?? Date.now(), !!(v?.clock_stopped ?? v?.paused), v?.time_left_ms)
  const breakLeft = useCountdown(v?.break_until ?? undefined, v?.now ?? Date.now(), v?.phase !== 'break')

  // Clock runs out: ask the server, which ends the section (or the break).
  useEffect(() => {
    if (!v) return
    const timed = ['item', 'review', 'review_item'].includes(v.phase) && !(v.clock_stopped ?? v.paused)
    if (timed && v.deadline && timeLeft === 0) api.run(runId).then(apply)
    if (v.phase === 'break' && v.break_until && breakLeft === 0) api.run(runId).then(apply)
    if (timed && v.mode === 'exam' && timeLeft > 0 && timeLeft <= 5 * 60 * 1000 && v.section && !warned.current[v.section]) {
      warned.current[v.section] = true
      setDialog('five_min')
    }
  }, [v, timeLeft, breakLeft, runId, apply])

  useEffect(() => setTags({}), [v?.item?.id])

  if (!v) return <div className="ex">{err ?? 'Loading…'}</div>
  const practice = v.mode === 'practice'
  const cur = v.item?.section ?? v.section // in a mixed practice set, the section of the question on screen

  const tools =
    cur === 'DI' && ['item', 'review_item'].includes(v.phase) ? (
      <div className="ex-sub-tools" style={{ left: 15 + (v.section_name?.length ?? 0) * 8.2 + 14 }}>
        <button title="Whiteboard"><WhiteboardIcon /></button>
        <button title="Calculator" onClick={() => setCalc((c) => !c)}><Icon name="calculator" /></button>
      </div>
    ) : (
      <div className="ex-sub-tools" style={{ left: 15 + (v.section_name?.length ?? 0) * 8.2 + 14 }}>
        <button title="Whiteboard"><WhiteboardIcon /></button>
      </div>
    )

  const pauseBtn: FootButton[] = practice && (v.paused || !v.clock_stopped) // nothing to pause while an answer is showing
    ? [{ label: v.paused ? 'Resume' : 'Pause', icon: v.paused ? 'play' : 'pause', onClick: () => act('pause') }]
    : []
  const helpBtn: FootButton[] = practice && v.phase === 'item' && !v.revealed
    ? [{ label: 'Help', icon: 'help', onClick: () => act('help') }]
    : []
  const quitBtn: FootButton[] = practice ? [{ label: 'Save for Later', k: 'S', icon: 'save', onClick: () => setDialog('quit') }] : []
  const photoBtn: FootButton[] = practice && v.phase === 'item' && cur !== 'V'
    ? [{ label: 'Photo', k: 'o', icon: 'save', onClick: () => setDialog('photo') }]
    : []

  let body: React.ReactNode = null
  let header: React.ReactNode = null
  let footer: React.ReactNode = null

  switch (v.phase) {
    case 'order': {
      header = <Header sub="" />
      body = (
        <div className="ex-page">
          <h1 className="ex-centre-title" style={{ fontSize: 16 }}>Select Section Order</h1>
          <p><b>Select the order in which the exam sections are to be administered.</b></p>
          <p className="ex-red">You have one (1) minute to make your selection in the GMAT exam. If you do not make your selection
            within one (1) minute, the first option listed will be selected, and you will take the exam in the following order:
            Quantitative Reasoning, Verbal Reasoning, Data Insights.</p>
          <p>Six different section order options are presented below. Once you select your section order, you must view ALL
            questions in each section, in the order you selected, before moving to the next section. You will NOT be able to
            return to this screen.</p>
          <div className="ex-order-grid">
            {ORDERS.map((o, i) => (
              <label className="ex-order-opt" key={i}>
                <input type="radio" name="order" checked={orderPick === i} onChange={() => setOrderPick(i)} />
                <span>{o.map((s) => <div key={s}>{SECTION_NAMES[s]}</div>)}</span>
              </label>
            ))}
          </div>
          <p>Click <b>Next</b> to start the exam. You will begin the exam on the next screen.</p>
        </div>
      )
      footer = <Footer right={[{ label: 'Next', icon: 'next', iconAfter: true, onClick: () => act('order', { order: ORDERS[orderPick] }) }]} />
      break
    }
    case 'intro': {
      header = <Header sub="" />
      body = (
        <div className="ex-page">
          {practice && (
            <p><b>This practice set:</b> {v.n_total ? `${v.n_total} question${v.n_total === 1 ? '' : 's'}` : 'no question limit'},{' '}
              {Number(v.options.time_cap_min) || 45} minutes
              {v.section === 'MIX' ? ' for the whole set.' : " for this section. The time and count in the instructions below are the real exam's."}</p>
          )}
          <Html html={INSTRUCTIONS[v.section!]} />
        </div>
      )
      footer = <Footer left={[...quitBtn]} right={[{ label: 'Next', icon: 'next', iconAfter: true, onClick: () => act('begin') }]} />
      break
    }
    case 'item':
    case 'review_item': {
      const item = v.item!
      const inReview = v.phase === 'review_item'
      header = (
        <Header timeLeft={timeLeft} position={v.position} total={v.n_total} bookmarked={v.bookmarked}
          onBookmark={() => act('bookmark')} editsLeft={inReview ? v.edits_left : undefined}
          sub={v.section_name} tools={tools} />
      )
      const below = practice ? (
        <PracticePanel v={v} onHelp={() => act('help')} tags={tags} setTags={setTags} />
      ) : null
      body = (
        <ItemView item={item} choice={choice} onChoose={(c) => !v.revealed && setChoice(c)} locked={!!v.revealed}
          reveal={!!v.revealed} below={below} />
      )
      const next = () => {
        if (v.revealed) return act('next', tags)
        if (!isComplete(item, choice)) return setDialog('required')
        if (inReview) {
          if (JSON.stringify(choice) !== JSON.stringify(v.choice)) return setDialog('edit')
          return act('review_back')
        }
        setDialog('confirm')
      }
      footer = (
        <Footer left={[...helpBtn, ...pauseBtn, ...photoBtn, ...quitBtn]}
          right={[inReview
            ? { label: 'Review Center', k: 'R', icon: 'collection', iconAfter: true, onClick: next }
            : { label: 'Next', icon: 'next', iconAfter: true, onClick: next }]} />
      )
      break
    }
    case 'review': {
      header = <Header timeLeft={timeLeft} editsLeft={v.edits_left} sub={`Review Center: ${v.section_name}`} />
      const rows = v.review ?? []
      const cols = [rows.slice(0, 10), rows.slice(10, 20), rows.slice(20)].filter((c) => c.length)
      body = (
        <div className="ex-page ex-rc">
          <h2>Click on a Question below to Review &amp; Edit</h2>
          <div className="ex-rc-text">You can review any question (regardless of bookmark status) and edit up to three (3) answers
            in this section before the section time expires. The section time and number of answer edits remaining are shown in
            the upper right-hand corner.</div>
          <div className="ex-rc-tables">
            {cols.map((c, k) => (
              <table className="ex-rc-table" key={k}>
                <thead><tr><th>Question</th><th>Bookmarked</th></tr></thead>
                <tbody>
                  {c.map((r) => (
                    <tr key={r.id}>
                      <td style={{ width: 98 }}><button onClick={() => act('review_open', { item_id: r.id })}>{r.n}</button></td>
                      <td style={{ width: 130 }}>{r.bookmarked ? <Icon name="bookmarkFill" title="Bookmarked" /> : null}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ))}
          </div>
        </div>
      )
      footer = <Footer left={[...pauseBtn]} right={[{ label: 'End Section Review', k: 'E', onClick: () => setDialog('end_review') }]} />
      break
    }
    case 'break_offer': {
      header = <Header sub="" />
      body = <div className="ex-page"><Html html={BREAK_OFFER} /></div>
      footer = (
        <Footer right={[
          { label: 'Continue Exam', k: 'C', onClick: () => act('break', { take: false }) },
          { label: 'Begin Break', k: 'B', onClick: () => act('break', { take: true }) },
        ]} />
      )
      break
    }
    case 'break': {
      header = <Header sub="" timeLeft={breakLeft} />
      body = (
        <div className="ex-page">
          <h1 className="ex-centre-title">Optional Break</h1>
          <Html html={BREAK_ON} />
          <p style={{ textAlign: 'center', fontSize: 28, marginTop: 40 }}>{fmtClock(breakLeft)}</p>
        </div>
      )
      footer = <Footer right={[{ label: 'Continue', k: 'C', icon: 'next', iconAfter: true, onClick: () => act('break') }]} />
      break
    }
    case 'done': {
      header = <Header sub="" />
      body = <ScoreReport v={v} />
      footer = <Footer right={[{ label: 'Finish', k: 'F', icon: 'next', iconAfter: true, onClick: onExit }]} />
      break
    }
  }

  return (
    <div className="ex">
      {header}
      <main className="ex-body">
        {body}
        {v.paused && <div className="px-paused">Paused. The clock has stopped.</div>}
      </main>
      {footer}
      {calc && cur === 'DI' && ['item', 'review_item'].includes(v.phase) && <Calculator onClose={() => setCalc(false)} />}
      {err && <div className="px-error" onClick={() => setErr(null)}>{err}</div>}
      {dialog === 'confirm' && (
        <Modal title="Response Confirmation" buttons={[
          { label: 'Yes', onClick: () => { setDialog(null); act('answer', { choice, ...tags }) } },
          { label: 'No', onClick: () => setDialog(null) },
        ]}>
          <p>Have you completed your response?</p>
          <p>Click Yes to move to the next question.<br />Click No to continue responding to this question.</p>
        </Modal>
      )}
      {dialog === 'required' && (
        <Modal title="Answer Required" buttons={[{ label: 'OK', onClick: () => setDialog(null) }]}>
          <p>You cannot continue with this question unanswered.</p>
        </Modal>
      )}
      {dialog === 'edit' && (
        <Modal title="Answer Edit" buttons={[
          { label: 'Yes', onClick: () => { setDialog(null); act('answer', { choice }) } },
          { label: 'No', onClick: () => setDialog(null) },
        ]}>
          <p>You have changed your answer. This will use one of your {v.edits_left} remaining answer edits.</p>
          <p>Click Yes to save the change and return to the Review Center.</p>
        </Modal>
      )}
      {dialog === 'end_review' && (
        <Modal title="End Section Review" buttons={[
          { label: 'Yes', onClick: () => { setDialog(null); act('end_section') } },
          { label: 'No', onClick: () => setDialog(null) },
        ]}>
          <p>Are you sure you want to end the review of this section?</p>
          <p>If you click Yes, you will NOT be able to return to this section.</p>
        </Modal>
      )}
      {dialog === 'five_min' && (
        <Modal title="Time Warning" buttons={[{ label: 'OK', onClick: () => setDialog(null) }]}>
          <p>You have five (5) minutes remaining in this section.</p>
        </Modal>
      )}
      {dialog === 'photo' && v.item && (
        <Modal title="Working Photo" buttons={[{ label: 'Done', onClick: () => setDialog(null) }]} onClose={() => setDialog(null)}>
          <p>Scan with your phone (same Wi-Fi). Photos go to this question.</p>
          <PhotoQR runId={v.run_id} itemId={v.item.id} />
        </Modal>
      )}
      {dialog === 'quit' && (
        <Modal title="End Practice" buttons={[
          { label: 'Yes', onClick: () => { setDialog(null); act('quit') } },
          { label: 'No', onClick: () => setDialog(null) },
        ]}>
          <p>End this practice set now and see the results for the questions you have answered?</p>
        </Modal>
      )}
    </div>
  )
}

function PracticePanel({ v, onHelp, tags, setTags }: {
  v: RunView
  onHelp: () => void
  tags: { confidence?: string; miss_reason?: string }
  setTags: (t: { confidence?: string; miss_reason?: string }) => void
}) {
  const item = v.item!
  const h = v.help
  const right = v.revealed && JSON.stringify(v.choice) === JSON.stringify(item.answer)
  return (
    <>
      {h && !v.revealed && (
        <div className="px-panel">
          <h4>Help {h.level} of {h.levels ?? 3}{h.level < (h.levels ?? 3) && <button style={{ marginLeft: 10 }} onClick={onHelp}>{h.level === 1 ? 'Show a hint' : 'Show the book explanation'}</button>}</h4>
          {h.topic && <p>Topic: {h.topic}{h.concept ? ` · ${h.concept}` : ''}</p>}
          {h.hint && <p><b>Hint</b> <span style={{ color: '#666', fontSize: 13 }}>(written by Claude)</span><br />{h.hint}</p>}
          {h.explanation_html && <><p><b>Book explanation</b></p><Html html={h.explanation_html} /></>}
        </div>
      )}
      {v.revealed && (
        <div className="px-panel">
          <p className={right ? 'px-right' : 'px-wrong'}>
            {right ? 'Correct.' : 'Not correct.'} {item.type !== 'TPA' && <>The answer is {String(item.answer)}.</>}
          </p>
          <div className="px-tags">
            <span>Confidence:</span>
            {CONFIDENCE.map((c) => (
              <button key={c} className={tags.confidence === c ? 'on' : ''} onClick={() => setTags({ ...tags, confidence: c })}>{c}</button>
            ))}
          </div>
          {!right && (
            <div className="px-tags">
              <span>Why missed:</span>
              {MISS.map((c) => (
                <button key={c} className={tags.miss_reason === c ? 'on' : ''} onClick={() => setTags({ ...tags, miss_reason: c })}>{c}</button>
              ))}
            </div>
          )}
          {item.topic && <p>Topic: {item.topic}{item.concept ? ` · ${item.concept}` : ''} (book question {item.book_no})</p>}
          <Html html={item.explanation_html} />
        </div>
      )}
    </>
  )
}

function ScoreReport({ v }: { v: RunView }) {
  const s = v.score
  const secs = [...new Set([...v.order, ...v.sections])].filter((c): c is Section => c !== 'MIX' && !!s?.sections[c])
  return (
    <div className="ex-page">
      <h1 className="ex-centre-title">Score Report</h1>
      <table className="ex-rc-table" style={{ margin: '0 auto 24px', minWidth: 560 }}>
        <thead><tr><th>Section</th><th>Score</th><th>Range</th><th>Correct</th></tr></thead>
        <tbody>
          {secs.map((c) => {
            const x = s!.sections[c]!
            return (
              <tr key={c}>
                <td style={{ fontSize: 16, padding: '4px 12px', textAlign: 'left' }}>{SECTION_NAMES[c]}</td>
                <td style={{ fontSize: 18 }}>{x.score}</td>
                <td style={{ fontSize: 14 }}>{x.low}–{x.high}</td>
                <td style={{ fontSize: 14 }}>{x.correct} of {x.answered}{x.unanswered ? ` (${x.unanswered} unanswered)` : ''}</td>
              </tr>
            )
          })}
          {s?.total && (
            <tr>
              <td style={{ fontSize: 16, padding: '4px 12px', textAlign: 'left' }}>Total</td>
              <td style={{ fontSize: 18 }}>{s.total.score}</td>
              <td style={{ fontSize: 14 }}>{s.total.low}–{s.total.high}</td>
              <td />
            </tr>
          )}
        </tbody>
      </table>
      {!s?.calibrated && (
        <p style={{ textAlign: 'center', fontSize: 14 }}>These scores are estimates. They become calibrated once your Official
          Practice Exam results are paired with sims taken close to them.</p>
      )}
      {v.sections.some((c) => c !== 'V') && (
        <div style={{ margin: '28px auto', maxWidth: 520, textAlign: 'center' }}>
          <p><b>Upload your working.</b> Scan this with your phone (same Wi-Fi) and photograph each page of your whiteboard or
            paper. Keep the question number visible, highlighted in orange at the top left, so each photo can be matched.</p>
          <PhotoQR runId={v.run_id} />
        </div>
      )}
      <p style={{ textAlign: 'center' }}><a href={`#/review/${v.run_id}`}>Review this run question by question</a></p>
    </div>
  )
}
