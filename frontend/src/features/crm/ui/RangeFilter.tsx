import { useId, type ReactNode } from 'react'

import { Input, Select } from '@/components/ui/input'

import type { RangeView } from '../api/schemas'
import { formatDate } from '../format'
import { PERIODS, PERIOD_LABELS, type Period } from './range-params'

/** Date range for the dashboard and reports; custom ranges use two date inputs. */
export function RangeFilter({
  range,
  from,
  to,
  onChange,
  resolved,
  children,
}: {
  readonly range: Period
  readonly from: string
  readonly to: string
  readonly onChange: (changes: { range?: string; from?: string; to?: string }) => void
  /** The period the API actually used, shown for clarity. */
  readonly resolved?: RangeView | undefined
  /** Further filters, shown in the same row. */
  readonly children?: ReactNode
}) {
  const id = useId()
  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="flex flex-col gap-1">
        <label htmlFor={`${id}-range`} className="text-xs font-medium text-muted-foreground">
          Period
        </label>
        <Select
          id={`${id}-range`}
          value={range}
          onChange={(event) => {
            onChange({ range: event.target.value === 'this_month' ? '' : event.target.value })
          }}
          className="w-40"
        >
          {PERIODS.map((name) => (
            <option key={name} value={name}>
              {PERIOD_LABELS[name]}
            </option>
          ))}
        </Select>
      </div>
      {range === 'custom' ? (
        <>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-from`} className="text-xs font-medium text-muted-foreground">
              From
            </label>
            <Input
              id={`${id}-from`}
              type="date"
              value={from}
              max={to || undefined}
              onChange={(event) => {
                onChange({ from: event.target.value })
              }}
              className="w-40"
            />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-to`} className="text-xs font-medium text-muted-foreground">
              To
            </label>
            <Input
              id={`${id}-to`}
              type="date"
              value={to}
              min={from || undefined}
              onChange={(event) => {
                onChange({ to: event.target.value })
              }}
              className="w-40"
            />
          </div>
        </>
      ) : null}
      {children}
      {resolved ? (
        <p className="pb-2 text-xs text-muted-foreground">
          {formatDate(resolved.from)} – {formatDate(resolved.to)} ({resolved.timezone})
        </p>
      ) : null}
    </div>
  )
}
