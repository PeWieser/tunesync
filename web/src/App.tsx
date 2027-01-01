import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, FolderOpen, Heart, ListPlus, LoaderCircle, Moon, Music2, Play, Plus, Podcast, RefreshCw, Search, Smartphone, Sun, X } from 'lucide-react'
import { call, on } from './backend'
import { time, type Device, type Library, type Playlist, type Song } from './catalog'
import Player, { type Queue } from './Player'
import DevicePage from './Device'
import Gallery from './Gallery'
import Titlebar, { Sidebar, label, useNavigation, views } from './Navigation'
import SongTable, { sortSongs, type Sort } from './SongTable'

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
  const nav = useNavigation()
  const {route, navigate, selected, setSelected, query} = nav
  const {kind, page, albumId} = route
  const [sorting, setSorting] = useState<{route: typeof route; value?: Sort}>()
  const sort = sorting?.route === route ? sorting.value : undefined
  const [queue, setQueue] = useState<Queue>({ids: [], index: 0, revision: 0})
  const [dialog, setDialog] = useState<'feed' | 'playlist' | 'add'>()
  const [theme, setTheme] = useState('dark')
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
    void reload().then(s => {setTheme(s.prefs.theme || 'dark'); run('devices.refresh')}).catch(error)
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
  const filtered = base.filter(s => (playlist || s.medium === kind) && matches(`${s.title} ${s.artist} ${s.album} ${s.genre}`))
  if (page === 'added' && !sort) filtered.sort((a,b) => (Date.parse(b.added) || 0) - (Date.parse(a.added) || 0))
  const songs = sortSongs(filtered, data.ratings, sort)
  const ids = songs.map(s => s.id)
  const albumIds = new Set(songs.map(s => s.albumId))
  const albums = data.albums.filter(a => a.medium === kind && (albumIds.has(a.id) || matches(`${a.title} ${a.artist}`)))
  const title = album?.title || playlist?.title || label(page,kind)
  const noResults = gallery ? !albums.length : !songs.length
  const podcast = kind === 'podcast' && !playlist
  const canEdit = playlist && !playlist.smart
  const count = gallery ? `${albums.length} ${podcast ? 'Podcasts' : 'Alben'}` : `${songs.length} ${podcast ? 'Folgen' : 'Titel'}`
  const duration = songs.reduce((sum,t) => sum+t.duration,0)
  const addFiles = () => run('library.import')
  const addFolder = () => run('library.import',{folder:true})
  const fileButton = <button className="primary" disabled={!!busy} onClick={addFiles}><Plus/>Dateien hinzufügen</button>
  const feedButton = <button className="primary" disabled={!!busy} onClick={() => setDialog('feed')}><Podcast/>Podcast abonnieren</button>
  const dark = theme === 'dark' || (theme === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches)
  function switchTheme() {
    const next = dark ? 'light' : 'dark'
    setTheme(next)
    void call<Library>('library.snapshot').then(s => edit('prefs.save',{prefs:{...s.prefs,theme:next}})).catch(error)
  }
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
  const menus = {
    Ablage: [
      ['Dateien hinzufügen …', addFiles, 'Strg+O', !!busy],
      ['Ordner hinzufügen …', addFolder, '', !!busy],
      ['Neue Playlist …', () => setDialog('playlist'), 'Strg+N'],
      ['Podcast abonnieren …', () => setDialog('feed'), '', !!busy],
    ],
    Bearbeiten: [
      ['Suchen', () => search.current?.focus(), 'Strg+F', devicesPage],
      ['Alle Titel auswählen', () => setSelected(ids), '', devicesPage || gallery || podcast || noResults],
      ['Auswahl aufheben', () => setSelected([]), '', !selected.length],
      ['Zur Playlist hinzufügen …', () => setDialog('add'), '', !selected.length],
    ],
    Darstellung: [
      ...views.map(([key]) => [label(key,kind)!, () => navigate(key)] as [string, () => void]),
      [dark ? 'Helles Erscheinungsbild' : 'Dunkles Erscheinungsbild', switchTheme],
    ],
    Gerät: [
      ['Geräteübersicht', () => navigate('devices')],
      ['Geräte suchen', () => {navigate('devices'); run('devices.refresh')}, '', !!busy],
    ],
  } satisfies React.ComponentProps<typeof Titlebar>['menus']
  return <div className="app" data-theme={theme}>
    <Titlebar menus={menus}/>
    <div className="work">
      <Sidebar route={route} navigate={navigate} playlists={data.playlists} devices={devices.length} create={() => setDialog('playlist')}/>
      <main>
        <div className="heading">
          <div className="history">
            <button title="Zurück" disabled={!nav.back} onClick={() => nav.move(-1)}><ChevronLeft/></button>
            <button title="Weiter" disabled={!nav.forward} onClick={() => nav.move(1)}><ChevronRight/></button>
          </div>
          <h1 title={title}>{title}</h1>
          {!devicesPage && <label className="search"><Search/><input ref={search} type="search" placeholder="Suchen" aria-label="Ansicht durchsuchen"
            value={query} onChange={e => nav.search(e.target.value)}/>{!query && <kbd>Strg F</kbd>}</label>}
          <span className="divider"/>
          <button title="Geräte" aria-current={devicesPage ? 'page' : undefined} onClick={() => navigate('devices')}><Smartphone/></button>
          <button title={dark ? 'Helles Erscheinungsbild' : 'Dunkles Erscheinungsbild'} onClick={switchTheme}>{dark ? <Sun/> : <Moon/>}</button>
        </div>
        {!devicesPage && !noResults && <div className="list-tools">
          <span>{count}{!gallery && duration > 0 && ` · ${time(duration)}`}</span>
          <div className="actions">
            {selected.length > 0 ? <>
              <button className="standard" onClick={() => setDialog('add')}><ListPlus/>{selected.length} hinzufügen …</button>
              {canEdit && <button className="standard" onClick={() => void saveList({...playlist,ids:playlist.ids.filter(id => !selected.includes(id))})}>Aus Liste nehmen</button>}
              <button title="Auswahl aufheben" onClick={() => setSelected([])}><X/></button>
            </> : <>
              {!gallery && <button className="standard" onClick={() => select(ids)}><Play fill="currentColor"/>Abspielen</button>}
              {podcast ? <button disabled={!!busy} title="Feeds aktualisieren" onClick={() => run('podcasts.refresh')}><RefreshCw/></button> :
                <button title="Ordner hinzufügen" disabled={!!busy} onClick={addFolder}><FolderOpen/></button>}
              {podcast ? feedButton : fileButton}
            </>}
          </div>
        </div>}
        {devicesPage ? <DevicePage devices={devices} busy={!!busy} run={run}/> : noResults ?
          <section className="empty">
            {needle ? <Search/> : podcast ? <Podcast/> : page === 'likes' ? <Heart/> : <Music2/>}
            <h2>{needle ? 'Keine Treffer' : playlist ? 'Noch keine Titel in dieser Playlist' : page === 'likes' ? 'Noch keine Favoriten' : page === 'recent' ? 'Noch nichts abgespielt' : podcast ? 'Noch keine Folgen' : 'Deine Mediathek beginnt hier'}</h2>
            {needle ? <button className="standard" onClick={() => nav.search('')}>Suche löschen</button> : playlist ?
              <><p>Wähle Titel in der Mediathek aus und füge sie deiner Playlist hinzu.</p><button className="standard" onClick={() => navigate('songs')}>Zur Mediathek</button></> :
              page === 'likes' || page === 'recent' ? <button className="standard" onClick={() => navigate('songs')}>Titel anzeigen</button> : podcast ?
              <><p>Abonniere einen Podcast über seine Feed-Adresse.</p>{feedButton}<button className="standard" disabled={!!busy} onClick={() => run('podcasts.refresh')}>Feeds aktualisieren</button></> :
              <><p>Füge Dateien oder einen Ordner hinzu. Deine Originale bleiben an ihrem Speicherort.</p><div className="actions">{fileButton}<button className="standard" disabled={!!busy} onClick={addFolder}><FolderOpen/>Ordner auswählen</button></div></>}
          </section> : gallery ?
          <Gallery albums={albums} flow={page === 'flow'} open={id => navigate(page,kind,id)} play={ids => select(ids)}/> :
          <SongTable key={page + kind + albumId} {...{data,songs,active,podcast,selected,setSelected,run,edit,love,sort}} busy={!!busy}
            play={i => select(ids,i)} setSort={value => setSorting({route,value})}/>}
      </main>
    </div>
    {(failure || busy || notice) && <footer role="status" className={failure ? 'failure' : ''}>
      {busy && <LoaderCircle className="spin"/>}<span>{failure || (busy && jobs[busy]) || notice}</span>
      {(failure || notice) && <button title="Schließen" onClick={() => {setFailure('');setNotice('')}}><X/></button>}
    </footer>}
    <Player {...{data,queue,select,error,love}} reload={update} start={!devicesPage && !gallery && ids.length ? () => select(ids) : undefined}/>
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
