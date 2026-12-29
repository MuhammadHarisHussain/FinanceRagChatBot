import { useCallback, useEffect, useState } from 'react'
import { getReports, getStatus } from './api.js'
import Ask from './Ask.jsx'
import Figures from './Figures.jsx'
import PageView from './PageView.jsx'
import Reports from './Reports.jsx'

const TABS = { ask: 'Ask', figures: 'Figures', reports: 'Reports' }
const fromHash = () => (location.hash.slice(1) in TABS ? location.hash.slice(1) : 'ask')

export default function App() {
  const [tab, setTab] = useState(fromHash)
  const [reports, setReports] = useState(null)
  const [status, setStatus] = useState(null)
  const [error, setError] = useState('')
  const [page, setPage] = useState(null) // { key, page } shown beside the current tab
  const [basis, setBasis] = useState('unconsolidated')

  const refresh = useCallback(async () => {
    try {
      const [newReports, newStatus] = await Promise.all([getReports(), getStatus()])
      setReports(newReports)
      setStatus(newStatus)
      setError('')
    } catch (problem) {
      setError(problem.message)
    }
  }, [])

  const working = !reports || !status?.search_ready || reports.some((r) => ['queued', 'reading', 'indexing'].includes(r.state))
  useEffect(() => {
    refresh()
    const timer = setInterval(refresh, working ? 2000 : 15000)
    return () => clearInterval(timer)
  }, [refresh, working])

  useEffect(() => {
    const change = () => setTab(fromHash())
    addEventListener('hashchange', change)
    return () => removeEventListener('hashchange', change)
  }, [])

  const shown = page && reports?.find((r) => r.key === page.key)
  const ready = (reports ?? []).filter((r) => r.state === 'ready')
  const busy = (reports ?? []).find((r) => ['queued', 'reading', 'indexing'].includes(r.state))
  const progress = busy && { queued: 'waiting', reading: busy.total ? `${busy.done}/${busy.total}` : 'reading', indexing: 'indexing' }[busy.state]
  // Changes only when the set of finished reports changes, so the figures reload at the right time
  const version = (reports ?? []).filter((r) => r.name).map((r) => r.key).join()

  return (
    <div className="app">
      <header className="bar">
        <strong className="brand">UBL report desk</strong>
        <nav aria-label="Main">
          {Object.entries(TABS).map(([id, title]) => (
            <a key={id} href={`#${id}`} aria-current={tab === id ? 'page' : undefined}>{title}{id === 'reports' && progress && <span className="badge">{progress}</span>}</a>
          ))}
        </nav>
        <div className="basis" role="group" aria-label="Figures for">
          <span>Figures for</span>
          {[['unconsolidated', 'Bank'], ['consolidated', 'Group']].map(([value, name]) => (
            <button type="button" key={value} aria-pressed={basis === value} title={`${name} figures (${value})`} onClick={() => setBasis(value)}>{name}</button>
          ))}
        </div>
      </header>
      {error && <p className="notice bad" role="alert">{error}</p>}
      <div className={shown ? 'desk open' : 'desk'}>
        <main>
          {/* Ask stays mounted, so an answer keeps arriving while another tab is open */}
          <div hidden={tab !== 'ask'}>
            <Ask basis={basis} status={status} reports={reports} ready={ready} openPage={setPage} />
          </div>
          {tab === 'figures' && <Figures key={basis} basis={basis} version={version} ready={ready} openPage={setPage} />}
          {tab === 'reports' && <Reports reports={reports} status={status} setStatus={setStatus} refresh={refresh} openPage={setPage} />}
        </main>
        {shown && <PageView report={shown} page={page.page} open={setPage} close={() => setPage(null)} />}
      </div>
    </div>
  )
}
