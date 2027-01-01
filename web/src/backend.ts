// Die einzige Verbindung zum lokalen Python-Prozess. Keine Demo- oder Browser-Datenbank.
type Backend = {
  call(method: string, args: string, reply: (json: string) => void): void
  event: { connect(listener: (name: string, json: string) => void): void }
}

declare global {
  interface Window {
    qt?: { webChannelTransport: unknown }
    QWebChannel?: new (transport: unknown, ready: (channel: { objects: { backend: Backend } }) => void) => unknown
  }
}

const events = new EventTarget()
export function on<T>(name: string, handle: (payload: T) => void) {
  const listener = (event: Event) => handle((event as CustomEvent<T>).detail)
  events.addEventListener(name, listener)
  return () => events.removeEventListener(name, listener)
}

const ready = new Promise<Backend | null>((resolve) => {
  if (!window.qt || !window.QWebChannel) return resolve(null)
  const timeout = window.setTimeout(() => resolve(null), 10000)
  new window.QWebChannel(window.qt.webChannelTransport, ({ objects }) => {
    window.clearTimeout(timeout)
    objects.backend.event.connect((name, raw) => {
      events.dispatchEvent(new CustomEvent(name, { detail: JSON.parse(raw) }))
    })
    resolve(objects.backend)
  })
})

export async function call<T = void>(method: string, args: object = {}): Promise<T> {
  const backend = await ready
  if (!backend) throw new Error('Keine Verbindung zur Mediathek. Bitte TuneSync als Desktop-App öffnen.')
  return new Promise((resolve, reject) => {
    backend.call(method, JSON.stringify(args), (raw) => {
      try {
        const response = JSON.parse(raw)
        if (!response.ok) throw new Error(response.error || 'Aufruf fehlgeschlagen.')
        resolve(response.result)
      } catch (error) {
        reject(error)
      }
    })
  })
}
