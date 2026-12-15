import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

/*
 * Lightweight, dependency-free charts. Every chart states its numbers in text as well
 * (labels, legend counts, or a table elsewhere on the page), so colour is never the only
 * cue and screen readers get the same information.
 */

export function StatTile({
  label,
  value,
  detail,
  icon: Icon,
  tone = 'default',
}: {
  readonly label: string
  readonly value: string
  readonly detail?: ReactNode
  readonly icon?: LucideIcon
  readonly tone?: 'default' | 'good' | 'bad'
}) {
  return (
    <div className="rounded-xl border border-border bg-card px-4 py-4 shadow-surface sm:px-5">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-muted-foreground">{label}</p>
        {Icon ? <Icon aria-hidden="true" className="size-4 text-muted-foreground" /> : null}
      </div>
      <p
        className={cn(
          'mt-1.5 text-2xl font-semibold tracking-tight tabular-nums',
          tone === 'good'
            ? 'text-emerald-700'
            : tone === 'bad'
              ? 'text-red-700'
              : 'text-foreground',
        )}
      >
        {value}
      </p>
      {detail ? <p className="mt-0.5 text-xs text-muted-foreground">{detail}</p> : null}
    </div>
  )
}

export interface BarDatum {
  readonly key: string
  readonly label: string
  readonly value: number
  /** Text shown at the end of the bar; defaults to the value. */
  readonly display?: string
  readonly sub?: string
}

/** Horizontal bars, one series, labelled directly (no legend needed). */
export function BarList({
  data,
  label,
  barClassName = 'bg-primary',
}: {
  readonly data: readonly BarDatum[]
  readonly label: string
  readonly barClassName?: string
}) {
  const max = Math.max(1, ...data.map((d) => d.value))
  return (
    <ul aria-label={label} className="space-y-3">
      {data.map((d) => (
        <li key={d.key} title={`${d.label}: ${d.display ?? String(d.value)}`}>
          <div className="mb-1 flex items-baseline justify-between gap-3 text-sm">
            <span className="truncate text-foreground">{d.label}</span>
            <span className="shrink-0 font-medium text-foreground tabular-nums">
              {d.display ?? d.value}
              {d.sub ? (
                <span className="ml-1.5 text-xs font-normal text-muted-foreground">{d.sub}</span>
              ) : null}
            </span>
          </div>
          <div className="h-2 rounded-full bg-muted" aria-hidden="true">
            <div
              className={cn('h-2 rounded-full transition-[width]', barClassName)}
              style={{
                width: `${String(d.value === 0 ? 0 : Math.max(2, (d.value / max) * 100))}%`,
              }}
            />
          </div>
        </li>
      ))}
    </ul>
  )
}

export interface ColumnDatum {
  readonly key: string
  /** Under the column, for example "Dec". */
  readonly label: string
  readonly value: number
  /** Short text above the column. */
  readonly display: string
  /** Full text, shown on hover and read by screen readers. */
  readonly detail: string
}

/**
 * Vertical columns over time, one series. Every column carries its value, so there is no
 * value axis; the full figure appears on hover and in the list item's text.
 */
export function ColumnChart({
  data,
  label,
}: {
  readonly data: readonly ColumnDatum[]
  readonly label: string
}) {
  const max = Math.max(1, ...data.map((d) => d.value))
  return (
    <ol aria-label={label} className="flex h-52 items-stretch gap-2 border-b border-border pt-5">
      {data.map((d) => (
        <li key={d.key} className="group relative flex min-w-0 flex-1 flex-col justify-end">
          <span className="sr-only">{d.detail}</span>
          <span
            aria-hidden="true"
            className="mb-1 truncate text-center text-xs font-medium text-foreground tabular-nums"
          >
            {d.display}
          </span>
          <span
            aria-hidden="true"
            className="mx-auto block w-full max-w-6 rounded-t bg-primary transition-colors group-hover:bg-primary/80"
            style={{ height: `${String(d.value === 0 ? 0 : Math.max(2, (d.value / max) * 75))}%` }}
          />
          <span
            aria-hidden="true"
            className="absolute inset-x-0 -bottom-6 text-center text-xs text-muted-foreground"
          >
            {d.label}
          </span>
          <span
            aria-hidden="true"
            className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 hidden -translate-x-1/2 rounded-md bg-foreground px-2.5 py-1.5 text-xs whitespace-nowrap text-background shadow-raised group-first:left-0 group-first:translate-x-0 group-last:right-0 group-last:left-auto group-last:translate-x-0 group-hover:block"
          >
            {d.detail}
          </span>
        </li>
      ))}
    </ol>
  )
}

export interface Segment {
  readonly key: string
  readonly label: string
  readonly value: number
  readonly className: string
}

/** One stacked bar with a legend that carries every count (part-to-whole). */
export function SegmentBar({
  segments,
  label,
}: {
  readonly segments: readonly Segment[]
  readonly label: string
}) {
  const total = segments.reduce((sum, s) => sum + s.value, 0)
  return (
    <figure aria-label={label}>
      <div className="flex h-3 gap-0.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
        {total > 0
          ? segments
              .filter((s) => s.value > 0)
              .map((s) => (
                <div
                  key={s.key}
                  className={cn('h-full first:rounded-l-full last:rounded-r-full', s.className)}
                  style={{ width: `${String((s.value / total) * 100)}%` }}
                  title={`${s.label}: ${String(s.value)}`}
                />
              ))
          : null}
      </div>
      <figcaption>
        <ul className="mt-4 grid grid-cols-[repeat(auto-fill,minmax(9rem,1fr))] gap-x-5 gap-y-1.5 text-sm">
          {segments.map((s) => (
            <li key={s.key} className="flex items-center gap-2">
              <span
                aria-hidden="true"
                className={cn('size-2.5 shrink-0 rounded-sm', s.className)}
              />
              <span className="truncate text-muted-foreground">{s.label}</span>
              <span className="ml-auto font-medium text-foreground tabular-nums">{s.value}</span>
            </li>
          ))}
        </ul>
      </figcaption>
    </figure>
  )
}
