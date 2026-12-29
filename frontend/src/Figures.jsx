import { Fragment, useEffect, useRef, useState } from 'react'
import { downloadPdf, getFigures, whatIf } from './api.js'
import Sources from './Sources.jsx'

const GROUPS = {
  'Profit and loss': ['Mark-up / interest earned', 'Mark-up / interest expensed', 'Net mark-up / interest income', 'Fee and commission income', 'Gain on securities - net',
    'Total non mark-up / interest income', 'Total income', 'Operating expenses', 'Credit loss allowance charge / (reversal)', 'Profit before taxation', 'Taxation',
    'Profit after taxation', 'Earnings per share (Rs)'],
  'Balance sheet': ['Total assets', 'Investments', 'Advances (net)', 'Deposits and other accounts', 'Borrowings', 'Total liabilities', 'Net assets / total equity', 'Surplus on revaluation of assets'],
  'Returns and efficiency': ['Return on assets (average)', 'Return on equity (average, incl. revaluation surplus)', 'Net interest margin (average earning assets)', 'Cost-to-income',
    'Effective tax rate', 'Non-interest income share of total income'],
  'Asset quality': ['Non-performing loans', 'Advances (gross)', 'NPL ratio', 'Stage 3 coverage of NPLs'],
  'Capital, funding and liquidity': ['Total capital adequacy ratio', 'CET1 ratio', 'Leverage ratio', 'Liquidity coverage ratio', 'Net stable funding ratio', 'Net advances-to-deposits',
    'Borrowings share of assets', 'Investments share of assets', 'Equity to assets', 'Revaluation surplus share of equity'],
  'Cash flow': ['Net operating cash flow', 'Net investing cash flow', 'Net financing cash flow'],
}
const TOTALS = ['Total income', 'Profit after taxation', 'Total assets', 'Net assets / total equity']
const KEY = ['Profit after taxation', 'Total income', 'Deposits and other accounts', 'Total capital adequacy ratio']
const LENGTHS = { 12: 'Full years', 9: 'Nine months', 6: 'Half years', 3: 'First quarters' }
const isRatio = (text) => text.endsWith('%')
const signed = (n, digits) => `${n > 0 ? '+' : n < 0 ? '−' : ''}${Math.abs(n).toFixed(digits)}`

