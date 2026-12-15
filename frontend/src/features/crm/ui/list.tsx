import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Inbox,
  Search,
  X,
} from 'lucide-react'
import { useEffect, useId, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'

import { Button } from '@/components/ui/button'
import { Input, Select } from '@/components/ui/input'
import type { PageMeta } from '@/lib/api/contract'
import { cn } from '@/lib/utils'

import { Skeleton } from '@/features/demo/components'

export interface Column<T> {
  readonly key: string
  readonly header: string
  readonly cell: (row: T) => ReactNode
  /** API sort field; the header becomes a sort button. */
  readonly sortKey?: string
  readonly className?: string
}

/** Row checkboxes for bulk changes on the current page. */
export interface RowSelection<T> {
  readonly ids: ReadonlySet<string>
  readonly onChange: (ids: ReadonlySet<string>) => void
  /** Names a row for its checkbox, for example the lead's name. */
  readonly rowLabel: (row: T) => string
}

interface DataTableProps<T extends { readonly id: string }> {
  readonly label: string
  readonly columns: readonly Column<T>[]
  readonly rows: readonly T[] | undefined
  readonly loading?: boolean
  /** Fades the rows while a new page or filter loads over the current one. */
  readonly refreshing?: boolean
  readonly rowHref?: (row: T) => string
  readonly sort?: string
  readonly onSort?: (sort: string) => void
  readonly empty?: ReactNode
  readonly selection?: RowSelection<T> | undefined
}

/**
 * A data table. Rows with `rowHref` open on click; each also has a real link in its first
 * cell, so keyboard and screen-reader users navigate the usual way.
 */
export function DataTable<T extends { readonly id: string }>({
  label,
  columns,
  rows,
  loading = false,
  refreshing = false,
  rowHref,
  sort,
  onSort,
  empty,
  selection,
}: DataTableProps<T>) {
  const navigate = useNavigate()
  if (loading && !rows) return <TableSkeleton columns={columns.length} />
  if (rows?.length === 0) {
    return <>{empty ?? <EmptyState title="Nothing to show" />}</>
  }
  return (
    <div className="relative overflow-x-auto rounded-xl border border-border bg-card shadow-surface">
      <table
        className={cn('w-full text-sm transition-opacity', refreshing && 'opacity-60')}
        aria-label={label}
        aria-busy={refreshing}
      >
        <thead className="border-b border-border bg-muted/50 text-left">
          <tr>
            {selection ? (
              <th scope="col" className="w-10 py-2.5 pl-4">
                <SelectAll rows={rows ?? []} selection={selection} />
              </th>
            ) : null}
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={cn(
                  'px-4 py-2.5 text-xs font-medium tracking-wide whitespace-nowrap text-muted-foreground uppercase',
                  column.className,
                )}
                aria-sort={sortState(sort, column.sortKey)}
              >
                {column.sortKey && onSort ? (
                  <SortButton
                    label={column.header}
                    field={column.sortKey}
                    sort={sort}
                    onSort={onSort}
                  />
                ) : (
                  column.header
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {(rows ?? []).map((row) => (
            <tr
              key={row.id}
              className={cn(
                rowHref && 'cursor-pointer transition-colors hover:bg-accent/40',
                selection?.ids.has(row.id) && 'bg-accent/50',
              )}
              onClick={
                rowHref
                  ? (event) => {
                      if ((event.target as HTMLElement).closest('a,button,input,select,label'))
                        return
                      void navigate(rowHref(row))
                    }
                  : undefined
              }
            >
              {selection ? (
                <td className="py-3 pl-4 align-middle">
                  <input
                    type="checkbox"
                    aria-label={`Select ${selection.rowLabel(row)}`}
                    checked={selection.ids.has(row.id)}
                    onChange={(event) => {
                      const next = new Set(selection.ids)
                      if (event.target.checked) next.add(row.id)
                      else next.delete(row.id)
                      selection.onChange(next)
                    }}
                    className="block size-4 accent-primary"
                  />
                </td>
              ) : null}
              {columns.map((column) => (
                <td key={column.key} className={cn('px-4 py-3 align-middle', column.className)}>
                  {column.cell(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SelectAll<T extends { readonly id: string }>({
  rows,
  selection,
}: {
  readonly rows: readonly T[]
  readonly selection: RowSelection<T>
}) {
  const chosen = rows.filter((row) => selection.ids.has(row.id)).length
  return (
    <input
      type="checkbox"
      aria-label="Select all on this page"
      checked={rows.length > 0 && chosen === rows.length}
      ref={(input) => {
        if (input) input.indeterminate = chosen > 0 && chosen < rows.length
      }}
      onChange={(event) => {
        selection.onChange(new Set(event.target.checked ? rows.map((row) => row.id) : []))
      }}
      className="block size-4 accent-primary"
    />
  )
}

function sortState(
  sort: string | undefined,
  field: string | undefined,
): 'ascending' | 'descending' | undefined {
  if (!sort || !field) return undefined
  if (sort === field) return 'ascending'
  if (sort === `-${field}`) return 'descending'
  return undefined
}

function SortButton({
  label,
  field,
  sort,
  onSort,
}: {
  readonly label: string
  readonly field: string
  readonly sort: string | undefined
  readonly onSort: (sort: string) => void
}) {
  const state = sortState(sort, field)
  const Icon = state === 'ascending' ? ArrowUp : state === 'descending' ? ArrowDown : ArrowUpDown
  return (
    <button
      type="button"
      onClick={() => {
        onSort(state === 'ascending' ? `-${field}` : field)
      }}
      className="inline-flex items-center gap-1 rounded uppercase hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
    >
      {label}
      <Icon aria-hidden="true" className={cn('size-3.5', !state && 'opacity-50')} />
      <span className="sr-only">
        {state ? `, sorted ${state}. Change sort order` : ', sort by this column'}
      </span>
    </button>
  )
}

export function TableSkeleton({
  columns = 5,
  rows = 6,
}: {
  readonly columns?: number
  readonly rows?: number
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-busy="true"
      className="rounded-xl border border-border bg-card p-4 shadow-surface"
    >
      <span className="sr-only">Loading…</span>
      <div className="space-y-3">
        {Array.from({ length: rows }, (_, row) => (
          <div key={row} className="flex gap-4">
            {Array.from({ length: columns }, (_, col) => (
              <Skeleton key={col} className="h-5 flex-1" />
            ))}
          </div>
        ))}
      </div>
    </div>
  )
}

export function EmptyState({
  title,
  description,
  action,
  icon: Icon = Inbox,
}: {
  readonly title: string
  readonly description?: string
  readonly action?: ReactNode
  readonly icon?: typeof Inbox
}) {
  return (
    <div className="flex flex-col items-center rounded-xl border border-dashed border-border bg-card px-6 py-12 text-center">
      <span
        aria-hidden="true"
        className="mb-4 grid size-10 place-items-center rounded-full bg-accent text-accent-foreground"
      >
        <Icon className="size-5" />
      </span>
      <p className="font-medium text-foreground">{title}</p>
      {description ? (
        <p className="mt-1 max-w-md text-sm text-muted-foreground">{description}</p>
      ) : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  )
}

export function Pagination({
  meta,
  onPage,
  noun,
}: {
  readonly meta: PageMeta | undefined
  readonly onPage: (page: number) => void
  readonly noun: string
}) {
  if (!meta || meta.total_items === 0) return null
  const first = (meta.page - 1) * meta.page_size + 1
  const last = Math.min(meta.page * meta.page_size, meta.total_items)
  return (
    <nav
      aria-label={`${noun} pages`}
      className="mt-4 flex flex-col items-center justify-between gap-3 text-sm text-muted-foreground sm:flex-row"
    >
      <p>
        Showing {first}–{last} of {meta.total_items} {noun}
      </p>
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={meta.page <= 1}
          onClick={() => {
            onPage(meta.page - 1)
          }}
        >
          <ChevronLeft aria-hidden="true" />
          Previous
        </Button>
        <span aria-current="page">
          Page {meta.page} of {Math.max(meta.total_pages, 1)}
        </span>
        <Button
          variant="outline"
          size="sm"
          disabled={meta.page >= meta.total_pages}
          onClick={() => {
            onPage(meta.page + 1)
          }}
        >
          Next
          <ChevronRight aria-hidden="true" />
        </Button>
      </div>
    </nav>
  )
}

const SEARCH_DELAY_MS = 300

/** Search box; reports its text after a short pause. The API ignores fewer than 2 characters. */
export function SearchBox({
  value,
  onChange,
  label,
}: {
  readonly value: string
  readonly onChange: (value: string) => void
  readonly label: string
}) {
  const [text, setText] = useState(value)
  const [lastValue, setLastValue] = useState(value)
  if (value !== lastValue) {
    // The URL changed from outside (back button, "clear filters"): follow it.
    setLastValue(value)
    setText(value)
  }

  useEffect(() => {
    if (text === value) return undefined
    const timer = window.setTimeout(() => {
      onChange(text.trim())
    }, SEARCH_DELAY_MS)
    return () => {
      window.clearTimeout(timer)
    }
  }, [text, value, onChange])

  return (
    <div className="relative w-full sm:w-72">
      <Search
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
      />
      <Input
        type="search"
        aria-label={label}
        placeholder={label}
        value={text}
        maxLength={100}
        onChange={(event) => {
          setText(event.target.value)
        }}
        className="pr-8 pl-9"
      />
      {text ? (
        <button
          type="button"
          aria-label="Clear search"
          onClick={() => {
            setText('')
            onChange('')
          }}
          className="absolute top-1/2 right-2 grid size-6 -translate-y-1/2 place-items-center rounded text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          <X aria-hidden="true" className="size-3.5" />
        </button>
      ) : null}
    </div>
  )
}

export interface Option {
  readonly value: string
  readonly label: string
}

/** A labelled filter dropdown; the empty value means "all". */
export function FilterSelect({
  label,
  value,
  options,
  onChange,
  allLabel = 'All',
}: {
  readonly label: string
  readonly value: string
  readonly options: readonly Option[]
  readonly onChange: (value: string) => void
  readonly allLabel?: string
}) {
  const id = useId()
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {label}
      </label>
      <Select
        id={id}
        value={value}
        onChange={(event) => {
          onChange(event.target.value)
        }}
        className="w-full sm:w-44"
      >
        <option value="">{allLabel}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </Select>
    </div>
  )
}

/** A labelled "from … to" pair of date inputs; an empty side is open. */
export function FilterDates({
  label,
  from,
  to,
  onChange,
}: {
  readonly label: string
  readonly from: string
  readonly to: string
  readonly onChange: (changes: { readonly from: string; readonly to: string }) => void
}) {
  return (
    <fieldset className="flex min-w-0 flex-col gap-1">
      <legend className="mb-1 text-xs font-medium text-muted-foreground">{label}</legend>
      <div className="flex items-center gap-1.5">
        <Input
          type="date"
          aria-label={`${label} from`}
          value={from}
          max={to || undefined}
          onChange={(event) => {
            onChange({ from: event.target.value, to })
          }}
          className="w-full sm:w-36"
        />
        <span aria-hidden="true" className="text-muted-foreground">
          –
        </span>
        <Input
          type="date"
          aria-label={`${label} to`}
          value={to}
          min={from || undefined}
          onChange={(event) => {
            onChange({ from, to: event.target.value })
          }}
          className="w-full sm:w-36"
        />
      </div>
    </fieldset>
  )
}

/** The row of search and filters above a list. */
export function Toolbar({
  children,
  onClear,
}: {
  readonly children: ReactNode
  readonly onClear?: (() => void) | undefined
}) {
  return (
    <div className="mb-4 flex flex-col gap-3 rounded-xl border border-border bg-card p-4 shadow-surface sm:flex-row sm:flex-wrap sm:items-end">
      {children}
      {onClear ? (
        <Button variant="ghost" size="sm" onClick={onClear} className="sm:ml-auto">
          <X aria-hidden="true" />
          Clear filters
        </Button>
      ) : null}
    </div>
  )
}
