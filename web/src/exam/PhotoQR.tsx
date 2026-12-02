import QRCode from 'qrcode'
import { useEffect, useState } from 'react'

/** QR code for the phone upload page on this Mac's LAN address. */
export function PhotoQR({ runId, itemId }: { runId: number; itemId?: string }) {
  const [url, setUrl] = useState<string | null>(null)
  const [img, setImg] = useState<string | null>(null)
  useEffect(() => {
    fetch('/api/lan')
      .then((r) => r.json())
      .then(async (l: { ip: string; port: number }) => {
        const port = window.location.port === '5173' ? l.port : Number(window.location.port || l.port)
        const u = `http://${l.ip}:${port}/phone?run=${runId}${itemId ? `&item=${itemId}` : ''}`
        setUrl(u)
        setImg(await QRCode.toDataURL(u, { margin: 1, width: 220 }))
      })
  }, [runId, itemId])
  if (!img) return null
  return (
    <div style={{ textAlign: 'center' }}>
      <img src={img} width={220} height={220} alt="QR code for the photo upload page" />
      <div style={{ fontSize: 12, color: '#555', marginTop: 4 }}>{url}</div>
    </div>
  )
}
