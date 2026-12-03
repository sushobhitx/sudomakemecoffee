import { createContext, useContext } from "react"
import type { Session } from "@supabase/supabase-js"

type AuthContextValue = {
  session: Session | null
  isLoading: boolean
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider")
  }
  return context
}
