function requiredValue(name: string, value: string | undefined): string {
  const normalizedValue = value?.trim()
  if (!normalizedValue) {
    throw new Error(`Missing required environment variable: ${name}`)
  }
  return normalizedValue
}

function requiredUrl(name: string, value: string | undefined): string {
  const normalizedValue = requiredValue(name, value)
  let url: URL

  try {
    url = new URL(normalizedValue)
  } catch {
    throw new Error(`${name} must be a valid absolute URL`)
  }

  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error(`${name} must use http or https`)
  }

  return url.toString().replace(/\/+$/, "")
}

export const env = {
  VITE_API_BASE_URL: requiredUrl(
    "VITE_API_BASE_URL",
    import.meta.env.VITE_API_BASE_URL,
  ),
  VITE_SUPABASE_URL: requiredUrl(
    "VITE_SUPABASE_URL",
    import.meta.env.VITE_SUPABASE_URL,
  ),
  VITE_SUPABASE_ANON_KEY: requiredValue(
    "VITE_SUPABASE_ANON_KEY",
    import.meta.env.VITE_SUPABASE_ANON_KEY,
  ),
}
