/**
 * CAPTCHA integration point. Signup (AUTH-API-01), resending verification (AUTH-API-03)
 * and forgotten passwords (AUTH-API-08) need a `captcha_token`, but the CAPTCHA provider
 * is not chosen yet (HLD 18 item 6; LLD OQ7-1). Until it is, `captchaProvider` is `null`
 * and those forms explain that they cannot be sent. No provider script is loaded.
 */
export interface CaptchaProvider {
  /** A one-time token for the given action. */
  token(action: 'signup' | 'resend_verification' | 'forgot_password'): Promise<string>
}

export const captchaProvider: CaptchaProvider | null = null

export const CAPTCHA_UNAVAILABLE =
  'This form cannot be sent yet: the CAPTCHA provider has not been chosen (LLD OQ7-1).'
