import { Fragment, useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ask, quick } from './api.js'
import { Bars } from './Figures.jsx'
import Guard from './Guard.jsx'
import History, { Icon, loadChats, Menu, onOtherWindow, saveChats } from './History.jsx'
import Sources from './Sources.jsx'

const STARTERS = [
  ['Performance', "Why did UBL's profit increase in 2025?"],
  ['Risk', "What are UBL's major financial risks in 2025?"],
  ['Asset quality', 'Has asset quality improved?'],
  ['Cash flow', "What does UBL's cash flow statement for 2025 indicate?"],
  ['Decision', "What areas require management attention in UBL's 2025 results?"],
  ['What if', "What happens to UBL's 2025 profit if net markup income decreases by 15%?"],
]

// What a reader often asks next, by the category of the last question
const NEXT = {
  'Financial Performance Analysis': ['What was net interest income?', 'How did operating expenses change?', 'What was earnings per share?'],
  'Risk Analysis': ['Has asset quality improved?', 'What is the capital adequacy ratio?', 'How strong is liquidity and funding?'],
  'Cash Flow Analysis': ['How much are deposits?', 'How did borrowings change?', 'How strong is liquidity and funding?'],
  'Financial Ratio Analysis': ['What is the cost-to-income ratio?', 'What is the return on equity?', 'Has asset quality improved?'],
}
const GENERAL = ['What was profit after tax?', 'What are the total assets?', 'What is the capital adequacy ratio?', 'Has asset quality improved?']

// A turn is { id, question, basis, quick, result, error }. `quick` holds the instant figures, `result` the written answer.
const NONE = []
const STOPPED = 'Stopped.'
const newest = (chats) => chats.filter((c) => !c.archived).reduce((a, b) => (b.at > (a?.at ?? 0) ? b : a), null)?.id ?? ''
const lastOpen = (chats) => {
  const id = sessionStorage.getItem('ubl-chat-open') // '' means a new conversation was started
  return id === '' || chats.some((c) => c.id === id) ? id : newest(chats)
}

/** The conversation before a question: the last 20 questions, and the last 3 answers. */
const historyOf = (turns) => {
  const told = turns.filter((t) => t.quick || t.result).slice(-20)
  return told.map((t, i) => ({ question: t.question, answer: i >= told.length - 3 ? (t.result?.answer ?? '').slice(0, 4000) : '' }))
}
/** A follow-up comes back with the figures for the question as it was understood. */
const answered = ({ quick: figures, ...result }) => ({ result, ...(figures && { quick: figures }) })

/** The answer as plain text: the citations are for the details. */
const uncited = (text) => text.replace(/ ?\[(?:F|S\d+)(?:\s*[,;]\s*(?:F|S\d+))*\]/g, '')

