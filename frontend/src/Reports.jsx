import { useRef, useState } from 'react'
import { addReport, chooseModel, removeReport, retryReport } from './api.js'

const describe = (r) => ({
  queued: 'Waiting',
  reading: r.total ? `Docling has read ${r.done} of ${r.total} pages` : 'Preparing pages',
  indexing: 'Building the search index',
  ready: `Ready. ${r.figures} figures, ${r.pages.length} pages`,
  error: 'Needs attention',
}[r.state])

const STEPS = [['reading', 'Read pages'], ['indexing', 'Build search index'], ['ready', 'Ready']]

/** Where a new report is on its way to being ready. */
function Steps({ state }) {
  const at = STEPS.findIndex(([id]) => id === state)
  return (
    <ol className="steps">
      {STEPS.map(([id, title], i) => <li key={id} className={i < at ? 'done' : i === at ? 'now' : ''} aria-current={i === at ? 'step' : undefined}>{title}</li>)}
    </ol>
  )
}

export default function Reports({ reports, status, setStatus, refresh, openPage }) {
  const [error, setError] = useState('')
  const [over, setOver] = useState(false)
  const [sending, setSending] = useState('')
  const picker = useRef(null)

  const attempt = async (work) => {
    try { await work(); return '' } catch (e) { return e.message }
  }
  async function add(files) {
    const problems = []
    for (const file of files) {
      setSending(file.name)
      problems.push(await attempt(() => addReport(file)))
    }
    setSending('')
    setError(problems.filter(Boolean).join(' '))
    refresh()
  }
  const act = (work) => async () => { setError(await attempt(work)); refresh() }

  return (
    <section className="reports">
      <h1>Reports</h1>
      <div className={over ? 'drop over' : 'drop'}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); add([...e.dataTransfer.files]) }}>
        <p>{sending ? `Adding ${sending}` : 'Drop UBL annual, half-year or quarterly report PDFs here.'}</p>
        <button type="button" className="main-button" disabled={Boolean(sending)} onClick={() => picker.current.click()}>Choose PDFs</button>
        <input ref={picker} type="file" accept="application/pdf,.pdf" multiple hidden onChange={(e) => { add([...e.target.files]); e.target.value = '' }} />
      </div>
      {error && <p className="notice bad" role="alert">{error}</p>}
      {reports?.length > 0 && (
        <ul className="report-list">
          {reports.map((r) => (
            <li key={r.key}>
              <div>
                <h2>{r.name ?? r.file}</h2>
                {r.name && <p className="hint">{r.file}</p>}
                <p className={`state ${r.state}`}>{describe(r)}</p>
                {['queued', 'reading', 'indexing'].includes(r.state) && <Steps state={r.state} />}
                {r.state === 'reading' && <progress value={r.done} max={r.total || 1} aria-label="Pages read" />}
                {r.error && <p className="notice bad">{r.error}</p>}
                {r.warnings.length > 0 && <details><summary>{r.warnings.length} {r.warnings.length > 1 ? 'warnings' : 'warning'} from the accounting checks</summary><ul>{r.warnings.map((w) => <li key={w}>{w}</li>)}</ul></details>}
              </div>
              <div className="report-tools">
                {r.pages.length > 0 && <button type="button" className="plain" onClick={() => openPage({ key: r.key, page: r.pages[0] })}>Open</button>}
                {r.state === 'error' && <button type="button" className="plain" onClick={act(() => retryReport(r.key))}>Try again</button>}
                <button type="button" className="plain danger" disabled={['reading', 'indexing'].includes(r.state)}
                  onClick={() => confirm(`Remove ${r.name ?? r.file}? The PDF and its search index will be deleted from this app. The text Docling read stays in data/cache, so adding the same PDF again is faster.`) && act(() => removeReport(r.key))()}>Remove</button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <p className="hint">Docling reads each PDF once. A full annual report has about 300 printed pages, so the first reading is slow.</p>
      {status && <Setup status={status} setStatus={setStatus} setError={setError} />}
    </section>
  )
}

function Setup({ status, setStatus, setError }) {
  const checks = [
    ...(status.online ? [['Language model', true, `${status.model}, online at Google`, '']] : []),
    [status.online ? 'Ollama (backup)' : 'Ollama', status.ollama, 'Running', 'Not running. Start the Ollama app.'],
    ...(status.online ? [] : [['Language model', status.model_installed, `${status.model} is installed`, `Missing. In a terminal, run: ollama pull ${status.model}`]]),
    ['Search models', status.search_ready, 'Loaded', status.search_error || 'Loading'],
  ]
  return (
    <section className="setup">
      <h2>Models</h2>
      <dl>
        {checks.map(([name, ok, good, bad]) => <div key={name}><dt>{name}</dt><dd className={ok ? '' : 'missing'}>{ok ? good : bad}</dd></div>)}
      </dl>
      {status.installed_models.length > 1 && (
        <label>Answer with <select value={status.model_installed ? status.model : ''} onChange={async (e) => { try { setStatus(await chooseModel(e.target.value)) } catch (x) { setError(x.message) } }}>
          {!status.model_installed && <option value="">Choose a model</option>}
          {status.installed_models.map((m) => <option key={m}>{m}</option>)}
        </select></label>
      )}
    </section>
  )
}
