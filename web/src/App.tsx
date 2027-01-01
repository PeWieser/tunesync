import { useEffect, useMemo, useRef, useState } from 'react'
import { Album, ArrowLeft, AudioLines, ChevronDown, Disc3, Download, FolderOpen, GalleryHorizontal, Heart, History, List, ListMusic, ListPlus, LoaderCircle, Moon, Music2, Play, Plus, Podcast, RefreshCw, Search, Smartphone, Star, Sun, X } from 'lucide-react'
import { call, on } from './backend'
import { media, time, type Device, type Library, type Medium, type Playlist, type Song } from './catalog'
import Player, { Cover, type Queue } from './Player'
import DevicePage from './Device'
import Gallery from './Gallery'

const views = [
  ['songs', 'Titel', ListMusic], ['albums', 'Alben', Album], ['flow', 'Cover Flow', GalleryHorizontal],
  ['likes', 'Favoriten', Heart], ['recent', 'Zuletzt gehört', History], ['devices', 'Geräte', Smartphone],
] as const
const jobs: Record<string, string> = {
  scan: 'Geräte werden gesucht', preview: 'Auswahl wird verglichen', backup: 'Backup wird erstellt',
  restore: 'Wiederherstellung', import: 'Medien werden eingelesen', subscribe: 'Feed wird geladen',
  refresh: 'Podcasts werden aktualisiert', download: 'Folge wird geladen',
}
type Job = {job:string; result:unknown; error:string}

