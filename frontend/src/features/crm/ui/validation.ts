import { z } from 'zod'

/** Client-side checks that mirror the API's limits; the API stays the authority. */
export const requiredText = (max: number, message: string) =>
  z.string().trim().min(1, message).max(max, `At most ${max.toLocaleString()} characters.`)

export const optionalText = (max: number) =>
  z.string().max(max, `At most ${max.toLocaleString()} characters.`)

export const optionalEmail = z
  .string()
  .trim()
  .max(254, 'At most 254 characters.')
  .refine((v) => v === '' || z.email().safeParse(v).success, 'Enter a valid email address.')

export const optionalPhone = z
  .string()
  .trim()
  .max(20, 'At most 20 characters.')
  .refine((v) => v === '' || /^[+\d][\d\s().-]{6,}$/.test(v), 'Enter a valid phone number.')

export const optionalUrl = z
  .string()
  .trim()
  .max(255, 'At most 255 characters.')
  .refine(
    (v) => v === '' || /^(https?:\/\/)?[\w-]+(\.[\w-]+)+(\/\S*)?$/i.test(v),
    'Enter a website such as example.com.',
  )

const MONEY = /^\d{1,12}(\.\d{1,2})?$/

export const requiredMoney = z
  .string()
  .trim()
  .min(1, 'Enter an amount.')
  .refine((v) => MONEY.test(v), 'Enter an amount such as 250000 or 250000.50.')

export const optionalMoney = z
  .string()
  .trim()
  .refine((v) => v === '' || MONEY.test(v), 'Enter an amount such as 250000 or 250000.50.')