/** Turns [F], [S1] and [S1, S2] into links that the renderer below shows as buttons. */
const linkCitations = (text) =>
  text.replace(/\[((?:F|S\d+)(?:\s*[,;]\s*(?:F|S\d+))*)\](?!\()/g, (_, inside) =>
    inside.split(/\s*[,;]\s*/).map((c) => `[${c}](#cite-${c})`).join(' '))

export default function Ask({ basis, status, reports, ready, openPage }) {
  const [chats, setChats] = useState(loadChats)
  const [openId, setOpenId] = useState(() => lastOpen(chats)) // '' is a new conversation without a question yet
  const [full, setFull] = useState(false) // the browser has no room for more conversations
  const turns = chats.find((c) => c.id === openId)?.turns ?? NONE
  const [text, setText] = useState('')
  const [asking, setAsking] = useState(null) // { question, chat } while the figures are looked up
  const [waiting, setWaiting] = useState([]) // [{ id, fresh }] to summarise, one at a time; the first is being written
  const stop = useRef(null)
  const viewed = useRef(openId) // the open conversation, for a summary that finishes later
  const end = useRef(null)
  const added = useRef(false) // a question was just asked: scroll to it
  const box = useRef(null)

  useEffect(() => {
    setFull(!saveChats(chats))
  }, [chats])
  useEffect(() => onOtherWindow(setChats), [])
  useEffect(() => { if (asking) end.current?.previousElementSibling?.scrollIntoView({ block: 'start' }) }, [asking])
  useEffect(() => {
    sessionStorage.setItem('ubl-chat-open', openId)
    viewed.current = openId
    if (added.current) end.current?.previousElementSibling?.scrollIntoView({ block: 'start' })
    added.current = false
  }, [turns, openId])

  const problem = reports && (
    !ready.length ? (reports.length ? 'Your reports are still being prepared. You can ask as soon as one is ready.' : 'Add a UBL report first.') : '')
  // The figures need no language model, so this only holds back the summary
  const modelProblem = !status || status.online ? '' : !status.ollama ? 'Ollama is not running. Start the Ollama app to get summaries.'
    : !status.model_installed ? `The language model is missing. In a terminal, run: ollama pull ${status.model}` : ''

  // A summary that arrives in a conversation that is not open marks it as unread
  const update = (id, change) => setChats((all) => all.map((c) => (c.turns.some((t) => t.id === id) ? { ...c, unread: c.unread || (Boolean(change.result) && c.id !== viewed.current), turns: c.turns.map((t) => (t.id === id ? { ...t, ...change } : t)) } : c)))

  async function send(question) {
    question = question.trim()
    if (question.length < 2 || asking || problem !== '') return
    setText('')
    setAsking({ question, chat: openId })
    const turn = { id: crypto.randomUUID(), question, basis }
    try {
      turn.quick = await quick({ question, history: historyOf(turns), basis })
      const { saved, ...figures } = turn.quick
      turn.quick = figures
      if (saved) Object.assign(turn, answered(saved), { saved: true })
    } catch (error) {
      turn.error = error.message
    }
    const away = viewed.current !== openId // another conversation was opened meanwhile: stay there
    const unread = away && Boolean(turn.result)
    added.current = !away
    const id = openId || crypto.randomUUID()
    setChats((all) => (all.some((c) => c.id === id)
      ? all.map((c) => (c.id === id ? { ...c, at: Date.now(), unread, archived: false, turns: [...c.turns, turn] } : c))
      : [...all, { id, title: question, at: Date.now(), unread, turns: [turn] }]))
    if (!away) setOpenId(id)
    if (turn.quick && !turn.result && !modelProblem) summarise(turn.id)
    setAsking(null)
    if (!away) box.current?.focus()
  }

  const summarise = (id, fresh = false) => setWaiting((all) => (all.some((w) => w.id === id) ? all : [...all, { id, fresh }]))
  const cancel = (id) => (waiting[0]?.id === id ? stop.current?.abort() : setWaiting((all) => all.filter((w) => w.id !== id)))

  // Writes the first waiting summary. When it finishes, the next one moves up and this runs again.
  const current = waiting[0]
  useEffect(() => {
    const before = (current && chats.find((c) => c.turns.some((t) => t.id === current.id))?.turns) ?? NONE
    const turn = before.find((t) => t.id === current?.id)
    if (!turn) return
    const control = new AbortController()
    stop.current = control
    ask({ question: turn.question, history: historyOf(before.slice(0, before.indexOf(turn))), basis: turn.basis, fresh: current.fresh }, () => {}, control.signal)
      .then((result) => update(turn.id, { ...answered(result), saved: false, error: undefined }))
      .catch((error) => update(turn.id, { error: error.name === 'AbortError' ? STOPPED : error.message }))
      .finally(() => setWaiting((all) => all.filter((w) => w !== current)))
    // Runs once per summary: a change in `chats` must not start it again
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current])

  // Opening a conversation finishes the answers that a closed page or a restart cut off. Each is tried once, and never after Stop.
  const resumed = useRef(new Set())
  const able = Boolean(status) && !modelProblem && problem === ''
  useEffect(() => {
    if (!able) return
    for (const t of turns) {
      if (!t.quick || t.result || t.error === STOPPED || resumed.current.has(t.id)) continue
      resumed.current.add(t.id)
      summarise(t.id)
    }
    // Not on a change of `turns`: another window may be writing that answer
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openId, able])

  const change = (id, values) => setChats((all) => all.map((c) => (c.id === id ? { ...c, ...values } : c)))
  const show = (id) => { change(id, { unread: false }); if (id !== openId) { added.current = true; setOpenId(id); setText('') } }
  const start = () => { setOpenId(''); setText(''); box.current?.focus() }
  /** A new conversation with only this question and its answer. A follow-up is written out in full, as the questions before it stay behind. */
  function branch(turnId) {
    const turn = turns.find((t) => t.id === turnId)
    const question = turn.result?.understood || turn.question
    const copy = { ...turn, id: crypto.randomUUID(), question, ...(turn.result && { result: { ...turn.result, understood: '' } }) }
    const id = crypto.randomUUID()
    setChats((all) => [...all, { id, title: `Branch: ${question}`, at: Date.now(), turns: [copy] }])
    added.current = true
    setOpenId(id)
    setText('')
    box.current?.focus({ preventScroll: true })
  }
  const archive = (id, archived) => { change(id, { archived, pinned: false }); if (archived && id === openId) setOpenId('') }
  function remove(id) {
    const gone = new Set(chats.find((c) => c.id === id)?.turns.map((t) => t.id))
    if (gone.has(waiting[0]?.id)) stop.current?.abort()
    setWaiting((all) => all.filter((w, i) => i === 0 || !gone.has(w.id)))
    setChats((all) => all.filter((c) => c.id !== id))
    if (id === openId) setOpenId('')
  }
  const working = new Set(chats.filter((c) => c.turns.some((t) => waiting.some((w) => w.id === t.id))).map((c) => c.id))

  // "/" jumps to the question box, unless something is being typed or this page is hidden
  useEffect(() => {
    const key = (e) => {
      if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.('input, textarea, select') || !box.current?.offsetParent) return
      e.preventDefault()
      box.current.focus()
    }
    addEventListener('keydown', key)
    return () => removeEventListener('keydown', key)
  }, [])

  const asked = new Set(turns.map((t) => t.question.toLowerCase()))
  const next = [...new Set([...(NEXT[turns.at(-1)?.quick?.category] ?? []), ...GENERAL])].filter((q) => !asked.has(q.toLowerCase())).slice(0, 3)

  const looking = asking?.chat === openId // the question being looked up belongs to this conversation
  const empty = !turns.length && !looking
  return (
    <div className="chat">
    <History chats={chats} openId={openId} working={working} open={show} start={start} change={change} archive={archive} remove={remove} />
    <section className="ask">
      {empty && (
        <div className="opening">
          <h1>Ask the annual report. See the page it answers from.</h1>
          <dl>
            {STARTERS.map(([kind, question]) => (
              <div key={kind}>
                <dt>{kind}</dt>
                <dd><button type="button" onClick={() => send(question)} disabled={problem !== ''}>{question}</button></dd>
              </div>
            ))}
          </dl>
        </div>
      )}
      <div className="turns">
        {turns.map((turn) => {
          const place = waiting.findIndex((w) => w.id === turn.id)
          return <Guard key={turn.id} what="This answer"><Turn turn={turn} openPage={openPage} place={place} modelProblem={modelProblem}
            summarise={(fresh) => summarise(turn.id, fresh)} cancel={() => cancel(turn.id)} retry={() => send(turn.question)} branch={() => branch(turn.id)} /></Guard>
        })}
        {looking && (
          <article className="turn">
            <h2>{asking.question}</h2>
            <div className="reply"><p className="waiting analyzing" role="status" aria-busy="true">Looking up the figures</p></div>
          </article>
        )}
        <div ref={end} />
        {turns.length > 0 && !asking && next.length > 0 && problem === '' && (
          <div className="next" role="group" aria-label="Ask next">
            <span>Ask next</span>
            {next.map((q) => <button type="button" key={q} onClick={() => send(q)}>{q}</button>)}
          </div>
        )}
      </div>
      <form className="composer" onSubmit={(e) => { e.preventDefault(); send(text) }}>
        {problem && <p className="notice">{problem} {!ready.length && <a href="#reports">Open Reports</a>}</p>}
        <div className="composer-row">
          <textarea ref={box} rows={2} value={text} maxLength={1000} aria-label="Your question" placeholder="Ask about profit, risk, capital, or try a what-if"
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(text) } }} />
          <button className="main-button" disabled={text.trim().length < 2 || asking || problem !== ''}>Ask</button>
        </div>
        {full && <p className="notice bad">This browser has no room for more conversations, so new ones will be lost when the page closes. Delete some old ones.</p>}
      </form>
    </section>
    </div>
  )
}

