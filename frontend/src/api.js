async function check(reply) {
  if (reply.ok) return reply
  let message = `The server answered with error ${reply.status}.`
  try {
    const { detail } = await reply.json()
    if (typeof detail === 'string') message = detail
  } catch { /* not JSON: keep the general message */ }
  throw new Error(message)
}

async function call(path, options) {
  let reply
  try {
    reply = await fetch(`/api${path}`, options)
  } catch {
    throw new Error('The backend is not running. Start it with the start file, then reload this page.')
  }
  return check(reply)
}

const json = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
const read = async (path, options) => (await call(path, options)).json()

export const getStatus = () => read('/status')
export const getReports = () => read('/reports')
export const getFigures = (basis) => read(`/figures?basis=${basis}`)
export const chooseModel = (name) => read('/model', json('PUT', { name }))
export const whatIf = (body) => read('/what-if', json('POST', body))
export const retryReport = (key) => read(`/reports/${key}/retry`, { method: 'POST' })
export const removeReport = (key) => read(`/reports/${key}`, { method: 'DELETE' })
export const pageImage = (key, page) => `/api/reports/${key}/pages/${page}.png`

export function addReport(file) {
  const body = new FormData()
  body.append('file', file)
  return read('/reports', { method: 'POST', body })
}

export async function downloadPdf(basis) {
  const blob = await (await call(`/pdf?basis=${basis}`, { method: 'POST' })).blob()
  const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: 'UBL_Financial_Report.pdf' })
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 10000)
}

/** The figures a question asks about, and its saved answer if there is one. Fast: no language model. */
export const quick = (body) => read('/quick', json('POST', body))

/** Streams an answer. onToken gets each new piece of text; the promise gives the finished answer. */
export async function ask(body, onToken, signal) {
  const reply = await call('/ask', { ...json('POST', body), signal })
  const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader()
  let rest = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) throw new Error('The answer stopped before it was finished. Ask again.')
    const lines = (rest + value).split('\n')
    rest = lines.pop()
    for (const line of lines) {
      const message = JSON.parse(line)
      if (message.token) onToken(message.token)
      if (message.error) throw new Error(message.error)
      if (message.answer) return message.answer
    }
  }
}
