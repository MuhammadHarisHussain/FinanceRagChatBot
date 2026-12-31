import { useEffect, useRef, useState } from 'react'

const KEY = 'ubl-chats'
const withIds = (turns) => turns.map((t) => ({ id: crypto.randomUUID(), ...t }))

/** A conversation is { id, title, at, turns, pinned, unread, archived }. They stay in this browser only. */
export function loadChats() {
  try {
    const chats = JSON.parse(localStorage.getItem(KEY))
    if (Array.isArray(chats)) return chats
    // Before there was a history, one conversation was kept under another name
    const turns = withIds(JSON.parse(localStorage.getItem('ubl-chat')) ?? [])
    return turns.length ? [{ id: crypto.randomUUID(), title: turns[0].question, at: Date.now(), turns }] : []
  } catch { return [] }
}

/** Returns false if the browser has no room left. */
export function saveChats(chats) {
  try {
    const text = JSON.stringify(chats)
    if (text !== localStorage.getItem(KEY)) localStorage.setItem(KEY, text)
    localStorage.removeItem('ubl-chat')
    return true
  } catch { return false }
}

/** Another window of the app changed the conversations. */
export function onOtherWindow(change) {
  const listen = (e) => { if (e.key === KEY && e.newValue) change(loadChats()) }
  addEventListener('storage', listen)
  return () => removeEventListener('storage', listen)
}

const day = (at) => {
  const date = new Date(at)
  const today = date.toDateString() === new Date().toDateString()
  return date.toLocaleString(undefined, today ? { hour: '2-digit', minute: '2-digit' } : { day: 'numeric', month: 'short', year: 'numeric' })
}

const SHAPES = {
  panel: 'M3 5.5A1.5 1.5 0 0 1 4.5 4h11A1.5 1.5 0 0 1 17 5.5v9a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 3 14.5zM7.5 4v12',
  plus: 'M10 4v12M4 10h12',
  copy: 'M8.5 7h7A1.5 1.5 0 0 1 17 8.5v7a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 7 15.5v-7A1.5 1.5 0 0 1 8.5 7zM13 7V4.5A1.5 1.5 0 0 0 11.5 3h-7A1.5 1.5 0 0 0 3 4.5v7A1.5 1.5 0 0 0 4.5 13H7',
  done: 'M4 10.5l4 4 8-9',
  failed: 'M5 5l10 10M15 5L5 15',
  more: 'M4.5 10h.01M10 10h.01M15.5 10h.01',
  retry: 'M16.5 8A6.75 6.75 0 0 0 4.6 5.9L3 7.5M3 3.5v4h4M3.5 12a6.75 6.75 0 0 0 11.9 2.1L17 12.5M17 16.5v-4h-4',
  branch: 'M5.5 7v6M5.5 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM5.5 17a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM14.5 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM14.5 7v1a2.5 2.5 0 0 1-2.5 2.5H8A2.5 2.5 0 0 0 5.5 13',
  search: 'M8.75 14.5a5.75 5.75 0 1 0 0-11.5 5.75 5.75 0 0 0 0 11.5zM13 13l4 4',
}
export const Icon = ({ name }) => <svg className={`icon icon-${name}`} viewBox="0 0 20 20" aria-hidden="true"><path d={SHAPES[name]} /></svg>

/** Looks in the name, the questions and the written answers. */
const matches = (chat, words) => {
  const text = [chat.title, ...chat.turns.flatMap((t) => [t.question, t.result?.answer])].join(' ').toLowerCase()
  return words.every((w) => text.includes(w))
}

/** The title as a text box. Enter or clicking away keeps the new name, Escape the old one. */
function Rename({ title, done }) {
  const [text, setText] = useState(title)
  const over = useRef(false) // closing the box also takes the focus away, which must not save again
  const finish = (name) => { if (!over.current) { over.current = true; done(name.trim() || title) } }
  return (
    <input className="rename" value={text} maxLength={100} aria-label="Conversation name" autoFocus onFocus={(e) => e.target.select()}
      onChange={(e) => setText(e.target.value)} onBlur={() => finish(text)}
      onKeyDown={(e) => {
        if (e.nativeEvent.isComposing) return
        if (e.key === 'Enter') finish(text)
        if (e.key === 'Escape') finish(title)
      }} />
  )
}

