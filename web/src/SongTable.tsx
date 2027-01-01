import { ArrowDown, ArrowUp, AudioLines, Download, Heart, Play, Star } from 'lucide-react'
import { time, type Library, type Song } from './catalog'
import { Cover } from './Player'

export type Column = 'title' | 'artist' | 'album' | 'duration' | 'rating'
export type Sort = { key: Column; reverse: boolean }
const collator = new Intl.Collator('de', {numeric: true, sensitivity: 'base'})
export function sortSongs(songs: Song[], ratings: Library['ratings'], sort?: Sort) {
  if (!sort) return songs
  const {key, reverse} = sort
  return [...songs].sort((a,b) => {
    const result = key === 'rating' ? (ratings[a.id] || 0) - (ratings[b.id] || 0) :
      key === 'duration' ? a.duration - b.duration : collator.compare(a[key], b[key])
    return reverse ? -result : result
  })
}

type Props = {
  data: Library; songs: Song[]; active?: string; busy: boolean; podcast: boolean
  selected: string[]; setSelected: (ids: string[]) => void
  play: (index: number) => void; love: (id: string) => void
  run: (method: string, args: object) => void; edit: (method: string, args: object) => void
  sort?: Sort; setSort: (sort?: Sort) => void
}
export default function SongTable({data, songs, active, busy, podcast, selected, setSelected, play, love, run, edit, sort, setSort}: Props) {
  const likes = new Set(data.likes), chosen = new Set(selected), completed = new Set(data.completed)
  function head(key: Column, label: string) {
    const current = sort?.key === key
    const next = current && sort.reverse ? undefined : {key, reverse: current}
    return <th aria-sort={current ? sort.reverse ? 'descending' : 'ascending' : 'none'}>
      <button onClick={() => setSort(next)}>{label}{current && (sort.reverse ? <ArrowDown/> : <ArrowUp/>)}</button>
    </th>
  }
  return <div className="table-scroll">
    <table><thead><tr><th/>{head('title',podcast ? 'Folge' : 'Titel')}{head('artist',podcast ? 'Autor' : 'Interpret')}
      {head('album',podcast ? 'Sendung' : 'Album')}{podcast ? <th>Status</th> : head('rating','Bewertung')}{head('duration','Zeit')}<th/>
    </tr></thead>
    <tbody>{songs.map((s,i) => {
      const liked = likes.has(s.id), rating = data.ratings[s.id] || 0
      const episode = s.medium === 'podcast', done = completed.has(s.id)
      return <tr key={s.id} className={active === s.id ? 'current' : ''} onDoubleClick={e => {
        if (!(e.target as Element).closest('button,input')) play(i)
      }}>
        <td>{!episode && <input type="checkbox" aria-label={`${s.title} auswählen`} checked={chosen.has(s.id)}
          onChange={e => setSelected(e.target.checked ? [...selected,s.id] : selected.filter(id => id !== s.id))}/>}</td>
        <td><button className="song" title={`${s.title} abspielen`} onClick={e => {if (e.detail < 2) play(i)}}>
          <Cover item={s}/>{active === s.id ? <AudioLines/> : <Play/>}<strong>{s.title}</strong></button></td>
        <td title={s.artist}>{s.artist}</td><td title={s.album}>{s.album}</td>
        <td>{episode ? <div className="actions">
          <button title="Gespielt-Status ändern" onClick={() => edit('library.markPlayed',{ids:[s.id],played:!done})}>
            {done ? 'Gespielt' : data.positions[s.id] ? time(data.positions[s.id]) : 'Neu'}
          </button>
          {!s.local && <button title="Folge laden" disabled={busy} onClick={() => run('podcasts.download',{id:s.id})}><Download/></button>}
        </div> : <div className="stars">{[1,2,3,4,5].map(n => <button key={n} aria-label={`${n} Sterne`} aria-pressed={rating >= n}
          title={rating === n ? 'Bewertung entfernen' : `${n} Sterne`}
          onClick={() => edit('library.setRating',{id:s.id,rating:rating === n ? 0 : n})}><Star fill={rating >= n ? 'currentColor' : 'none'}/></button>)}</div>}</td>
        <td>{time(s.duration)}</td><td><button title="Favorit" aria-pressed={liked} onClick={() => love(s.id)}><Heart fill={liked ? 'currentColor' : 'none'}/></button></td>
      </tr>
    })}</tbody></table>
  </div>
}