export default function App() {
  const [data, setData] = useState<Library>()
  const [devices, setDevices] = useState<Device[]>([])
  const [busy, setBusy] = useState('')
  const [failure, setFailure] = useState('')
  const [notice, setNotice] = useState('')
  const [kind, setKind] = useState<Medium>('music')
  const [page, setPage] = useState('songs')
  const [query, setQuery] = useState('')
  const [albumId, setAlbum] = useState('')
  const [queue, setQueue] = useState<Queue>({ids: [], index: 0, revision: 0})
  const [dialog, setDialog] = useState<'feed' | 'playlist' | 'add'>()
  const [selected, setSelected] = useState<string[]>([])
  const [theme, setTheme] = useState('auto')
  const search = useRef<HTMLInputElement>(null)
  const modal = useRef<HTMLDialogElement>(null)
  const generation = useRef(0)
  const error = (err:unknown) => setFailure(err instanceof Error ? err.message : String(err))
  async function reload() {
    const current = ++generation.current
    const snapshot = await call<Library>('library.snapshot')
    if (generation.current === current) setData(snapshot)
    return snapshot
  }
  function update() { void reload().catch(error) }
  function run(method:string, args?:object) {
    setFailure(''); setNotice('')
    void call(method, args).catch(error)
  }
  async function edit(method:string, args:object) {
    try { await call(method, args); await reload() } catch (err) { error(err) }
  }
  function navigate(next:string, medium=kind) {
    setPage(next); setKind(medium); setQuery(''); setAlbum(''); setSelected([])
  }
  function select(ids:string[], index=0) {
    if (ids[index]) setQueue(q => ({ids, index, revision: q.revision + 1}))
  }
  function love(id:string) {
    void edit('library.setLoved',{ids:[id], loved:!data?.likes.includes(id)})
  }
  useEffect(() => {
    const dispose = [
      on('library.changed', update),
      on<{job:string}>('job.started', e => setBusy(e.job)),
      on<Job>('job.finished', ({ job, result, error:reason }) => {
        setBusy('')
        if (reason) {error(reason); return}
        if (job === 'scan') setDevices(result as Device[])
        if (job === 'import') setNotice(`${result} Medien eingelesen`)
        if (job === 'subscribe') setNotice(`„${result}“ abonniert`)
        if (job === 'refresh') setNotice(`${result} neue Folgen`)
        if (job === 'backup') setNotice(`Backup erstellt: ${result}`)
        if (job === 'restore') setNotice(result ? 'Wiederherstellung abgeschlossen' : 'Wiederherstellung abgebrochen')
        if (job === 'download') setNotice('Folge geladen')
      }),
    ]
    void reload().then(s => {setTheme(s.prefs.theme || 'auto'); run('devices.refresh')}).catch(error)
    const shortcut = (event:KeyboardEvent) => {
      if (modal.current?.open || !event.ctrlKey) return
      if (event.key === 'f') {event.preventDefault(); search.current?.focus()}
      if (event.key === 'o') {event.preventDefault(); run('library.import')}
      if (event.key === 'n') {event.preventDefault(); setDialog('playlist')}
    }
    window.addEventListener('keydown', shortcut)
    return () => {dispose.forEach(fn => fn()); window.removeEventListener('keydown', shortcut)}
  }, [])
  useEffect(() => { if (dialog) modal.current?.showModal(); else modal.current?.close() },[dialog])
  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 5500)
    return () => window.clearTimeout(timer)
  },[notice])
  const byId = useMemo(() => new Map(data?.songs.map(s => [s.id,s])),[data])
  if (!data) return <div className="empty startup"><Music2 /><h2>TuneSync</h2><p role="status">{failure || 'Mediathek wird geöffnet …'}</p></div>

  const active = queue.ids[queue.index]
  const playlist = data.playlists.find(p => p.id === page)
  const album = data.albums.find(a => a.id === albumId)
  const devicesPage = page === 'devices'
  const gallery = !album && (page === 'albums' || page === 'flow')
  const needle = query.trim().toLocaleLowerCase('de')
  const matches = (text:string) => text.toLocaleLowerCase('de').includes(needle)
  const ordered = album?.ids || playlist?.ids || (page === 'recent' ? data.history : page === 'likes' ? data.likes : null)
  const base = ordered ? ordered.map(id => byId.get(id)).filter((s): s is Song => !!s) : data.songs
  const songs = base.filter(s => (playlist || s.medium === kind) && matches(`${s.title} ${s.artist} ${s.album} ${s.genre}`))
  const ids = songs.map(s => s.id)
  const albumIds = new Set(songs.map(s => s.albumId))
  const albums = data.albums.filter(a => a.medium === kind && (albumIds.has(a.id) || matches(`${a.title} ${a.artist}`)))
  const title = album?.title || playlist?.title || (page === 'songs' && kind !== 'music' ? media[kind] : views.find(v => v[0] === page)?.[1])
  const noResults = gallery ? !albums.length : !songs.length
  const podcast = kind === 'podcast' && !playlist
  const canEdit = playlist && !playlist.smart
  const count = gallery ? `${albums.length} ${podcast ? 'Podcasts' : 'Alben'}` : `${songs.length} ${podcast ? 'Folgen' : 'Titel'}`
  const fileButton = <button className="primary" disabled={!!busy} onClick={() => run('library.import')}><Plus />Dateien hinzufügen</button>
  const feedButton = <button className="primary" disabled={!!busy} onClick={() => setDialog('feed')}><Podcast />Podcast abonnieren</button>
  function openAlbum(id:string) {setAlbum(id); setQuery(''); setSelected([])}
  async function saveList(list: Partial<Playlist>) {
    try {
      const saved = await call<Playlist>('playlists.save', {list})
      await reload(); setDialog(undefined); navigate(saved.id); setNotice('Playlist gespeichert')
    } catch (err) {setDialog(undefined); error(err)}
  }
  function submit(form:HTMLFormElement) {
    const values = new FormData(form)
    const title = String(values.get('title') || '').trim()
    if (dialog === 'feed') {setDialog(undefined); run('podcasts.subscribe',{url:title}); return}
    const list = data?.playlists.find(p => p.id === values.get('list'))
    const chosen = selected.filter(id => id.startsWith('t:'))
    if (list) void saveList({...list, ids:[...list.ids, ...chosen]})
    else void saveList({title, ids:chosen})
  }
  function switchTheme() {
    const dark = theme === 'dark' || (theme === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches)
    const next = dark ? 'light' : 'dark'
    setTheme(next)
    void call<Library>('library.snapshot').then(s => edit('prefs.save',{prefs:{...s.prefs,theme:next}})).catch(error)
  }
  return <div className="app" data-theme={theme}>
    <Player {...{data,queue,select,error,love}} reload={update} />
    <div className="tools">
      <label className="medium"><Music2 /><select aria-label="Medienart" value={kind} onChange={e => navigate('songs',e.target.value as Medium)}>
        {Object.entries(media).map(([key,text]) => <option key={key} value={key}>{text}</option>)}
      </select><ChevronDown /></label>
      <span className="crumb">{devicesPage ? 'Geräte' : playlist ? 'Playlists' : 'Mediathek'}</span>
      <div className="spacer" />
      <button title="Helles oder dunkles Erscheinungsbild" onClick={switchTheme}>{theme === 'dark' ? <Sun/> : <Moon/>}</button>
      {!devicesPage && <label className="search"><Search/><input ref={search} type="search" placeholder="Suchen" aria-label="Ansicht durchsuchen" value={query}
        onChange={e => {setQuery(e.target.value); setSelected([])}} /></label>}
    </div>
    <div className="work">
      <aside>
        <h4>Mediathek</h4>
        {views.map(([id,label,Icon]) => <button key={id} aria-current={page === id ? 'page' : undefined} onClick={() => navigate(id)}>
          <Icon/>{podcast && id === 'albums' ? 'Sendungen' : podcast && id === 'songs' ? 'Folgen' : label}
          {id === 'devices' && devices.length > 0 && <b>{devices.length}</b>}
        </button>)}
        <h4>Playlists<button title="Neue Playlist" onClick={() => setDialog('playlist')}><Plus/></button></h4>
        {data.playlists.map(p => <button key={p.id} title={p.title} aria-current={page === p.id ? 'page' : undefined} onClick={() => navigate(p.id)}>
          {p.smart ? <Disc3/> : <List/>}<span>{p.folder ? `${p.folder} / ` : ''}{p.title}</span></button>)}
        {!data.playlists.length && <button className="muted" onClick={() => setDialog('playlist')}><ListPlus />Neue Playlist</button>}
      </aside>
      <main>
        <div className="heading">
          {album && <button title="Zurück" onClick={() => openAlbum('')}><ArrowLeft /></button>}
          <h1>{title}</h1>
          {!devicesPage && !noResults && <span>{count}</span>}
          <div className="spacer"/>
          {!devicesPage && <div className="actions">
            {selected.length > 0 && <>
              <button className="standard" onClick={() => setDialog('add')}><ListPlus/>{selected.length} hinzufügen …</button>
              {canEdit && <button className="standard" onClick={() => void saveList({...playlist,ids:playlist.ids.filter(id => !selected.includes(id))})}>Aus Liste nehmen</button>}
            </>}
            {!selected.length && !noResults && <>
              {podcast ? <button disabled={!!busy} title="Feeds aktualisieren" onClick={() => run('podcasts.refresh')}><RefreshCw/></button> :
              <button title="Ordner hinzufügen" disabled={!!busy} onClick={() => run('library.import',{folder:true})}><FolderOpen/></button>}
              {podcast ? feedButton : fileButton}
            </>}
          </div>}
        </div>
        {devicesPage ? <DevicePage devices={devices} busy={!!busy} run={run}/> : noResults ?
          <section className="empty">
            {needle ? <Search/> : podcast ? <Podcast/> : page === 'likes' ? <Heart/> : <Music2/>}
            <h2>{needle ? 'Keine Treffer' : playlist ? 'Noch keine Titel in dieser Playlist' : page === 'likes' ? 'Noch keine Favoriten' : page === 'recent' ? 'Noch nichts abgespielt' : podcast ? 'Noch keine Folgen' : 'Deine Mediathek beginnt hier'}</h2>
            {needle ? <button className="standard" onClick={() => setQuery('')}>Suche löschen</button> : playlist ?
              <><p>Wähle Titel in der Mediathek aus und füge sie deiner Playlist hinzu.</p><button className="standard" onClick={() => navigate('songs')}>Zur Mediathek</button></> :
              page === 'likes' || page === 'recent' ? <button className="standard" onClick={() => navigate('songs')}>Titel anzeigen</button> : podcast ?
              <><p>Abonniere einen Podcast über seine Feed-Adresse.</p>{feedButton}<button className="standard" disabled={!!busy} onClick={() => run('podcasts.refresh')}>Feeds aktualisieren</button></> :
              <><p>Füge Dateien oder einen Ordner hinzu. Deine Originale bleiben an ihrem Speicherort.</p><div className="actions">{fileButton}<button className="standard" disabled={!!busy} onClick={() => run('library.import',{folder:true})}><FolderOpen/>Ordner auswählen</button></div></>}
          </section> : gallery ?
          <Gallery albums={albums} flow={page === 'flow'} open={openAlbum} play={ids => select(ids)}/> :
          <div className="table-scroll" key={page + albumId}>
            <table><thead><tr><th/><th>Titel</th><th>Interpret</th><th>Album</th><th>Bewertung</th><th>Zeit</th><th/></tr></thead>
              <tbody>{songs.map((s,i) => {
                const liked = data.likes.includes(s.id)
                const rating = data.ratings[s.id] || 0
                const episode = s.medium === 'podcast'
                const done = data.completed.includes(s.id)
                return <tr key={s.id} className={active === s.id ? 'current' : ''} onDoubleClick={() => select(ids,i)}>
                  <td>{!episode && <input type="checkbox" aria-label={`${s.title} auswählen`} checked={selected.includes(s.id)} onChange={e => setSelected(e.target.checked ? [...selected,s.id] : selected.filter(id => id !== s.id))}/>}</td>
                  <td><button className="song" title={`${s.title} abspielen`} onClick={() => select(ids,i)}>
                    <Cover item={s}/>{active === s.id ? <AudioLines/> : <Play/>}<strong>{s.title}</strong></button></td>
                  <td title={s.artist}>{s.artist}</td><td title={s.album}>{s.album}</td>
                  <td>{episode ? <div className="actions">
                    <button title="Gespielt-Status ändern" onClick={() => void edit('library.markPlayed',{ids:[s.id],played:!done})}>{done ? 'Gespielt' : data.positions[s.id] ? time(data.positions[s.id]) : 'Neu'}</button>
                    {!s.local && <button title="Folge laden" disabled={!!busy} onClick={() => run('podcasts.download',{id:s.id})}><Download/></button>}</div> :
                    <div className="stars">{[1,2,3,4,5].map(n => <button key={n} aria-label={`${n} Sterne`} aria-pressed={rating >= n} title={rating === n ? 'Bewertung entfernen' : `${n} Sterne`}
                      onClick={() => void edit('library.setRating',{id:s.id,rating:rating === n ? 0 : n})}><Star fill={rating >= n ? 'currentColor' : 'none'}/></button>)}</div>}</td>
                  <td>{time(s.duration)}</td><td><button title="Favorit" aria-pressed={liked} onClick={() => love(s.id)}><Heart fill={liked ? 'currentColor' : 'none'}/></button></td>
                </tr>
              })}</tbody>
            </table>
          </div>}
      </main>
    </div>
    <footer role="status" className={failure ? 'failure' : ''}>
      {busy && <LoaderCircle className="spin"/>}<span>{failure || (busy && jobs[busy]) || notice || (devicesPage ? `${devices.length} Geräte` : count + ' · ' + time(songs.reduce((sum,t) => sum+t.duration,0)))}</span>
      {(failure || notice) && <button title="Schließen" onClick={() => {setFailure('');setNotice('')}}><X/></button>}
    </footer>
    <dialog ref={modal} onCancel={() => setDialog(undefined)}>
      {dialog && <form key={dialog} onSubmit={e => {e.preventDefault(); submit(e.currentTarget)}}>
        <h2>{dialog === 'feed' ? 'Podcast abonnieren' : dialog === 'add' ? 'Zur Playlist hinzufügen' : 'Neue Playlist'}</h2>
        {dialog === 'add' && data.playlists.some(p => !p.smart) ? <label>Playlist<select name="list">{data.playlists.filter(p => !p.smart).map(p => <option key={p.id} value={p.id}>{p.title}</option>)}</select></label> :
          <label>{dialog === 'feed' ? 'Feed-Adresse' : 'Name der Playlist'}<input autoFocus name="title" required type={dialog === 'feed' ? 'url' : 'text'} placeholder={dialog === 'feed' ? 'https://' : ''}/></label>}
        <div className="actions"><button className="standard" type="button" onClick={() => setDialog(undefined)}>Abbrechen</button><button className="primary">{dialog === 'feed' ? 'Abonnieren' : 'Speichern'}</button></div>
      </form>}
    </dialog>
  </div>
}