export default function Figures({ basis, version, ready, openPage }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [length, setLength] = useState(12)
  const [picked, setPicked] = useState('')
  const [filter, setFilter] = useState('')
  const [closed, setClosed] = useState([]) // names of folded groups
  const table = useRef(null)
  const jump = useRef(false)

  useEffect(() => {
    if (jump.current) table.current?.querySelector('.picked')?.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
    jump.current = false
  }, [picked, filter, closed])

  useEffect(() => {
    let current = true
    getFigures(basis).then((d) => current && (setData(d), setError(''))).catch((e) => current && setError(e.message))
    return () => { current = false }
  }, [basis, version])

  if (error) return <p className="notice bad">{error}</p>
  if (!data) return <p className="waiting">Loading figures</p>
  if (!data.rows.length) {
    return <div className="blank"><h1>No figures yet</h1><p>Figures appear here as soon as Docling has read a report. <a href="#reports">Add a report</a></p></div>
  }

  // A period of n months ends in month n; balances use the same date.
  const same = (r, n) => r.month === n && (r.months === n || r.months === 0)
  const lengths = [12, 9, 6, 3].filter((n) => data.rows.some((r) => r.month === n && r.months === n))
  const active = lengths.includes(length) ? length : lengths[0] ?? 12
  const rows = data.rows.filter((r) => same(r, active))
  const years = [...new Set(rows.map((r) => r.year))].sort()
  const cell = (name, year) => rows.find((r) => r.name === name && r.year === year)
  const change = (name) => {
    const now = cell(name, years.at(-1))
    const before = cell(name, years.at(-1) - 1)
    if (!now || !before) return ''
    if (isRatio(now.text)) return `${signed((now.value - before.value) * 100, 2)} pts`
    const growth = cell(`${name} growth, year on year`, years.at(-1))
    return growth ? `${signed(growth.value * 100, 1)}%` : ''
  }

  /** Opens a figure's chart from outside the table and scrolls to it. */
  const show = (name) => {
    jump.current = true
    setFilter('')
    setClosed((all) => all.filter((g) => !GROUPS[g].includes(name)))
    setPicked(name)
    if (picked === name) table.current?.querySelector('.picked')?.scrollIntoView({ block: 'center' })
  }
  const listed = Object.values(GROUPS).flat().filter((n) => rows.some((r) => r.name === n))
  const matches = (name) => name.toLowerCase().includes(filter.trim().toLowerCase())
  const keys = KEY.map((name) => ({ name, row: cell(name, years.at(-1)), moved: change(name) })).filter((k) => k.row)

  return (
    <section className="figures">
      <div className="page-head">
        <h1>Figures by year</h1>
        {lengths.length > 1 && (
          <label>Period <select value={active} onChange={(e) => setLength(Number(e.target.value))}>
            {lengths.map((n) => <option key={n} value={n}>{LENGTHS[n]}</option>)}
          </select></label>
        )}
        <PdfButton basis={basis} disabled={!ready.length} />
      </div>
      {keys.length > 0 && (
        <div className="keys">
          {keys.map(({ name, row, moved }) => (
            <button type="button" key={name} aria-pressed={picked === name} onClick={() => show(name)}>
              <span>{name}</span><strong>{row.text}</strong><small>{row.period}{moved && `, ${moved} on a year earlier`}</small>
            </button>
          ))}
        </div>
      )}
      <div className="table-tools">
        <input type="search" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter figures" aria-label="Filter figures" />
        <button type="button" className="plain" onClick={() => setClosed(closed.length ? [] : Object.keys(GROUPS))}>{closed.length ? 'Open all sections' : 'Fold all sections'}</button>
        <p className="hint">Select a figure to chart it, or a number to see its page.</p>
      </div>
      <div className="figures-grid">
        <div className="statement" ref={table}>
          {filter && !listed.some(matches) && <p className="hint">No figure matches "{filter}".</p>}
          <table>
            <thead><tr><th scope="col">Rs figures in billions</th>{years.map((y) => <th scope="col" key={y}>{y}</th>)}{years.length > 1 && <th scope="col">Change</th>}</tr></thead>
            {Object.entries(GROUPS).map(([group, names]) => {
              const present = names.filter((n) => listed.includes(n) && matches(n))
              const folded = !filter && closed.includes(group)
              return present.length > 0 && (
                <tbody key={group}>
                  <tr className="group"><th colSpan={years.length + 2} scope="rowgroup">
                    <button type="button" className="fold" aria-expanded={!folded} disabled={Boolean(filter)}
                      onClick={() => setClosed((all) => (folded ? all.filter((g) => g !== group) : [...all, group]))}>{group}{folded && <small>{present.length} figures</small>}</button>
                  </th></tr>
                  {!folded && present.map((name) => (
                    <Fragment key={name}>
                    <tr className={[picked === name && 'picked', TOTALS.includes(name) && 'total'].filter(Boolean).join(' ')}>
                      <th scope="row"><button type="button" aria-expanded={picked === name} onClick={() => setPicked(picked === name ? '' : name)}>{name}</button></th>
                      {years.map((y) => <td key={y}><Value row={cell(name, y)} openPage={openPage} /></td>)}
                      {years.length > 1 && <td className="change">{change(name)}</td>}
                    </tr>
                    {picked === name && (
                      <tr className="chart-row"><td colSpan={years.length + 2}><Bars name={name} rows={years.map((y) => cell(name, y)).filter(Boolean)} openPage={openPage} /></td></tr>
                    )}
                    </Fragment>
                  ))}
                </tbody>
              )
            })}
          </table>
        </div>
        <div className="side">
          <WhatIf basis={basis} rows={data.rows} />
          <Signals signals={data.signals} openPage={openPage} show={(name) => listed.includes(name) && show(name)} />
        </div>
      </div>
    </section>
  )
}

const short = (text) => text.replace(/^Rs /, '').replace(/ billion$/, '')

function Value({ row, openPage }) {
  if (!row) return <span className="none">n/a</span>
  const source = row.sources[0]
  return (
    <button type="button" className="value" title={[row.sources.map((s) => `${s.report} p.${s.page}`).join(', '), row.note].filter(Boolean).join('. ')}
      onClick={() => source?.key && openPage({ key: source.key, page: source.page })}>{short(row.text)}{row.note && <sup>*</sup>}</button>
  )
}

