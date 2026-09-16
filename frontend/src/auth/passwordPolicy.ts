export const MIN_PASSWORD_LENGTH = 8

export const PASSWORD_HINT = `Use at least ${MIN_PASSWORD_LENGTH} characters, with uppercase, lowercase, a number, and a symbol.`

export function getPasswordCompositionError(password: string): string | null {
  if (password.length < MIN_PASSWORD_LENGTH) {
    return `Your password is too short. Use at least ${MIN_PASSWORD_LENGTH} characters.`
  }
  if (
    !/[a-z]/.test(password) ||
    !/[A-Z]/.test(password) ||
    !/[0-9]/.test(password) ||
    !/[^A-Za-z0-9]/.test(password)
  ) {
    return 'Your password needs uppercase and lowercase letters, a number, and a symbol.'
  }
  return null
}
