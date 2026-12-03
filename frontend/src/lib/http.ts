import { supabase } from "@/lib/supabase"

import { env } from "./env"

export class ApiError extends Error {
  readonly status: number | undefined
  readonly isNetworkError: boolean

  constructor(
    message: string,
    status: number | undefined,
    isNetworkError = false,
  ) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.isNetworkError = isNetworkError
  }
}

async function getCurrentSession() {
  const { data, error } = await supabase.auth.getSession()
  if (error) {
    throw new ApiError(
      `Could not read the current session: ${error.message}`,
      undefined,
    )
  }
  return data.session
}

export async function getBearerAuthorizationHeaders(): Promise<
  Record<string, string>
> {
  const session = await getCurrentSession()
  if (!session) {
    throw new ApiError("A signed-in session is required", 401)
  }
  return { Authorization: `Bearer ${session.access_token}` }
}

function responseErrorMessage(body: string, status: number): string {
  try {
    const payload: unknown = JSON.parse(body)
    if (payload && typeof payload === "object") {
      const detail = Reflect.get(payload, "detail")
      const message = Reflect.get(payload, "message")
      if (typeof detail === "string") return detail
      if (typeof message === "string") return message
    }
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error
  }

  return body || `Request failed with status ${status}`
}

export async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers)
  const session = await getCurrentSession()
  if (session) {
    headers.set("Authorization", `Bearer ${session.access_token}`)
  }

  const baseUrl = new URL(`${env.VITE_API_BASE_URL}/`)
  const requestUrl = new URL(path.replace(/^\/+/, ""), baseUrl)
  if (
    requestUrl.origin !== baseUrl.origin ||
    !requestUrl.pathname.startsWith(baseUrl.pathname)
  ) {
    throw new ApiError("API request path must stay within the configured API URL", undefined)
  }

  let response: Response
  try {
    response = await fetch(requestUrl, { ...init, headers })
  } catch (error) {
    const message =
      error instanceof Error ? error.message : "Could not connect to the API"
    throw new ApiError(message, undefined, true)
  }

  if (!response.ok) {
    throw new ApiError(
      responseErrorMessage(await response.text(), response.status),
      response.status,
    )
  }

  if (response.status === 204) {
    return undefined as T
  }

  return (await response.json()) as T
}
