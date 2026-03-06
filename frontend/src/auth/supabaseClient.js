import { createClient } from '@supabase/supabase-js'

const supabaseUrl =
  import.meta.env.VITE_SUPABASE_URL ?? import.meta.env.VITE_PUBLIC_SUPABASE_URL

const supabaseAnonKey =
  import.meta.env.VITE_SUPABASE_ANON_KEY ??
  import.meta.env.VITE_PUBLIC_SUPABASE_ANON_KEY ??
  import.meta.env.VITE_SUPABASE_KEY

if (!supabaseUrl || !supabaseAnonKey) {
  throw new Error(
    [
      'Supabase env vars are missing.',
      '',
      'Create `frontend/.env.local` with:',
      'VITE_SUPABASE_URL=https://<project-ref>.supabase.co',
      'VITE_SUPABASE_ANON_KEY=<your anon key>',
      '',
      'Then restart the Vite dev server.',
    ].join('\n')
  )
}

export const supabase = createClient(supabaseUrl, supabaseAnonKey)

