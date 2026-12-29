/** Links from a figure to the pages it came from. */
export default function Sources({ sources, openPage }) {
  return (
    <span className="sources">
      {sources.map((s) => (
        <button type="button" className="cite" key={s.report + s.page} disabled={!s.key} title={s.report}
          onClick={() => openPage({ key: s.key, page: s.page })}>p.{s.page}</button>
      ))}
    </span>
  )
}
