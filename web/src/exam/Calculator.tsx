import { useRef, useState } from 'react'

/** Basic four-function calculator laid out like the one in the Data Insights section:
 *  immediate execution, eight-digit display, memory keys, square root and percent. Draggable. */
type Op = '+' | '-' | '×' | '÷' | null

const DIGITS = 8

function show(n: number): string {
  if (!isFinite(n) || Math.abs(n) >= 10 ** DIGITS) return 'E'
  let s = Number(n.toPrecision(DIGITS)).toString()
  if (s.includes('e')) s = n.toFixed(DIGITS - 1)
  const [i, f = ''] = s.replace('-', '').split('.')
  const room = Math.max(0, DIGITS - i.length)
  const out = (n < 0 ? '-' : '') + i + (f && room ? '.' + f.slice(0, room) : '')
  return out.includes('.') ? out.replace(/0+$/, '').replace(/\.$/, '') : out
}

function apply(a: number, b: number, op: Op): number {
  switch (op) {
    case '+': return a + b
    case '-': return a - b
    case '×': return a * b
    case '÷': return b === 0 ? NaN : a / b
    default: return b
  }
}

export function Calculator({ onClose }: { onClose: () => void }) {
  const [disp, setDisp] = useState('0')
  const [acc, setAcc] = useState<number | null>(null)
  const [op, setOp] = useState<Op>(null)
  const [fresh, setFresh] = useState(true) // next digit starts a new number
  const [mem, setMem] = useState(0)
  const [mrcOnce, setMrcOnce] = useState(false)
  const [pos, setPos] = useState({ x: window.innerWidth - 250, y: 6 })
  const drag = useRef<{ dx: number; dy: number } | null>(null)

  const val = () => Number(disp === 'E' ? 0 : disp)
  const digit = (d: string) => {
    setMrcOnce(false)
    if (disp === 'E') return
    if (fresh) {
      setDisp(d === '.' ? '0.' : d)
      setFresh(false)
      return
    }
    if (d === '.' && disp.includes('.')) return
    if (disp.replace(/[-.]/g, '').length >= DIGITS) return
    setDisp(disp === '0' && d !== '.' ? d : disp + d)
  }
  const operator = (o: Op) => {
    setMrcOnce(false)
    const r = acc !== null && op && !fresh ? apply(acc, val(), op) : val()
    setAcc(r)
    setDisp(show(r))
    setOp(o)
    setFresh(true)
  }
  const equals = () => {
    setMrcOnce(false)
    if (acc === null || !op) return
    const r = apply(acc, val(), op)
    setDisp(show(r))
    setAcc(null)
    setOp(null)
    setFresh(true)
  }
  const percent = () => {
    const b = val()
    const r = acc !== null && op ? (op === '+' || op === '-' ? apply(acc, (acc * b) / 100, op) : apply(acc, b / 100, op)) : b / 100
    setDisp(show(r))
    setAcc(null)
    setOp(null)
    setFresh(true)
  }
  const clear = () => {
    if (!fresh && disp !== '0') {
      setDisp('0') // first press clears the entry
      setFresh(true)
      return
    }
    setDisp('0')
    setAcc(null)
    setOp(null)
    setFresh(true)
  }
  const key = (k: string) => {
    if (/^[0-9.]$/.test(k)) return digit(k)
    switch (k) {
      case '+': case '-': case '×': case '÷': return operator(k as Op)
      case '=': return equals()
      case '%': return percent()
      case '√': setDisp(show(Math.sqrt(val()))); setFresh(true); return
      case '+/-': setDisp(show(-val())); return
      case 'ON/C': return clear()
      case 'M+': setMem(mem + val()); setFresh(true); return
      case 'M-': setMem(mem - val()); setFresh(true); return
      case 'MRC':
        if (mrcOnce) { setMem(0); setMrcOnce(false); return }
        setDisp(show(mem)); setFresh(true); setMrcOnce(true); return
    }
  }

  const rows = [
    ['+/-', '√', '%', '÷'],
    ['MRC', 'M-', 'M+', '×'],
    ['7', '8', '9', '-'],
    ['4', '5', '6', '+'],
    ['1', '2', '3', '='],
    ['ON/C', '0', '.', ''],
  ]
  const kind = (k: string) => (/^[0-9.]$/.test(k) ? 'd' : ['÷', '×', '-', '+', '='].includes(k) ? 'o' : 'f')

  return (
    <div className="calc" style={{ left: pos.x, top: pos.y }}
      onKeyDown={(e) => {
        const m: Record<string, string> = { '*': '×', '/': '÷', Enter: '=', Escape: 'ON/C' }
        const k = m[e.key] ?? e.key
        if (/^[0-9.+\-=%]$/.test(k) || ['×', '÷', 'ON/C'].includes(k)) { key(k); e.preventDefault() }
      }} tabIndex={0}>
      <div className="calc-title"
        onPointerDown={(e) => { drag.current = { dx: e.clientX - pos.x, dy: e.clientY - pos.y }; (e.target as HTMLElement).setPointerCapture(e.pointerId) }}
        onPointerMove={(e) => { if (drag.current) setPos({ x: e.clientX - drag.current.dx, y: Math.max(0, e.clientY - drag.current.dy) }) }}
        onPointerUp={() => (drag.current = null)}>
        <span>Calculator</span>
        <button onClick={onClose} aria-label="Close calculator">×</button>
      </div>
      <div className="calc-body">
        <div className="calc-screen">{mem !== 0 && <span className="calc-m">M</span>}{disp}</div>
        <div className="calc-keys">
          {rows.flat().map((k, i) =>
            k === '' ? null : (
              <button key={i} className={'calc-k ' + kind(k) + (k === '=' ? ' tall' : '')} onClick={() => key(k)}>{k}</button>
            ),
          )}
        </div>
      </div>
    </div>
  )
}
