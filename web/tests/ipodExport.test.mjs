import test from 'node:test'
import assert from 'node:assert/strict'
import {parseExport} from '../src/ipodExport.ts'

function fixture() {
  const track = {title: 'A', artist: '', album: '', kind: 'music', exists: false, tracklen: 61250, on_ipod: 'privat'}
  return {
    device: {tracks: 2, playlists: 1, uuid: 'privat', mountpoint: 'privat'},
    tracks: [{...track, id: 8, dbid: '9007199254740992'}, {...track, id: 3, dbid: '9007199254740993'}],
    playlists: [{id: '18446744073709551615', name: 'privat', master: true, smart: false, count: 3, members: [3,8,3]}],
  }
}

test('64-Bit-Kennungen, Reihenfolge, Wiederholungen und Millisekunden bleiben erhalten', () => {
  const result = parseExport(JSON.stringify(fixture()))
  assert.equal(result.tracks[0].duration, 61.25)
  assert.equal(result.tracks[0].found, false)
  assert.equal(result.playlists[0].id, '18446744073709551615')
  assert.deepEqual(result.playlists[0].members.map(t => t.dbid), ['9007199254740993','9007199254740992','9007199254740993'])
  assert.ok(!JSON.stringify(result).includes('privat'))
})

test('Ein leerer Bestand ist gültig, eine unlesbare Datei nicht', () => {
  assert.deepEqual(parseExport('{"device":{"tracks":0,"playlists":0},"tracks":[],"playlists":[]}'), {tracks:[],playlists:[]})
  for (const bad of ['{', 'null', '{}', '{"geraete":[]}']) assert.throws(() => parseExport(bad))
})

test('Ungültige oder mehrdeutige Bestände nicht teilweise anzeigen', () => {
  for (const change of [
    f => f.device.tracks++, f => f.device.playlists--, f => f.playlists[0].count++,
    f => f.tracks[0].id = 3, f => f.tracks[0].dbid = f.tracks[1].dbid,
    f => f.tracks[0].dbid = 1, f => f.tracks[1].dbid = '18446744073709551616',
    f => f.playlists[0].members[0] = 9, f => f.playlists[0].members[0] = '3',
    f => f.tracks[0].exists = 'false', f => f.tracks[1].tracklen = -1,
    f => {f.device.playlists++; f.playlists.push(f.playlists[0])},
  ]) {
    const value = fixture()
    change(value)
    assert.throws(() => parseExport(JSON.stringify(value)))
  }
})
