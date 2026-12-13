import { useState } from 'react'
import type { z } from 'zod'

import { fieldErrors } from '../api/hooks'

export type FormValues = Record<string, string | boolean>
type Errors = Readonly<Record<string, string>>
/** Literal initial values ('call', false) widen to string and boolean. */
type Widen<V> = { [K in keyof V]: V[K] extends boolean ? boolean : string }

/**
 * Small form state helper: string/boolean values, client validation with a Zod schema
 * and server field errors (ERR-01 `details[]`) shown next to the same fields.
 */
export function useForm<I extends FormValues>(initial: I | (() => I)) {
  type V = Widen<I>
  const [values, setValues] = useState<V>(initial as V | (() => V))
  const [errors, setErrors] = useState<Errors>({})

  function set<K extends keyof V>(name: K, value: V[K]) {
    setValues((current) => ({ ...current, [name]: value }))
    if (errors[name as string]) {
      setErrors((current) =>
        Object.fromEntries(Object.entries(current).filter(([key]) => key !== name)),
      )
    }
  }

  /** Props for a text input, select or textarea bound to `name`. */
  function text(name: keyof V & string) {
    return {
      name,
      value: String(values[name]),
      onChange: (event: { target: { value: string } }) => {
        set(name, event.target.value as V[typeof name])
      },
    }
  }

  /** Validates with `schema`; returns the parsed output, or null after showing errors. */
  function validate<S extends z.ZodType>(schema: S): z.infer<S> | null {
    const result = schema.safeParse(values)
    if (result.success) {
      setErrors({})
      return result.data
    }
    const next: Record<string, string> = {}
    for (const issue of result.error.issues) {
      const key = issue.path.join('.')
      next[key] ??= issue.message
    }
    setErrors(next)
    return null
  }

  /** Shows the field errors of a failed request; returns true when there were any. */
  function serverErrors(error: unknown, prefix = ''): boolean {
    const found = fieldErrors(error)
    const next: Record<string, string> = {}
    for (const [key, message] of Object.entries(found)) {
      next[prefix && key.startsWith(prefix) ? key.slice(prefix.length) : key] = message
    }
    setErrors(next)
    return Object.keys(next).length > 0
  }

  return { values, setValues, set, text, errors, setErrors, validate, serverErrors }
}
