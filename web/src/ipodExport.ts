// Lesender Ausschnitt aus dem JSON-Vertrag von ipodtool export.
// Keine UUID, Mountpoints, Dateipfade oder URLs an die Oberfläche weiterreichen.
export const exportLimit = 32 * 1024 * 1024

function check(value: unknown): asserts value {
  if (!value) throw new Error('Kein vollständiger ipodtool-Export oder widersprüchliche Kennungen.')
}
function record(value: unknown): Record<string, unknown> {
  check(value && typeof value === 'object' && !Array.isArray(value))
  return value as Record<string, unknown>
}
function text(value: unknown) {
  check(typeof value === 'string')
  return value
}
function uint(value: unknown) {
  check(typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= 0xffffffff)
  return value
}
function persistentId(value: unknown, seen: Set<string>) {
  check(typeof value === 'string' && /^[1-9][0-9]{0,19}$/.test(value))
  check(BigInt(value) <= 0xffffffffffffffffn && !seen.has(value))
  seen.add(value)
  return value
}

export function parseExport(raw: string) {
  let root: Record<string, unknown>
  try { root = record(JSON.parse(raw)) }
  catch { throw new Error('Bitte einen JSON-Export von ipodtool auswählen.') }
  const device = record(root.device)
  check(Array.isArray(root.tracks) && root.tracks.length === device.tracks)
  check(Array.isArray(root.playlists) && root.playlists.length === device.playlists)
  const dbids = new Set<string>(), playlistIds = new Set<string>()
  const indices = new Map<number, number>()
  const tracks = root.tracks.map((item: unknown, index) => {
    const row = record(item)
    const id = uint(row.id)
    check(!indices.has(id) && typeof row.exists === 'boolean')
    indices.set(id, index)
    return {
      dbid: persistentId(row.dbid, dbids), title: text(row.title), artist: text(row.artist),
      album: text(row.album), kind: text(row.kind), duration: uint(row.tracklen) / 1000,
      found: row.exists,
    }
  })
  const playlists = root.playlists.map((item: unknown) => {
    const row = record(item)
    check(typeof row.master === 'boolean' && typeof row.smart === 'boolean')
    check(Array.isArray(row.members) && row.members.length === row.count)
    // Nur innerhalb dieses Exports ist die laufende Nummer eindeutig.
    const members = row.members.map((key: unknown) => {
      const index = indices.get(uint(key))
      check(index !== undefined)
      return tracks[index]
    })
    return {id: persistentId(row.id, playlistIds), name: row.master ? 'Hauptliste' : text(row.name), smart: row.smart, members}
  })
  return {tracks, playlists}
}

export type Inventory = ReturnType<typeof parseExport>