function Answer({ text, onCite, known }) {
  return (
    <div className="answer">
      <Markdown remarkPlugins={[remarkGfm]} components={{
        a: ({ href, children }) => {
          const id = href?.match(/^#cite-(.+)$/)?.[1]
          if (!id) return <span>{children}</span>
          return onCite && known(id)
            ? <button type="button" className="cite" onClick={() => onCite(id)} aria-label={id === 'F' ? 'Show the figures used' : `Open source ${id.slice(1)}`}>{id === 'F' ? 'figures' : id.slice(1)}</button>
            : null
        },
      }}>{onCite ? linkCitations(text) : uncited(text)}</Markdown>
    </div>
  )
}

/** The figures for a question, picked and calculated in Python. */
function QuickFigures({ quick, openPage }) {
  const [picked, setPicked] = useState('')
  const { items, notes } = quick
  const compared = items.some((i) => i.before)
  // One period for every row goes in the heading; otherwise each row names its own
  const shared = (side) => (items.length && items.every((i) => i[side] && i[side].period === items[0][side].period) ? items[0][side].period : '')
  const now = shared('now')
  const before = compared && shared('before')
  return (
    <>
      {notes.map((note) => <p className="hint" key={note}>{note}</p>)}
      {items.length > 0 && (
        <div className="quick">
          <table>
            <thead>
              <tr><th scope="col">Figure</th><th scope="col">{now || 'Now'}</th>{compared && <><th scope="col">{before || 'Before'}</th><th scope="col">Change</th></>}<th scope="col">Page</th></tr>
            </thead>
            <tbody>
              {items.map((i) => (
                <Fragment key={i.now.name}>
                <tr className={picked === i.now.name ? 'picked' : ''}>
                  <th scope="row">{i.before
                    ? <button type="button" className="link" aria-expanded={picked === i.now.name} title="Show the chart" onClick={() => setPicked(picked === i.now.name ? '' : i.now.name)}>{i.now.name}</button>
                    : i.now.name.replace('SCENARIO ', 'What if: ')}{i.now.note && !i.now.name.startsWith('SCENARIO') && <small>{i.now.note}</small>}</th>
                  <td className="number">{i.now.text}{!now && <small>{i.now.period}</small>}</td>
                  {compared && <><td className="number">{i.before ? <>{i.before.text}{!before && <small>{i.before.period}</small>}</> : <span className="none">n/a</span>}</td><td className="number">{i.change}</td></>}
                  <td><Sources sources={i.now.sources} openPage={openPage} /></td>
                </tr>
                {picked === i.now.name && i.before && <tr className="chart-row"><td colSpan={5}><Bars name={i.now.name} rows={[i.before, i.now]} openPage={openPage} /></td></tr>}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}

/** The main figure in one line, shown until the written answer is there. */
function Headline({ items }) {
  const main = items.find((i) => i.now.name === 'SCENARIO Profit after taxation') ?? items[0]
  if (!main) return <p>No figure in the reports table answers this directly. The answer will come from the report text.</p>
  const { now, before, change } = main
  return (
    <p className="headline">
      {now.name.replace('SCENARIO ', 'What if: ')}, {now.period}
      <strong>{now.text}</strong>
      {before && <small>{change ? `${change} from` : 'Before:'} {before.text}, {before.period}</small>}
    </p>
  )
}

/** Copies the figures (as columns a spreadsheet understands) and the written answer. */
function Copy({ turn }) {
  const [state, setState] = useState('Copy') // also the name of the button
  async function copy() {
    const { question, quick, result } = turn
    const rows = (quick?.items ?? []).map(({ now, before, change }) => [now.name, now.period, now.text, before?.period ?? '', before?.text ?? '', change].join('\t'))
    const answer = result && uncited(result.answer)
    try {
      await navigator.clipboard.writeText([question, rows.join('\n'), answer].filter(Boolean).join('\n\n'))
      setState('Copied')
    } catch {
      setState('Could not copy')
    }
    setTimeout(() => setState('Copy'), 2000)
  }
  return (
    <button type="button" className="icon-button" onClick={copy} aria-label={state} title={state}>
      <Icon name={{ Copied: 'done', 'Could not copy': 'failed' }[state] ?? 'copy'} />
    </button>
  )
}

/** The button with three dots: when the answer was written, and what else can be done with it. */
function More({ note, items }) {
  const [at, setAt] = useState(null) // where the button is, while its menu is open
  const wasOpen = useRef(false) // pressing the button of an open menu closes it, so the click must not open it again
  return (
    <>
      <button type="button" className="icon-button" aria-label="More actions" title="More actions" aria-haspopup="menu" aria-expanded={Boolean(at)}
        onPointerDown={() => { wasOpen.current = Boolean(at) }}
        onClick={(e) => { if (!wasOpen.current) setAt(e.currentTarget.getBoundingClientRect()); wasOpen.current = false }}><Icon name="more" /></button>
      {at && <Menu at={at} title="this answer" note={note} items={items} close={() => setAt(null)} />}
    </>
  )
}

const when = (iso) => new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

/** One question on the right and its answer on the left. Tables, citations and sources open below the answer. */
function Turn({ turn, openPage, place, modelProblem, summarise, cancel, retry, branch }) {
  const { question, quick, result, error, saved } = turn
  const [open, setOpen] = useState(false)
  const details = useRef(null)
  const id = `details-${turn.id}`
  const busy = place >= 0
  const written = !busy && result
  return (
    <article className="turn">
      <h2>{question}</h2>
      <div className={open ? 'reply open' : 'reply'}>
        {result?.understood && <p className="hint">Understood as: {result.understood}</p>}
        {written && <Written result={result} openPage={openPage} open={open} toFigures={() => details.current?.scrollIntoView({ block: 'nearest' })} />}
        {quick && !written && <Headline items={quick.items} />}
        {quick && !written && quick.notes.map((note) => <p className="hint" key={note}>{note}</p>)}
        {place === 0 && <p className="waiting analyzing" role="status" aria-busy="true">Analyzing</p>}
        {place > 0 && <p className="hint">Waiting for the question before it.</p>}
        {!busy && error && <p className="notice bad">{error} {!quick && <button type="button" className="plain" onClick={retry}>Ask again</button>}</p>}
        {!busy && quick && !result && modelProblem && <p className="hint">{modelProblem}</p>}
        {!result?.talk && <div className="turn-tools">
          {(written || quick?.items.length > 0) && (
            <button type="button" className="details-button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>{written ? 'Tables and sources' : 'Tables'}</button>
          )}
          {busy && <button type="button" className="plain" onClick={cancel}>{place ? 'Cancel' : 'Stop'}</button>}
          {!busy && (quick || result) && (
            <div className="icon-row">
              {quick && !result && <button type="button" className="icon-button" aria-label="Try again" title="Try again" disabled={modelProblem !== ''} onClick={() => summarise(false)}><Icon name="retry" /></button>}
              {(result || quick.items.length > 0) && <Copy turn={turn} />}
              {result && <More note={result.written_at && when(result.written_at)} items={[
                ...(modelProblem ? [] : [['Retry', '', () => summarise(true), 'retry']]),
                ['Branch in new chat', '', branch, 'branch'],
              ]} />}
            </div>
          )}
        </div>}
        {open && !result?.talk && (
          <div className="details" id={id} ref={details}>
            {quick && <QuickFigures quick={quick} openPage={openPage} />}
            {written && <Evidence result={result} openPage={openPage} />}
            {written && <p className="hint">{result.category}, {result.basis} figures. {saved ? 'Saved answer' : 'Written'}{result.written_by && ` by ${result.written_by}`}{result.written_at && `, ${when(result.written_at)}`}.</p>}
          </div>
        )}
      </div>
    </article>
  )
}

/** The model's answer and the warnings about it. Its citations show while the details are open. */
function Written({ result, openPage, open, toFigures }) {
  const passage = (id) => result.passages[Number(id.slice(1)) - 1]
  const cite = (id) => {
    const p = id !== 'F' && passage(id)
    if (p?.key) openPage({ key: p.key, page: p.page })
    else toFigures()
  }
  const doubt = result.checks.unsupported_numbers
  const warnings = result.checks.warnings ?? []
  return (
    <>
      <Answer text={result.answer} onCite={open ? cite : undefined} known={(id) => id === 'F' || Boolean(passage(id))} />
      {result.online_problem && <p className="hint">Written by the model on this computer, because Gemini did not answer: {result.online_problem}.</p>}
      {doubt.length > 0 && <p className="notice bad">Check {doubt.length > 1 ? 'these numbers' : 'this number'} before using {doubt.length > 1 ? 'them' : 'it'}: {doubt.join(', ')}. Not found in the reports.</p>}
      {warnings.length > 0 && (
        <div className="notice bad">
          Check before using this answer:
          <ul>{warnings.map((w) => <li key={w.kind + w.text} title={w.sentence}>{w.text}.</li>)}</ul>
        </div>
      )}
    </>
  )
}

/** What the answer is based on: its figures and the report passages. */
function Evidence({ result, openPage }) {
  const [raw, setRaw] = useState(false)
  return (
    <div className="evidence">
      <h3>Figures used in the answer</h3>
      {result.figures.length ? (
        <table>
          <tbody>
            {result.figures.map((f) => (
              <tr key={f.metric + f.period}>
                <th scope="row">{f.metric.replace('SCENARIO ', 'What if: ')}{f.note && <small>{f.note}</small>}</th>
                <td>{f.period}</td>
                <td className="number">{f.display}</td>
                <td><Sources sources={f.sources} openPage={openPage} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <p>This answer states no figure from the table.</p>}
      <h3>Passages given to the model</h3>
      <ol>
        {result.passages.map((p, i) => (
          <li key={i}>
            <button type="button" className="cite" disabled={!p.key} onClick={() => openPage({ key: p.key, page: p.page })}>{p.report}, p.{p.page}</button>
            <p>{p.text.split('\n').slice(1).join(' ').slice(0, 260)}</p>
          </li>
        ))}
      </ol>
      <button type="button" className="plain" aria-expanded={raw} onClick={() => setRaw(!raw)}>{raw ? 'Hide JSON' : 'View as JSON'}</button>
      {raw && <pre tabIndex={0}>{JSON.stringify(result, null, 2)}</pre>}
    </div>
  )
}
