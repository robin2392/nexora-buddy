import type { Citation } from '../types'

export function citationLabel(c: Citation): string {
  return `${c.document_name}${c.page != null ? `, page ${c.page}` : ''}`
}

/** One row per document and page, even if several excerpts from it were used. */
function groupSources(citations: Citation[]): { key: string; label: string; version: string; snippets: string[] }[] {
  const groups = new Map<string, { key: string; label: string; version: string; snippets: string[] }>()
  for (const c of citations) {
    const key = `${c.document_id}|${c.page ?? ''}`
    const group = groups.get(key) ?? { key, label: citationLabel(c), version: c.version, snippets: [] }
    if (c.snippet && !group.snippets.includes(c.snippet)) group.snippets.push(c.snippet)
    groups.set(key, group)
  }
  return [...groups.values()]
}

export default function CitationList({ citations }: { citations: Citation[] }) {
  if (citations.length === 0) return null
  return (
    <div className="mt-3 border-t border-line pt-3" aria-label="Sources">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">Sources</p>
      <ul className="mt-2 space-y-1.5">
        {groupSources(citations).map((g) => (
          <li key={g.key}>
            <details className="group rounded-control border border-line bg-canvas px-3 py-1.5 text-sm transition-colors open:bg-surface">
              <summary className="cursor-pointer list-none text-ink marker:content-none">
                {g.label}
                <span className="ml-1.5 text-xs text-muted">v{g.version}</span>
              </summary>
              {g.snippets.map((s) => (
                <p key={s} className="mt-1.5 whitespace-pre-wrap border-l-2 border-brand-soft pl-2.5 text-xs leading-relaxed text-muted">
                  {s}
                </p>
              ))}
            </details>
          </li>
        ))}
      </ul>
    </div>
  )
}
