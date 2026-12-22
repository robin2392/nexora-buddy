import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { Citation } from '../types'
import CitationList from './CitationList'

const c = (over: Partial<Citation>): Citation => ({
  ref: 1, document_id: 'leave-policy', document_name: 'Leave Policy', page: 1, version: '3.0', chunk_index: 0, snippet: 'a', ...over,
})

describe('CitationList', () => {
  it('shows nothing without citations', () => {
    const { container } = render(<CitationList citations={[]} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('lists each document and page once, with no bracketed numbers', () => {
    render(
      <CitationList
        citations={[
          c({ ref: 1, chunk_index: 0, snippet: 'first excerpt' }),
          c({ ref: 3, chunk_index: 2, snippet: 'second excerpt' }),
          c({ ref: 2, document_id: 'wfh', document_name: 'Work From Home Policy', page: null, snippet: 'wfh excerpt' }),
        ]}
      />,
    )
    expect(screen.getAllByText(/Leave Policy, page 1/)).toHaveLength(1)
    expect(screen.getByText(/Work From Home Policy/)).toBeInTheDocument()
    expect(screen.getByText('first excerpt')).toBeInTheDocument()
    expect(screen.getByText('second excerpt')).toBeInTheDocument()
    expect(screen.getByLabelText('Sources').textContent).not.toMatch(/\[\d+\]/)
  })
})
