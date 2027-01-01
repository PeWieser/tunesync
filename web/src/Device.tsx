import { useEffect, useRef, useState } from 'react'
import { Archive, FileJson, HardDrive, RefreshCw, RotateCcw, Smartphone } from 'lucide-react'
import { on } from './backend'
import type { Device, Preview } from './catalog'
import { exportLimit, parseExport, type Inventory } from './ipodExport'
import IpodInventory from './IpodInventory'

type Props = { devices: Device[]; busy: boolean; run: (method: string, args?: object) => void }
export default function DevicePage({devices, busy, run}: Props) {
  const [selected, setSelected] = useState('')
  const [preview, setPreview] = useState<Preview>()
  const [inventory, setInventory] = useState<Inventory>()
  const [reading, setReading] = useState(false)
  const [failure, setFailure] = useState('')
  const picker = useRef<HTMLInputElement>(null)
  const device = devices.find(item => item.udid === selected) || devices[0]
  const udid = device?.udid
  useEffect(() => {
    setPreview(undefined)
    return on<{job:string; result:Preview; error:string}>('job.finished', ({job, result, error}) => {
      if (job === 'preview' && !error) setPreview(result)
    })
  }, [udid, devices])
  async function openExport(file: File) {
    setFailure(''); setPreview(undefined); setReading(true)
    try {
      if (file.size > exportLimit) throw new Error('Der Export darf höchstens 32 MiB groß sein.')
      setInventory(parseExport(await file.text()))
    } catch (err) {
      setFailure(err instanceof Error ? err.message : 'Die Datei konnte nicht gelesen werden.')
    } finally { setReading(false) }
  }
  if (inventory) return <section className="devices"><IpodInventory inventory={inventory} close={() => setInventory(undefined)}/></section>
  const gb = (bytes:number) => (bytes / 1e9).toLocaleString('de-DE', {maximumFractionDigits: 1}) + ' GB'
  return <section className="devices">
    <div className="actions">
      <button className="standard" disabled={busy || reading} onClick={() => run('devices.refresh')}><RefreshCw />Erneut suchen</button>
      <button className="standard" disabled={busy || reading} onClick={() => picker.current?.click()}>
        <FileJson/>{reading ? 'Wird gelesen …' : 'iPod-Export öffnen …'}
      </button>
      <input hidden ref={picker} type="file" accept=".json,application/json" onChange={e => {
        const file = e.target.files?.[0]
        e.target.value = ''
        if (file) void openExport(file)
      }}/>
      {devices.length > 1 && <select disabled={busy || reading} aria-label="Gerät" value={udid} onChange={e => setSelected(e.target.value)}>
        {devices.map(d => <option key={d.udid} value={d.udid}>{d.name} (…{d.udid.slice(-6)})</option>)}
      </select>}
    </div>
    {failure && <p role="alert" className="inventory-error">{failure}</p>}
    {!device ? <div className="empty"><Smartphone /><h2>Kein Gerät verbunden</h2><p>Schließe dein Gerät per USB an, entsperre es und wähle „Erneut suchen“.</p></div> : <>
      <h2>{device.name}</h2>
      <p>{device.model} · {device.version || 'Version unbekannt'} · {device.paired ? 'Verbunden' : 'Nicht gekoppelt'}{device.battery >= 0 && ` · ${device.battery} % Akku`}</p>
      {device.free !== null && device.total > 0 && <><progress value={device.total-device.free} max={device.total} /><p>{gb(device.free)} von {gb(device.total)} frei</p></>}
      <h3>Lokale Sicherung</h3>
      {device.backupBlocked ? <p>{device.backupBlocked}</p> : <div className="actions">
        <button disabled={busy || reading} className="standard" onClick={() => run('devices.backup',{udid})}><Archive />Backup erstellen …</button>
        <button disabled={busy || reading} className="standard" onClick={() => run('devices.restore',{udid})}><RotateCcw />Backup wiederherstellen …</button>
      </div>}
      <h3>Abgleich</h3>
      {device.paired && ['ios_modern','ipod_classic'].includes(device.deviceClass) ? <>
        <p>Vergleicht deine lokale Auswahl mit dem letzten Übertragungsprotokoll, nicht mit den Dateien auf dem Gerät. Es wird nichts übertragen oder gelöscht.</p>
        <button disabled={busy || reading} className="standard" onClick={() => run('devices.preview',{udid})}><HardDrive />Auswahl vergleichen</button>
        {preview && <div className="comparison">
          <p>Ziel: {preview.target} · {preview.retained} weiterhin ausgewählt</p>
          {([['Neu ausgewählt', preview.added], ['Nicht mehr ausgewählt',preview.removed], ['Lokal fehlend',preview.missing], ['Playlists',preview.playlists]] as const).map(([name, values]) =>
            <details key={name}><summary>{name} ({values.length})</summary>{values.map((value,i) => <p key={i}>{value}</p>)}</details>)}
        </div>}
      </> : <p>Für dieses Gerät ist der Abgleich nicht freigegeben.</p>}
    </>}
  </section>
}
