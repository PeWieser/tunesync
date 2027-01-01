import { useState } from 'react'
import { ChevronLeft, ChevronRight, Play } from 'lucide-react'
import type { Album } from './catalog'
import { Cover } from './Player'

type Props = { albums: Album[]; flow: boolean; open: (id: string) => void; play: (ids: string[]) => void }
export default function Gallery({ albums, flow, open, play }: Props) {
  const [active, setActive] = useState(0)
  if (!albums.length) return null
  if (!flow) return <div className="grid">{albums.map(a =>
    <button key={a.id} title={`${a.title} – ${a.artist}`} onClick={() => open(a.id)}>
      <Cover item={a} /><strong>{a.title}</strong><small>{a.artist}</small>
    </button>)}
  </div>
  const index = Math.min(active, albums.length - 1)
  const album = albums[index]
  const move = (by: number) => setActive(Math.max(0, Math.min(index + by, albums.length - 1)))
  return <section aria-label="Cover Flow" className="flow" tabIndex={0} onKeyDown={e => {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {e.preventDefault(); move(e.key === 'ArrowLeft' ? -1 : 1)}
  }}>
    <div className="stage">{albums.slice(Math.max(0,index - 5), index + 6).map((a, i) => {
      const delta = Math.max(0,index - 5) + i - index
      const sign = Math.sign(delta)
      return <button key={a.id} title={a.title} onClick={() => delta ? move(delta) : open(a.id)}
        style={{zIndex: 10 - Math.abs(delta), transform: `translateX(${sign * 70 + delta * 38}%) rotateY(${-sign * 58}deg) scale(${delta ? 0.8 : 1})`}}>
        <Cover item={a} />
      </button>
    })}</div>
    <button className="flow-title" onClick={() => open(album.id)}><strong>{album.title}</strong><small>{album.artist}</small></button>
    <div className="flow-control">
      <button title="Vorheriges Album" disabled={!index} onClick={() => move(-1)}><ChevronLeft /></button>
      <button title="Album abspielen" disabled={!album.ids.length} onClick={() => play(album.ids)}><Play fill="currentColor" /></button>
      <button title="Nächstes Album" disabled={index === albums.length - 1} onClick={() => move(1)}><ChevronRight /></button>
    </div>
    <input aria-label="Album auswählen" type="range" min="0" max={albums.length - 1} value={index} onChange={e => setActive(Number(e.target.value))} />
  </section>
}
