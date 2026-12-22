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
    <div className="mt-3 border-t border-slate-200 pt-2" aria-label="Sources">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Sources</p>
      <ul className="mt-1 space-y-1">
        {groupSources(citations).map((g) => (
          <li key={g.key}>
            <details className="group rounded-md bg-slate-50 px-2 py-1 text-sm">
              <summary className="cursor-pointer list-none text-slate-700">
                {g.label}
                <span className="ml-1 text-xs text-slate-400">v{g.version}</span>
              </summary>
              {g.snippets.map((s) => (
                <p key={s} className="mt-1 whitespace-pre-wrap text-xs text-slate-500">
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
