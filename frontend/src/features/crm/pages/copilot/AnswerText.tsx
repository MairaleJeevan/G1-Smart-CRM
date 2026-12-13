/**
 * Renders AI text in the server's grammar (LLD 6.11.5): paragraphs, one level of `- ` or
 * `1. ` lists, `**bold**` and `[[n]]` record references. Everything else is literal text.
 *
 * No HTML is ever produced from AI text: every piece is a React text node (escaped by
 * React), and a reference becomes a link only through `RecordLinkView`, which opens a
 * record only when the API marked it visible. An unknown `[[n]]` stays as literal text.
 */
import { Fragment, type ReactNode } from 'react'

import type { RecordLink } from '../../api/schemas'
import { RecordLinkView } from '../../ui/badges'
import { parseBlocks } from './answer-grammar'

const INLINE = /\*\*(.+?)\*\*|\[\[(\d{1,3})\]\]/g

function Inline({ text, links }: { readonly text: string; readonly links: readonly RecordLink[] }) {
  const out: ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(INLINE)) {
    const start = match.index
    if (start > last) out.push(text.slice(last, start))
    const [whole, bold, ref] = match
    if (bold !== undefined) {
      out.push(
        <strong key={start} className="font-semibold text-foreground">
          {bold}
        </strong>,
      )
    } else {
      const link = ref ? links[Number(ref) - 1] : undefined
      out.push(
        link ? (
          <RecordLinkView key={start} link={link} showType={false} />
        ) : (
          <Fragment key={start}>{whole}</Fragment>
        ),
      )
    }
    last = start + whole.length
  }
  if (last < text.length) out.push(text.slice(last))
  return <>{out}</>
}

export function AnswerText({
  text,
  links,
}: {
  readonly text: string
  readonly links: readonly RecordLink[]
}) {
  return (
    <div className="flex flex-col gap-3 text-sm leading-relaxed text-foreground">
      {parseBlocks(text).map((block, index) => {
        if (block.kind === 'paragraph') {
          return (
            <p key={index}>
              {block.lines.map((line, i) => (
                <Fragment key={i}>
                  {i > 0 ? <br /> : null}
                  <Inline text={line} links={links} />
                </Fragment>
              ))}
            </p>
          )
        }
        const items = block.items.map((item, i) => (
          <li key={i}>
            <Inline text={item} links={links} />
          </li>
        ))
        return block.kind === 'bullets' ? (
          <ul key={index} className="ml-5 list-disc space-y-1">
            {items}
          </ul>
        ) : (
          <ol key={index} className="ml-5 list-decimal space-y-1">
            {items}
          </ol>
        )
      })}
    </div>
  )
}
