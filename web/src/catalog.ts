export const media = { music: 'Musik', podcast: 'Podcasts', book: 'Hörbücher', film: 'Filme', tv: 'TV-Sendungen' }
export type Medium = keyof typeof media
export type Song = {
  id: string; title: string; artist: string; album: string; albumId: string; medium: Medium
  genre: string; year: number; cover: string; duration: number; number: number; added: string
  local: boolean; checked?: boolean; lyrics?: string; video?: boolean
}
export type Album = Pick<Song, 'id' | 'title' | 'artist' | 'cover' | 'medium' | 'year' | 'genre'> & { ids: string[] }
export type Playlist = { id: string; title: string; description: string; folder: string; smart: boolean; ids: string[] }
export type Library = {
  songs: Song[]; albums: Album[]; playlists: Playlist[]; likes: string[]; history: string[]
  ratings: Record<string, number>; positions: Record<string, number>; counts: Record<string, number>
  completed: string[]; downloaded: string[]; prefs: { theme?: 'light' | 'dark' | 'auto'; volume?: number }
}
export type Device = {
  udid: string; name: string; version: string; model: string; deviceClass: string; paired: boolean
  free: number | null; total: number; battery: number; backupBlocked: string
}
export type Preview = {
  target: string; added: string[]; removed: string[]; retained: number; missing: string[]; playlists: string[]
}
export const time = (seconds: number) => {
  const value = Math.max(0, Math.floor(seconds || 0))
  const pad = (n: number) => String(n).padStart(2, '0')
  return (value >= 3600 ? `${Math.floor(value / 3600)}:` : '') +
    (value >= 3600 ? pad(Math.floor(value / 60) % 60) : Math.floor(value / 60)) + ':' + pad(value % 60)
}
