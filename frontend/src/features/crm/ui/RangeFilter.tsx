import { useId } from 'react'

import { Input, Select } from '@/components/ui/input'

import { RANGE_NAMES, type RangeName, type RangeView } from '../api/schemas'
import { RANGE_LABELS, formatDate } from '../format'

/** Date range for the dashboard and reports; custom ranges use two date inputs. */
export function RangeFilter({
  range,
  from,
  to,
  onChange,
  resolved,
}: {
  readonly range: RangeName
  readonly from: string
  readonly to: string
  readonly onChange: (changes: { range?: string; from?: string; to?: string }) => void
  /** The period the API actually used, shown for clarity. */
  readonly resolved?: RangeView | undefined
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
          {RANGE_NAMES.map((name) => (
            <option key={name} value={name}>
              {RANGE_LABELS[name]}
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
      {resolved ? (
        <p className="pb-2 text-xs text-muted-foreground">
          {formatDate(resolved.from)} – {formatDate(resolved.to)} ({resolved.timezone})
        </p>
      ) : null}
    </div>
  )
}
