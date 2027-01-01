import { useEffect, useRef, useState } from 'react'
import { BookHeadphones, ChevronDown, ChevronsUpDown, Clock3, Disc3, Film, GalleryHorizontal, Heart, History, ListMusic, ListPlus, Music2, Plus, Podcast, Smartphone, Tv } from 'lucide-react'
import { media, type Medium, type Playlist } from './catalog'
import './navigation.css'

export const views = [
  ['added', 'Zuletzt hinzugefügt', Clock3], ['albums', 'Alben', Disc3], ['songs', 'Titel', Music2],
  ['flow', 'Cover Flow', GalleryHorizontal], ['likes', 'Favoriten', Heart], ['recent', 'Zuletzt gehört', History],
] as const
const icons = { music: Music2, film: Film, tv: Tv, book: BookHeadphones, podcast: Podcast }
export type Route = { page: string; kind: Medium; albumId: string }
export function label(page: string, kind: Medium) {
  if (page === 'devices') return 'Geräte'
  if (kind === 'podcast' && page === 'albums') return 'Sendungen'
  if (kind === 'podcast' && page === 'songs') return 'Folgen'
  if (kind !== 'music' && page === 'songs') return media[kind]
  return views.find(v => v[0] === page)?.[1]
}

export function useNavigation() {
  const [history, setHistory] = useState<{pages: Route[]; index: number}>({
    pages: [{page: 'songs', kind: 'music', albumId: ''}], index: 0,
  })
  const {pages, index} = history
  const route = pages[index]
  const [selected, setSelected] = useState<string[]>([])
  const [query, setQuery] = useState('')
  function search(text: string) {setQuery(text); setSelected([])}
  function navigate(page: string, kind = route.kind, albumId = '') {
    search('')
    if (page === route.page && kind === route.kind && albumId === route.albumId) return
    const next = [...pages.slice(0, index + 1), {page, kind, albumId}].slice(-100)
    setHistory({pages: next, index: next.length - 1})
  }
  function move(delta: number) {
    if (!pages[index + delta]) return
    search(''); setHistory({pages, index: index + delta})
  }
  return {route, navigate, move, back: index > 0, forward: index < pages.length - 1,
    query, search, selected, setSelected}
}

type SideProps = {
  route: Route; playlists: Playlist[]; devices: number
  navigate: (page: string, kind?: Medium) => void; create: () => void
}
export function Sidebar({route: {page, kind}, playlists, devices, navigate, create}: SideProps) {
  const [libraryOpen, setLibraryOpen] = useState(true)
  const [listsOpen, setListsOpen] = useState(true)
  const Icon = icons[kind]
  function newList() {setListsOpen(true); create()}
  return <aside aria-label="Seitenleiste">
    <div className="media-picker"><label className="medium">
      <Icon/><select aria-label="Medienart" value={kind} onChange={e => navigate('songs', e.target.value as Medium)}>
        {Object.entries(media).map(([key,text]) => <option key={key} value={key}>{text}</option>)}
      </select><ChevronsUpDown/>
    </label></div>
    <h4><button aria-expanded={libraryOpen} onClick={() => setLibraryOpen(!libraryOpen)}>Mediathek<ChevronDown/></button></h4>
    {libraryOpen && views.map(([id,,ViewIcon]) => <button key={id} aria-current={page === id ? 'page' : undefined} onClick={() => navigate(id)}>
      {id === 'songs' ? <Icon/> : <ViewIcon/>}<span>{label(id,kind)}</span>
    </button>)}
    <button aria-current={page === 'devices' ? 'page' : undefined} onClick={() => navigate('devices')}>
      <Smartphone/>Geräte{devices > 0 && <b>{devices}</b>}
    </button>
    <h4><button aria-expanded={listsOpen} onClick={() => setListsOpen(!listsOpen)}>Playlists<ChevronDown/></button>
      <button title="Neue Playlist" onClick={newList}><Plus/></button></h4>
    {listsOpen && playlists.map(p => <button key={p.id} title={p.title} aria-current={page === p.id ? 'page' : undefined} onClick={() => navigate(p.id)}>
      {p.smart ? <Disc3/> : <ListMusic/>}<span>{p.folder ? `${p.folder} / ` : ''}{p.title}</span>
    </button>)}
    {listsOpen && !playlists.length && <button className="muted" onClick={newList}><ListPlus/>Neue Playlist</button>}
  </aside>
}

type MenuItem = [label: string, action: () => void, shortcut?: string, disabled?: boolean]
export default function Titlebar({menus}: {menus: Record<string, MenuItem[]>}) {
  const [open, setOpen] = useState('')
  const bar = useRef<HTMLElement>(null)
  useEffect(() => {
    if (!open) return
    const outside = (e: Event) => {if (!bar.current?.contains(e.target as Node)) setOpen('')}
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        bar.current?.querySelector<HTMLButtonElement>('[aria-expanded=true]')?.focus()
        setOpen('')
      }
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])
  return <header className="tools">
    <strong className="brand"><Music2 fill="currentColor"/>TuneSync</strong><span className="divider"/>
    <nav ref={bar} aria-label="Menüleiste">{Object.entries(menus).map(([name, items]) => <div key={name}>
      <button aria-expanded={open === name} onClick={() => setOpen(open === name ? '' : name)}
        onMouseEnter={() => {if (open) setOpen(name)}}>{name}</button>
      {open === name && <div className="menu-popup">{items.map(([text, action, shortcut, disabled]) =>
        <button key={text} disabled={disabled} onClick={() => {setOpen(''); action()}}>{text}<kbd>{shortcut}</kbd></button>
      )}</div>}
    </div>)}</nav>
  </header>
}
