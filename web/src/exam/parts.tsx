import { useEffect, useState, type ReactNode } from 'react'
import { ICONS, WHITEBOARD } from './iconData'

export function Icon({ name, title }: { name: keyof typeof ICONS | string; title?: string }) {
  return (
    <svg className="ex-ico" viewBox="0 0 16 16" aria-hidden={title ? undefined : true} role={title ? 'img' : undefined}
      dangerouslySetInnerHTML={{ __html: (title ? `<title>${title}</title>` : '') + (ICONS[name] ?? '') }} />
  )
}

export function WhiteboardIcon() {
  return (
    <svg className="ex-ico" viewBox="-2 0 366 366" aria-hidden>
      <path d={WHITEBOARD} />
    </svg>
  )
}

/** Underline the access-key letter, as the exam's buttons do. */
export function Label({ text, k }: { text: string; k?: string }) {
  const key = k ?? text[0]
  const i = text.indexOf(key)
  if (i < 0) return <span>{text}</span>
  return (
    <span>
      {text.slice(0, i)}
      <u>{text[i]}</u>
      {text.slice(i + 1)}
    </span>
  )
}

export function fmtClock(ms: number) {
  const s = Math.max(0, Math.ceil(ms / 1000))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  return [h, m, sec].map((x) => String(x).padStart(2, '0')).join(':')
}

/** Counts down to `deadline` (server clock), correcting for the offset between the two clocks. */
/** Time left to deadline, ticking. While frozen (paused) it shows frozenLeft, the server's figure, and does not move. */
export function useCountdown(deadline: number | undefined, serverNow: number, frozen: boolean, frozenLeft?: number) {
  const [offset] = useState(() => serverNow - Date.now())
  const [, tick] = useState(0)
  useEffect(() => {
    if (frozen) return
    const t = setInterval(() => tick((x) => x + 1), 250)
    return () => clearInterval(t)
  }, [frozen])
  if (frozen && frozenLeft !== undefined) return frozenLeft
  if (!deadline) return 0
  return Math.max(0, deadline - (Date.now() + offset))
}

export function Header(props: {
  timeLeft?: number
  position?: number
  total?: number
  bookmarked?: boolean
  onBookmark?: () => void
  editsLeft?: number
  sub: ReactNode
  tools?: ReactNode
}) {
  const [hideTime, setHideTime] = useState(false)
  return (
    <header className="ex-head">
      <div className="ex-title">
        <span>GMAT™ Trainer</span>
        <span className="ex-dash"> - </span>
        <span className="ex-candidate">Mustafa</span>
      </div>
      {props.timeLeft !== undefined && (
        <div className={'ex-timer' + (hideTime ? ' hidden' : '')}>
          <button title={hideTime ? 'Show time' : 'Hide time'} onClick={() => setHideTime((h) => !h)}>
            <Icon name="clock" />
          </button>
          <span className="ex-time">Time Remaining: {fmtClock(props.timeLeft)}</span>
        </div>
      )}
      <div className="ex-info">
        {props.editsLeft !== undefined && <span className="ex-edits">Remaining Answer Edits: {props.editsLeft}</span>}
        {props.onBookmark && (
          <button className="ex-mark" onClick={props.onBookmark} title={props.bookmarked ? 'Remove bookmark' : 'Bookmark'}>
            <Icon name={props.bookmarked ? 'bookmarkFill' : 'bookmark'} />
          </button>
        )}
        {props.position !== undefined && (
          <span>
            {props.total ? `${props.position} of ${props.total}` : `Question ${props.position}`}
          </span>
        )}
      </div>
      <div className="ex-sub">
        <div className="ex-sub-name">{props.sub}</div>
        {props.tools}
      </div>
    </header>
  )
}

export type FootButton = {
  label: string
  k?: string
  icon?: string
  iconAfter?: boolean
  onClick: () => void
  disabled?: boolean
}

export function Footer({ left = [], right = [] }: { left?: FootButton[]; right?: FootButton[] }) {
  const btn = (b: FootButton) => (
    <button key={b.label} className="ex-btn" onClick={b.onClick} disabled={b.disabled}>
      {b.icon && !b.iconAfter && <Icon name={b.icon} />}
      <Label text={b.label} k={b.k} />
      {b.icon && b.iconAfter && <Icon name={b.icon} />}
    </button>
  )
  return (
    <footer className="ex-foot">
      <div className="ex-foot-left">{left.map(btn)}</div>
      <div className="ex-foot-right">{right.map(btn)}</div>
    </footer>
  )
}

export function Modal(props: {
  title: string
  children: ReactNode
  buttons: { label: string; onClick: () => void }[]
  onClose?: () => void
}) {
  return (
    <div className="ex-modal-back">
      <div className="ex-modal" role="dialog" aria-label={props.title}>
        <div className="ex-modal-title">
          <span>{props.title}</span>
          {props.onClose && (
            <button style={{ background: 'none', border: 0, cursor: 'pointer', display: 'flex' }} onClick={props.onClose} aria-label="Close">
              <svg className="ex-ico" viewBox="0 0 16 16" style={{ fill: '#fff' }} dangerouslySetInnerHTML={{ __html: ICONS.close }} />
            </button>
          )}
        </div>
        <div className="ex-modal-body">
          <Icon name="info" />
          <div>{props.children}</div>
        </div>
        <div className="ex-modal-btns">
          {props.buttons.map((b) => (
            <button key={b.label} onClick={b.onClick} autoFocus={b.label === 'Yes'}>
              <Label text={b.label} />
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}

export function Html({ html, className }: { html?: string | null; className?: string }) {
  return <div className={className} dangerouslySetInnerHTML={{ __html: html ?? '' }} />
}