/** A menu of actions. `items` holds [name, key, action, icon], or null for a line between them. `note` is a line of text above them. */
export function Menu({ at, title, note, items, close }) {
  const box = useRef(null)
  useEffect(() => {
    const menu = box.current
    menu.showPopover() // above everything, and closes with Escape or a click elsewhere
    const { width, height } = menu.getBoundingClientRect()
    menu.style.left = `${Math.max(8, Math.min(at.left, innerWidth - width - 8))}px`
    menu.style.top = `${at.bottom + height + 12 > innerHeight ? Math.max(8, at.top - height - 4) : at.bottom + 4}px`
    menu.querySelector('button').focus({ preventScroll: true })
    const hide = () => menu.hidePopover()
    addEventListener('scroll', hide, true)
    addEventListener('resize', hide)
    return () => { removeEventListener('scroll', hide, true); removeEventListener('resize', hide) }
  }, [at])
  const run = (action) => { box.current.hidePopover(); close(); action() }
  function key(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return
    const buttons = [...box.current.querySelectorAll('button')]
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key]
    const item = items.find((i) => i && (i[1].toLowerCase() === e.key.toLowerCase() || (i[1] === 'Backspace' && e.key === 'Delete')))
    if (!step && !item) return
    e.preventDefault()
    if (step) buttons.at((buttons.indexOf(document.activeElement) + step) % buttons.length).focus()
    else run(item[2])
  }
  return (
    <div ref={box} popover="auto" role="menu" className="menu" aria-label={`Actions for ${title}`} onKeyDown={key} onToggle={(e) => { if (e.newState === 'closed') close() }}>
      {note && <p>{note}</p>}
      {items.map((item, i) => (item
        ? <button key={item[0]} type="button" role="menuitem" className={item[0] === 'Delete' ? 'danger' : ''} onClick={() => run(item[2])}><span>{item[3] && <Icon name={item[3]} />}{item[0]}</span>{item[1] && <kbd>{item[1]}</kbd>}</button>
        : <hr key={i} />))}
    </div>
  )
}

