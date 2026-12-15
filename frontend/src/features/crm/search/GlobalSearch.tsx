import { Search, X } from 'lucide-react'
import { Popover } from 'radix-ui'
import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router'

import { Input } from '@/components/ui/input'

import { crmApi } from '../api/client'
import { fullName } from '../format'

/** UI-04 search rules (LLD 3.6, 7.9.3). */
export const SEARCH_MIN = 2
export const SEARCH_MAX = 100
export const SEARCH_DELAY_MS = 300
const PER_GROUP = 5

interface Hit {
  readonly id: string
  readonly label: string
  readonly detail: string | null
  readonly to: string
}

type GroupState =
  | { readonly status: 'loading' }
  | { readonly status: 'done'; readonly hits: readonly Hit[] }
  | { readonly status: 'failed' }

const GROUPS = [
  { key: 'leads', title: 'Leads' },
  { key: 'companies', title: 'Companies' },
  { key: 'contacts', title: 'Contacts' },
  { key: 'deals', title: 'Deals' },
] as const
type GroupKey = (typeof GROUPS)[number]['key']

/** Each group is one list endpoint with `q` and `page_size=5`; nothing is merged or re-ranked. */
const LOOKUPS: Readonly<Record<GroupKey, (q: string, signal: AbortSignal) => Promise<Hit[]>>> = {
  leads: async (q, signal) =>
    (await crmApi.leads.list({ q, page_size: PER_GROUP }, signal)).data.map((lead) => ({
      id: lead.id,
      label: fullName(lead),
      detail: lead.company_name,
      to: `/leads/${lead.id}`,
    })),
  companies: async (q, signal) =>
    (await crmApi.customers.list({ q, page_size: PER_GROUP }, signal)).data.map((company) => ({
      id: company.id,
      label: company.name,
      detail: null,
      to: `/companies/${company.id}`,
    })),
  contacts: async (q, signal) =>
    (await crmApi.contacts.list({ q, page_size: PER_GROUP }, signal)).data.map((contact) => ({
      id: contact.id,
      label: fullName(contact),
      detail: contact.customer?.label ?? null,
      to: `/contacts/${contact.id}`,
    })),
  deals: async (q, signal) =>
    (await crmApi.opportunities.list({ q, page_size: PER_GROUP }, signal)).data.map((deal) => ({
      id: deal.id,
      label: deal.name,
      detail: deal.customer?.label ?? null,
      to: `/deals/${deal.id}`,
    })),
}

const LOADING: GroupState = { status: 'loading' }

/**
 * Global search (FRD UI-04): visible leads, companies, contacts and deals by name, email,
 * phone and company name (the API decides the matching fields and the visibility). It
 * runs from 2 characters, 300 ms after typing stops. A new keystroke aborts the previous
 * calls, and one failed group shows its error alone. The text is kept in component state
 * only, never in the URL (it may be an email address or phone number).
 */
export function GlobalSearch() {
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [results, setResults] = useState<Readonly<Record<GroupKey, GroupState>> | null>(null)
  const listId = useId()
  const q = text.trim()
  const searchable = q.length >= SEARCH_MIN && q.length <= SEARCH_MAX

  useEffect(() => {
    if (!searchable) return undefined
    const controller = new AbortController()
    const timer = setTimeout(() => {
      setResults({ leads: LOADING, companies: LOADING, contacts: LOADING, deals: LOADING })
      for (const { key } of GROUPS) {
        LOOKUPS[key](q, controller.signal).then(
          (hits) => {
            if (!controller.signal.aborted) {
              setResults((current) => current && { ...current, [key]: { status: 'done', hits } })
            }
          },
          () => {
            if (!controller.signal.aborted) {
              setResults((current) => current && { ...current, [key]: { status: 'failed' } })
            }
          },
        )
      }
    }, SEARCH_DELAY_MS)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [q, searchable])

  const close = () => {
    setOpen(false)
  }
  const clear = () => {
    setText('')
    setResults(null)
  }

  return (
    <Popover.Root open={open && searchable} onOpenChange={setOpen}>
      <Popover.Anchor asChild>
        <div role="search" className="relative w-full max-w-xs">
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            type="search"
            aria-label="Search leads, companies, contacts and deals"
            aria-controls={listId}
            placeholder="Search…"
            autoComplete="off"
            maxLength={SEARCH_MAX}
            className="pr-8 pl-8"
            value={text}
            onChange={(event) => {
              setText(event.target.value)
              setOpen(true)
            }}
            onFocus={() => {
              setOpen(true)
            }}
            onKeyDown={(event) => {
              if (event.key === 'Escape') clear()
            }}
          />
          {text ? (
            <button
              type="button"
              aria-label="Clear search"
              className="absolute top-1/2 right-2 -translate-y-1/2 rounded-sm text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              onClick={clear}
            >
              <X aria-hidden="true" className="size-4" />
            </button>
          ) : null}
        </div>
      </Popover.Anchor>
      <Popover.Portal>
        <Popover.Content
          id={listId}
          align="start"
          collisionPadding={16}
          sideOffset={6}
          aria-label="Search results"
          onOpenAutoFocus={(event) => {
            event.preventDefault() // keep typing in the box
          }}
          className="z-50 max-h-[70dvh] w-[min(28rem,calc(100vw-2rem))] overflow-y-auto rounded-xl border border-border bg-card p-2 text-sm shadow-raised"
        >
          {GROUPS.map(({ key, title }) => (
            <ResultGroup key={key} title={title} state={results?.[key] ?? LOADING} onPick={close} />
          ))}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

function ResultGroup({
  title,
  state,
  onPick,
}: {
  readonly title: string
  readonly state: GroupState
  readonly onPick: () => void
}) {
  const headingId = useId()
  return (
    <section aria-labelledby={headingId} className="py-1">
      <h2
        id={headingId}
        className="px-2 py-1 text-[0.6875rem] font-semibold tracking-wide text-muted-foreground uppercase"
      >
        {title}
      </h2>
      {state.status === 'loading' ? (
        <p className="px-2 py-1 text-muted-foreground">Searching…</p>
      ) : state.status === 'failed' ? (
        <p role="alert" className="px-2 py-1 text-destructive">
          {title} could not be searched. Try again.
        </p>
      ) : state.hits.length === 0 ? (
        <p className="px-2 py-1 text-muted-foreground">No matches</p>
      ) : (
        <ul>
          {state.hits.map((hit) => (
            <li key={hit.id}>
              <Link
                to={hit.to}
                onClick={onPick}
                className="flex flex-col rounded-md px-2 py-1.5 hover:bg-muted focus-visible:bg-muted focus-visible:outline-none"
              >
                <span className="font-medium text-foreground">{hit.label}</span>
                {hit.detail ? (
                  <span className="text-xs text-muted-foreground">{hit.detail}</span>
                ) : null}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
