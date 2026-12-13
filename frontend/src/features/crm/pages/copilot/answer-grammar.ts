/** The AI answer grammar (LLD 6.11.5): paragraphs and one level of `- ` or `1. ` lists. */

export type Block =
  | { readonly kind: 'paragraph'; readonly lines: readonly string[] }
  | { readonly kind: 'bullets' | 'numbers'; readonly items: readonly string[] }

const BULLET = /^\s*[-*]\s+(.*)$/
const NUMBER = /^\s*\d{1,3}[.)]\s+(.*)$/

type Line =
  | { readonly kind: 'paragraph'; readonly text: string }
  | { readonly kind: 'bullets' | 'numbers'; readonly text: string }

function classify(line: string): Line {
  const bullet = BULLET.exec(line)
  if (bullet) return { kind: 'bullets', text: bullet[1] ?? '' }
  const number = NUMBER.exec(line)
  if (number) return { kind: 'numbers', text: number[1] ?? '' }
  return { kind: 'paragraph', text: line.trim() }
}

/** Splits text into blocks; consecutive lines of the same kind form one block. */
export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = []
  for (const chunk of text.replace(/\r\n?/g, '\n').split(/\n{2,}/)) {
    let kind: Line['kind'] | null = null
    let texts: string[] = []
    const lines = chunk
      .split('\n')
      .filter((line) => line.trim() !== '')
      .map(classify)
    for (const [index, line] of lines.entries()) {
      kind ??= line.kind
      texts.push(line.text)
      const next = lines[index + 1]
      if (next?.kind !== kind) {
        blocks.push(kind === 'paragraph' ? { kind, lines: texts } : { kind, items: texts })
        kind = null
        texts = []
      }
    }
  }
  return blocks
}
