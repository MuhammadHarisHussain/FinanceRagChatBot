import { useEffect, useState } from 'react'
import { pageImage } from './api.js'

/** The real report page, beside whatever cites it. */
export default function PageView({ report, page, open, close }) {
  const [large, setLarge] = useState(false)
  const [state, setState] = useState('loading')
  const index = report.pages.indexOf(page)
  const go = (step) => report.pages[index + step] && open({ key: report.key, page: report.pages[index + step] })

  useEffect(() => setState('loading'), [report.key, page])
  useEffect(() => {
    const key = (e) => {
      if (e.key === 'Escape') return close()
      if (e.target.closest?.('input, textarea, select') || e.ctrlKey || e.altKey || e.metaKey) return
      if (e.key === 'ArrowLeft') go(-1)
      if (e.key === 'ArrowRight') go(1)
    }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  })

  return (
    <aside className="viewer" aria-label="Report page">
      <div className="viewer-bar">
        <p><strong>{report.name}</strong> <label>PDF page <select value={page} onChange={(e) => open({ key: report.key, page: e.target.value })}>
          {index < 0 && <option>{page}</option>}
          {report.pages.map((p) => <option key={p} value={p}>{p.replace(/([LR])$/, (side) => (side === 'L' ? ', left' : ', right'))}</option>)}
        </select></label></p>
        <button type="button" onClick={() => go(-1)} disabled={index < 1} aria-label="Previous page" title="Previous page (left arrow)">‹</button>
        <button type="button" onClick={() => go(1)} disabled={index < 0 || index === report.pages.length - 1} aria-label="Next page" title="Next page (right arrow)">›</button>
        <button type="button" onClick={() => setLarge(!large)}>{large ? 'Fit' : 'Enlarge'}</button>
        <button type="button" title="Close (Esc)" onClick={close}>Close</button>
      </div>
      <div className="viewer-page" aria-busy={state === 'loading'} tabIndex={0}>
        {state === 'error'
          ? <p>This page could not be shown.</p>
          : <img className={large ? 'large' : ''} src={pageImage(report.key, page)} alt={`${report.name}, page ${page}`}
              onLoad={() => setState('ready')} onError={() => setState('error')} />}
      </div>
    </aside>
  )
}
