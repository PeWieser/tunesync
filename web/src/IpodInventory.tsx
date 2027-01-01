import { useState } from 'react'
import { ChevronLeft, ChevronRight, Search, X } from 'lucide-react'
import { time } from './catalog'
import type { Inventory } from './ipodExport'
import './inventory.css'

const kinds = new Map(Object.entries({
  music: 'Musik', movie: 'Film', podcast: 'Podcast', audiobook: 'Hörbuch', musicvideo: 'Musikvideo',
  tvshow: 'TV-Sendung', ringtone: 'Klingelton', voice_memo: 'Sprachmemo', video_podcast: 'Videopodcast',
  epub: 'E-Book', pdf: 'PDF', music_tvshow: 'Musiksendung',
}))
const pageSize = 100

export default function IpodInventory({inventory, close}: {inventory: Inventory; close: () => void}) {
  const [list, setList] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const source = inventory.playlists.find(p => p.id === list)?.members ?? inventory.tracks
  const needle = query.trim().toLocaleLowerCase('de')
  const tracks = needle ? source.filter(t => `${t.title} ${t.artist} ${t.album}`.toLocaleLowerCase('de').includes(needle)) : source
  const offset = page * pageSize
  return <section className="inventory">
    <div className="actions"><h3>Lokaler iPod-Export</h3>
      <button className="standard" onClick={close}><X/>Export schließen</button>
    </div>
    <p>Nur Ansicht · {inventory.tracks.length} Titel · {inventory.playlists.length} Playlists</p>
    <p>Diese Momentaufnahme ist keinem verbundenen Gerät zugeordnet. „Nicht gefunden“ bezieht sich auf den Exportzeitpunkt, nicht auf den heutigen Dateibestand.</p>
    <div className="actions">
      <select aria-label="Playlist im Export" value={list} onChange={e => {setList(e.target.value); setPage(0)}}>
        <option value="">Alle Titel</option>
        {inventory.playlists.map(p => <option key={p.id} value={p.id}>{p.name} ({p.members.length}){p.smart ? ' · Intelligent' : ''}</option>)}
      </select>
      <label className="search"><Search/><input type="search" placeholder="Im Export suchen" aria-label="Im Export suchen" value={query}
        onChange={e => {setQuery(e.target.value); setPage(0)}}/></label>
    </div>
    {!tracks.length ? <p role="status">{needle ? 'Keine Treffer' : 'Keine Titel in dieser Auswahl'}</p> : <>
      {tracks.length > pageSize && <div className="actions">
        <button disabled={!page} title="Vorherige Seite" onClick={() => setPage(page-1)}><ChevronLeft/></button>
        <small>{offset + 1}–{Math.min(offset + pageSize, tracks.length)} von {tracks.length}</small>
        <button disabled={offset + pageSize >= tracks.length} title="Nächste Seite" onClick={() => setPage(page+1)}><ChevronRight/></button>
      </div>}
      <ul>{tracks.slice(offset, offset + pageSize).map((t, i) => <li key={`${t.dbid}:${i}`}>
        <div className="metadata"><strong>{t.title || 'Ohne Titel'}</strong><small>{[t.artist,t.album].filter(Boolean).join(' · ')}</small></div>
        <small>{kinds.get(t.kind) || 'Sonstiges'}</small><small>{time(t.duration)}</small>
        <small>{t.found ? 'Gefunden' : 'Nicht gefunden'}</small>
      </li>)}</ul>
    </>}
  </section>
}
