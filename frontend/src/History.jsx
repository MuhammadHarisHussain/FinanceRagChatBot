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

/** The actions for one conversation. `items` holds [name, key, action], or null for a line between them. */
function Menu({ at, title, items, close }) {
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
      {items.map((item, i) => (item
        ? <button key={item[0]} type="button" role="menuitem" className={item[0] === 'Delete' ? 'danger' : ''} onClick={() => run(item[2])}><span>{item[0]}</span><kbd>{item[1]}</kbd></button>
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

  const sorted = [...chats].sort((a, b) => b.at - a.at)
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
          <button type="button" className={chat.unread ? 'chat-link unread' : 'chat-link'} aria-current={chat.id === openId ? 'true' : undefined} title={chat.title} onClick={() => pick(() => open(chat.id))}>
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
    <aside className={shown ? 'history shown' : 'history'} aria-label="Conversations">
      <div className="history-tools">
        <button type="button" className="new-chat" onClick={() => pick(start)}>New conversation</button>
        <button type="button" className="plain history-toggle" aria-expanded={shown} onClick={() => setShown(!shown)}>{shown ? 'Hide history' : `History (${chats.length})`}</button>
      </div>
      <div className="history-list">
        {pinned.length > 0 && <><h2>Pinned</h2><ul>{pinned.map(row)}</ul></>}
        {pinned.length > 0 && recent.length > 0 && <h2>Recent</h2>}
        {recent.length > 0 && <ul>{recent.map(row)}</ul>}
        {!chats.length && <p className="hint">Your conversations will be listed here.</p>}
        {archived.length > 0 && <details><summary>Archived ({archived.length})</summary><ul>{archived.map(row)}</ul></details>}
      </div>
      {target && <Menu key={target.id} at={menu.at} title={target.title} items={actions(target)} close={() => setMenu(null)} />}
    </aside>
  )
}
