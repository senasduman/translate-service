const USERNAME_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{1,30}[A-Za-z0-9]$/

export const MAX_SOURCE_CHARACTERS = 5_000

export function countCodePoints(value: string): number {
  return Array.from(value).length
}

export function validateUsername(value: string): string | null {
  const username = value.trim()
  if (!username) return 'Enter a username.'
  if (!USERNAME_PATTERN.test(username)) {
    return 'Use 3–32 characters: letters, digits, dots, underscores, or hyphens. Start and end with a letter or digit.'
  }
  return null
}

export function validatePassword(value: string): string | null {
  const length = countCodePoints(value)
  if (length < 12) return 'Use at least 12 characters.'
  if (length > 128) return 'Use no more than 128 characters.'
  return null
}
