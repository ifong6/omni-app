import type { Session, User } from '@supabase/supabase-js'
import type { ReactNode } from 'react'

export type AuthContextValue = {
  user: User | null
  session: Session | null
  loading: boolean
}

export function AuthProvider(props: { children: ReactNode }): JSX.Element
export function useAuth(): AuthContextValue

