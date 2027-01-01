import { useEffect, useMemo, useState } from 'react'
import { Heart, ListMusic, Mic2, Music2, Pause, Play, Repeat, Repeat1, Shuffle, SkipBack, SkipForward, Volume2, VolumeX, X } from 'lucide-react'
import { call, on } from './backend'
import type { Album, Library, Song } from './catalog'
import { time } from './catalog'

export function Cover({ item }: { item?: Song | Album }) {
  const [failed, setFailed] = useState('')
  return item?.cover && item.cover !== failed
    ? <img className="cover" src={item.cover} alt="" loading="lazy" onError={() => setFailed(item.cover)} />
    : <span className="cover missing"><Music2 /></span>
}

export type Queue = { ids: string[]; index: number; revision: number }
type PlayerProps = {
  data: Library
  queue: Queue
  select: (ids: string[], index: number) => void
  error: (err: unknown) => void
  reload: () => void
  love: (id: string) => void
  start?: () => void
}

export default function Player({ data, queue, select, error, reload, love, start }: PlayerProps) {
  const [playing, setPlaying] = useState(false)
  const [position, setPosition] = useState(0)
  const [length, setLength] = useState(0)
  const [volume, setVolume] = useState(data.prefs.volume ?? 0.8)
  const [muted, setMuted] = useState(false)
  const [repeat, setRepeat] = useState(0)
  const [shuffle, setShuffle] = useState(false)
  const [ended, setEnded] = useState(false)
  const [remaining, setRemaining] = useState(false)
  const {ids, index, revision} = queue
  const id = ids[index]
  const byId = useMemo(() => new Map(data.songs.map(t => [t.id, t])), [data.songs])
  const track = byId.get(id)
  const duration = length || track?.duration || 0
  const liked = data.likes.includes(id)

  function step(delta: number, auto = false) {
    if (!ids.length) return
    if (auto && repeat === 2) return select(ids, index)
    if (shuffle && delta > 0 && ids.length > 1) {
      const next = (index + 1 + Math.floor(Math.random() * (ids.length - 1))) % ids.length
      return select(ids, next)
    }
    const next = index + delta
    if (auto && next >= ids.length && !repeat) {
      setPlaying(false)
      setEnded(true)
      setPosition(0)
      return
    }
    select(ids, (next + ids.length) % ids.length)
  }
  function toggle() {
    if (!id) return start?.()
    if (ended) select(ids, index)
    else void call(playing ? 'player.pause' : 'player.resume').catch(error)
  }
  useEffect(() => {
    const clean = [
      on<{id:string; time:number}>('player.position', p => { if (p.id === id) setPosition(p.time) }),
      on<{id:string; duration:number}>('player.duration', p => { if (p.id === id) setLength(p.duration) }),
      on<{id:string; state:string}>('player.state', p => { if (p.id === id) setPlaying(p.state === 'playing') }),
      on<{id:string; message:string}>('player.error', p => {
        if (p.id === id) { setPlaying(false); setEnded(true); error(p.message) }
      }),
      on<{id:string}>('player.ended', p => { if (p.id === id) { reload(); step(1, true) } }),
    ]
    const key = (e: KeyboardEvent) => {
      if ((e.target as Element).closest('input,select,textarea,button,dialog,summary')) return
      if (e.code === 'Space') { e.preventDefault(); toggle() }
      if (e.ctrlKey && e.code === 'ArrowRight') step(1)
      if (e.ctrlKey && e.code === 'ArrowLeft') step(-1)
    }
    window.addEventListener('keydown', key)
    return () => { clean.forEach(fn => fn()); window.removeEventListener('keydown', key) }
  })
  useEffect(() => {
    void call('player.volume', { value: volume, muted }).catch(error)
  }, [volume, muted])
  useEffect(() => {
    if (!id) return
    const start = track?.medium === 'music' ? 0 : data.positions[id] || 0
    setPosition(start); setLength(0); setEnded(false); setPlaying(false)
    void call('player.play', { id, start }).catch(err => { setEnded(true); error(err) })
  }, [revision])

  return <section className="player" aria-label="Wiedergabesteuerung">
    <div className="playing-info">
      <Cover item={track}/>
      <div className="metadata">
        <strong title={track?.title}>{track?.title || 'Keine Wiedergabe'}</strong>
        {track && <small>{[track.artist, track.album].filter(Boolean).join(' · ')}</small>}
      </div>
      {track && <button title="Favorit" aria-pressed={liked} onClick={() => love(id)}><Heart fill={liked ? 'currentColor' : 'none'} /></button>}
    </div>
    <div className="player-middle">
      <div className="transport">
        <button title="Zufallswiedergabe" aria-pressed={shuffle} onClick={() => setShuffle(!shuffle)}><Shuffle /></button>
        <button title="Vorheriger Titel" disabled={!id} onClick={() => step(-1)}><SkipBack fill="currentColor" /></button>
        <button className="play" title={playing ? 'Pause' : 'Wiedergabe'} disabled={!id && !start} onClick={toggle}>
          {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
        </button>
        <button title="Nächster Titel" disabled={!id} onClick={() => step(1)}><SkipForward fill="currentColor" /></button>
        <button title={['Wiederholung aus', 'Alle wiederholen', 'Titel wiederholen'][repeat]} aria-pressed={!!repeat}
          onClick={() => setRepeat((repeat + 1) % 3)}>{repeat === 2 ? <Repeat1 /> : <Repeat />}</button>
      </div>
      <div className="progress"><span>{time(position)}</span>
        <input aria-label="Wiedergabeposition" type="range" min="0" max={duration} step="0.1" disabled={!duration || ended}
          value={Math.min(position, duration)} onChange={e => {
            const value = Number(e.target.value); setPosition(value); void call('player.seek', {time: value}).catch(error)
          }} />
        <button title={remaining ? 'Gesamtdauer anzeigen' : 'Restzeit anzeigen'} onClick={() => setRemaining(!remaining)}>
          {remaining ? '−' + time(duration - position) : time(duration)}
        </button>
      </div>
    </div>
    <div className="volume">
      <button popoverTarget="lyrics" title="Songtext" disabled={!track?.lyrics?.trim()}><Mic2 /></button>
      <button popoverTarget="queue" title="Warteschlange"><ListMusic /></button>
      <span className="divider" />
      <button title={muted ? 'Ton einschalten' : 'Stummschalten'} onClick={() => setMuted(!muted)}>{muted || !volume ? <VolumeX /> : <Volume2 />}</button>
      <input aria-label="Lautstärke" type="range" min="0" max="1" step="0.01" value={muted ? 0 : volume}
        onChange={e => {
          const value = Number(e.target.value)
          setMuted(false); setVolume(value)
          void call('prefs.save', {prefs: {...data.prefs, volume: value}}).catch(error)
        }} />
    </div>
    <section popover="auto" className="player-panel" id="lyrics" aria-label="Songtext">
      <h3>Songtext<button title="Schließen" popoverTarget="lyrics"><X /></button></h3>
      <p>{track?.lyrics?.trim() || 'Kein Songtext vorhanden.'}</p>
    </section>
    <section popover="auto" className="player-panel" id="queue" aria-label="Warteschlange">
      <h3>Warteschlange<button title="Schließen" popoverTarget="queue"><X /></button></h3>
      {!ids.length && <p>Die Warteschlange ist leer.</p>}
      {ids.map((key, i) => {
        const song = byId.get(key)
        return song && <button className="queue-item" key={i} aria-current={index === i} onClick={() => select(ids, i)}>
          <Cover item={song}/><div className="metadata"><strong>{song.title}</strong><small>{song.artist}</small></div>
          <small>{time(song.duration)}</small>
        </button>
      })}
    </section>
  </section>
}
