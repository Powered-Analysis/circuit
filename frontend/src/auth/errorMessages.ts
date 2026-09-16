export function toPlainEnglishAuthError(
  rawMessage: string,
  fallback = 'Something went wrong signing you in. Please try again.',
): string {
  const message = rawMessage.toLowerCase()

  if (message.includes('invalid login credentials')) {
    return 'Your email or password is incorrect.'
  }
  if (message.includes('email not confirmed')) {
    return 'Please verify your email before signing in. Check your inbox for the verification link.'
  }
  if (message.includes('already registered') || message.includes('user already exists')) {
    return 'An account with this email already exists. Try signing in instead.'
  }
  if (message.includes('password') && message.includes('character of each')) {
    return 'Your password needs uppercase and lowercase letters, a number, and a symbol.'
  }
  if (message.includes('password') && message.includes('at least')) {
    return 'Your password is too short. Use at least 8 characters.'
  }
  if (message.includes('password') && message.includes('weak')) {
    return 'Your password needs uppercase and lowercase letters, a number, and a symbol.'
  }
  if (message.includes('rate limit') || message.includes('too many requests')) {
    return 'Too many attempts. Please wait a moment and try again.'
  }
  if (message.includes('fetch') || message.includes('network')) {
    return "We couldn't reach the authentication service. Check your connection and try again."
  }

  return fallback
}
