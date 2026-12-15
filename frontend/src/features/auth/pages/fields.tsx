import type { ComponentProps } from 'react'

import { Input, Select } from '@/components/ui/input'
import { Field } from '@/features/crm/ui/form'

import { timeZones } from './time-zones'

type InputProps = Omit<ComponentProps<'input'>, 'value' | 'onChange'>

interface TextFieldProps extends InputProps {
  readonly label: string
  readonly value: string
  readonly onValue: (value: string) => void
  readonly error?: string | undefined
  readonly hint?: string | undefined
}

/** A labelled input of the account forms; the error sits next to the field (UI-02). */
export function TextField({
  label,
  value,
  onValue,
  error,
  hint,
  required,
  ...rest
}: TextFieldProps) {
  return (
    <Field label={label} required={required ?? false} error={error} hint={hint}>
      {(props) => (
        <Input
          {...rest}
          {...props}
          value={value}
          onChange={(e) => {
            onValue(e.target.value)
          }}
        />
      )}
    </Field>
  )
}

interface TimeZoneFieldProps {
  readonly label: string
  readonly value: string
  readonly onValue: (value: string) => void
  readonly error?: string | undefined
}

/** An IANA time zone from the browser's list (the API validates it again). */
export function TimeZoneField({ label, value, onValue, error }: TimeZoneFieldProps) {
  const zones = timeZones(value)
  return (
    <Field label={label} required error={error}>
      {(props) => (
        <Select
          {...props}
          value={value}
          onChange={(e) => {
            onValue(e.target.value)
          }}
        >
          {value ? null : <option value="">Choose a time zone</option>}
          {zones.map((zone) => (
            <option key={zone} value={zone}>
              {zone.replaceAll('_', ' ')}
            </option>
          ))}
        </Select>
      )}
    </Field>
  )
}