export function Bars({ name, rows, openPage }) {
  const [hover, setHover] = useState(null)
  if (!rows.length) return null
  const width = 360, height = 190, top = 24, foot = 24
  const high = Math.max(0, ...rows.map((r) => r.value)), low = Math.min(0, ...rows.map((r) => r.value))
  const y = (v) => top + ((high - v) / (high - low || 1)) * (height - top - foot - (low < 0 ? 16 : 0))
  const step = width / rows.length, bar = Math.min(44, step * 0.55)
  const notes = [...new Set(rows.map((r) => r.note).filter(Boolean))]
  const focus = rows.find((r) => r.period === hover) ?? rows.at(-1)
  return (
    <figure className="chart">
      <figcaption>{name}{isRatio(rows[0].text) || name.includes('(Rs)') ? '' : ', Rs billion'}</figcaption>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${name}: ${rows.map((r) => `${r.period} ${r.text}`).join(', ')}`} onMouseLeave={() => setHover(null)}>
        {rows.map((r, i) => {
          const x = i * step + step / 2, y0 = y(0), y1 = y(r.value), h = Math.abs(y1 - y0), k = Math.min(4, h), up = r.value >= 0 ? 1 : -1
          return (
            <g key={r.period} className={hover && hover !== r.period ? 'dim' : ''} onMouseEnter={() => setHover(r.period)}>
              <rect x={i * step} y="0" width={step} height={height} fill="transparent" />
              <path d={`M${x - bar / 2} ${y0}V${y1 + k * up}q0 ${-k * up} ${k} ${-k * up}h${bar - 2 * k}q${k} 0 ${k} ${k * up}V${y0}z`} />
              <text x={x} y={up > 0 ? y1 - 7 : y1 + 15} className="bar-value">{short(r.text)}</text>
              <text x={x} y={height - 5}>{r.months ? r.year : r.period}</text>
            </g>
          )
        })}
        <line x1="0" x2={width} y1={y(0)} y2={y(0)} />
      </svg>
      <p className="chart-source">{focus.period}: {focus.text} <Sources sources={focus.sources} openPage={openPage} /></p>
      {notes.map((n) => <p key={n} className="hint">* {n[0].toUpperCase() + n.slice(1)}.</p>)}
    </figure>
  )
}

const ITEMS = ['operating expenses', 'net mark-up income', 'non-interest income', 'fee income']

function WhatIf({ basis, rows }) {
  const base = rows.filter((r) => r.name === 'Profit after taxation' && r.month === 12 && r.months === 12).at(-1)
  const [item, setItem] = useState('operating expenses')
  const [percent, setPercent] = useState(10)
  const [result, setResult] = useState([])
  const [error, setError] = useState('')
  const year = base?.year

  useEffect(() => {
    if (!year) return
    let current = true
    const timer = setTimeout(() => whatIf({ basis, item, percent, year }).then((r) => current && (setResult(r), setError(''))).catch((e) => current && setError(e.message)), 150)
    return () => { current = false; clearTimeout(timer) }
  }, [basis, item, percent, year])

  if (!base) return null
  const get = (name) => result.find((r) => r.name === `SCENARIO ${name}`)
  const after = get('Profit after taxation')
  return (
    <section className="what-if">
      <h2>What if, on {year} results</h2>
      <label>If <select value={item} onChange={(e) => setItem(e.target.value)}>{ITEMS.map((k) => <option key={k}>{k}</option>)}</select></label>
      <label className="slider">changed by <output>{signed(percent, 0)}%</output>
        <input type="range" min="-30" max="30" step="1" value={percent} onChange={(e) => setPercent(Number(e.target.value))} />
      </label>
      {error ? <p className="notice bad">{error}</p> : after && (
        <>
          <p className="outcome">profit after tax would be <strong>{after.text}</strong> instead of {base.text}, a change of {signed(get('change in profit after taxation').value * 100, 1)}%.</p>
          <p className="hint">This {after.note}. An illustration, not a forecast.</p>
        </>
      )}
    </section>
  )
}

const WORDS = { positive: ['▲', 'Better'], negative: ['▼', 'Worse'], stable: ['■', 'Little change'] }

function Signals({ signals, openPage, show }) {
  if (!signals.length) return null
  return (
    <section className="signals">
      <h2>What changed, year on year</h2>
      <ul>
        {signals.map((s) => (
          <li key={s.indicator} className={s.signal}>
            <span className="mark"><i aria-hidden="true">{WORDS[s.signal][0]}</i> {WORDS[s.signal][1]}</span>
            <span><button type="button" className="link" title="Show the chart" onClick={() => show(s.indicator)}>{s.indicator}</button><small>{s.before} to {s.now} ({s.period}) <Sources sources={s.sources.slice(0, 2)} openPage={openPage} /></small></span>
          </li>
        ))}
      </ul>
      <p className="hint">Fixed rules set these labels, not the language model.</p>
    </section>
  )
}

function PdfButton({ basis, disabled }) {
  const [state, setState] = useState('')
  const [busy, setBusy] = useState(false)
  async function write() {
    setBusy(true)
    setState('Writing. The model answers six questions first, so this can take several minutes.')
    try {
      await downloadPdf(basis)
      setState('Report downloaded.')
    } catch (e) {
      setState(e.message)
    }
    setBusy(false)
  }
  return (
    <div className="pdf">
      <button type="button" className="main-button" onClick={write} disabled={disabled || busy}>Download PDF report</button>
      <span role="status">{state}</span>
    </div>
  )
}