/** The sidebar. On a narrow page the list opens with a button. */
export default function History({ chats, openId, working, open, start, change, archive, remove }) {
  const [shown, setShown] = useState(false)
  const [menu, setMenu] = useState(null) // { id, at }: whose menu is open, and where its button is
  const [renaming, setRenaming] = useState('')
  const [asking, setAsking] = useState('') // the conversation about to be deleted
  const wasOpen = useRef(false) // pressing the button of an open menu closes it, so the click must not open it again
  const pick = (action) => { action(); setShown(false); setAsking('') }
  const [query, setQuery] = useState(null) // null while the search box is closed
  const [slim, setSlim] = useState(() => localStorage.getItem('ubl-sidebar') === 'slim')
  const fold = (on) => { setSlim(on); try { localStorage.setItem('ubl-sidebar', on ? 'slim' : 'wide') } catch { /* storage off */ } }
  const search = () => { fold(false); setShown(true); setQuery('') }

  const sorted = [...chats].sort((a, b) => b.at - a.at)
  const words = (query ?? '').toLowerCase().split(/\s+/).filter(Boolean)
  const found = words.length ? sorted.filter((c) => matches(c, words)) : null
  const pinned = sorted.filter((c) => c.pinned && !c.archived)
  const recent = sorted.filter((c) => !c.pinned && !c.archived)
  const archived = sorted.filter((c) => c.archived)

  const actions = (chat) => [
    ...(chat.archived ? [] : [[chat.pinned ? 'Unpin' : 'Pin', 'P', () => change(chat.id, { pinned: !chat.pinned })]]),
    [chat.unread ? 'Mark as read' : 'Mark as unread', 'U', () => change(chat.id, { unread: !chat.unread })],
    ['Rename', 'R', () => { setAsking(''); setRenaming(chat.id) }],
    null,
    [chat.archived ? 'Unarchive' : 'Archive', 'A', () => archive(chat.id, !chat.archived)],
    ['Delete', 'Backspace', () => { setRenaming(''); setAsking(chat.id) }],
  ]

  const row = (chat) => (
    <li key={chat.id} className={chat.id === openId ? 'current' : ''}>
      {asking === chat.id ? (
        <div className="confirm" role="group" aria-label={`Delete ${chat.title}`}>
          <span>Delete this conversation?</span>
          <button type="button" className="plain danger" autoFocus onClick={() => pick(() => remove(chat.id))}>Delete</button>
          <button type="button" className="plain" onClick={() => setAsking('')}>Keep</button>
        </div>
      ) : renaming === chat.id ? (
        <Rename title={chat.title} done={(title) => { change(chat.id, { title }); setRenaming('') }} />
      ) : (
        <>
          <button type="button" className={chat.unread ? 'chat-link unread' : 'chat-link'} aria-current={chat.id === openId ? 'true' : undefined} title={chat.title} onClick={() => pick(() => { open(chat.id); setQuery(null) })}>
            <span>{chat.title}</span>
            <small>{chat.unread && <b>Unread, </b>}{working.has(chat.id) ? 'Analyzing' : `${day(chat.at)}, ${chat.turns.length} ${chat.turns.length === 1 ? 'question' : 'questions'}`}</small>
          </button>
          <button type="button" className="chat-more" aria-label={`Actions for ${chat.title}`} aria-haspopup="menu" aria-expanded={menu?.id === chat.id} title="More"
            onPointerDown={() => { wasOpen.current = menu?.id === chat.id }}
            onClick={(e) => { if (!wasOpen.current) setMenu({ id: chat.id, at: e.currentTarget.getBoundingClientRect() }); wasOpen.current = false }}>⋯</button>
        </>
      )}
    </li>
  )
  const target = menu && chats.find((c) => c.id === menu.id)

  return (
    <aside className={`history${shown ? ' shown' : ''}${slim ? ' slim' : ''}`} aria-label="Conversations">
      <div className="history-tools">
        <button type="button" className="tool panel-toggle" aria-expanded={!slim} aria-label={slim ? 'Show the sidebar' : 'Hide the sidebar'} title={slim ? 'Show the sidebar' : 'Hide the sidebar'} onClick={() => fold(!slim)}><Icon name="panel" /></button>
        <button type="button" className="tool" title="New conversation" onClick={() => pick(() => { start(); setQuery(null) })}><Icon name="plus" /><span>New</span></button>
        {query === null
          ? <button type="button" className="tool" title="Search conversations" onClick={search}><Icon name="search" /><span>Search</span></button>
          : <div className="search"><Icon name="search" /><input value={query} autoFocus aria-label="Search conversations" placeholder="Search" onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => { if (e.key === 'Escape') setQuery(null) }} />
            <button type="button" className="chat-more" aria-label="Close search" title="Close search" onClick={() => setQuery(null)}>×</button></div>}
        <button type="button" className="plain history-toggle" aria-expanded={shown} onClick={() => setShown(!shown)}>{shown ? 'Hide history' : `History (${chats.length})`}</button>
      </div>
      <div className="history-list">
        {found ? (found.length ? <ul>{found.map(row)}</ul> : <p className="hint" role="status">No conversation matches.</p>) : <>
          {pinned.length > 0 && <details open><summary>Pinned</summary><ul>{pinned.map(row)}</ul></details>}
          {recent.length > 0 && <details open><summary>Recent</summary><ul>{recent.map(row)}</ul></details>}
          {!chats.length && <p className="hint">Your conversations will be listed here.</p>}
          {archived.length > 0 && <details><summary>Archived ({archived.length})</summary><ul>{archived.map(row)}</ul></details>}
        </>}
      </div>
      {target && <Menu key={target.id} at={menu.at} title={target.title} items={actions(target)} close={() => setMenu(null)} />}
    </aside>
  )
}
