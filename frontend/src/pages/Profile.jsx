import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { supabase } from '../auth/supabaseClient'

export default function Profile() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [loading, setLoading] = useState(false)

  const signOut = async () => {
    setLoading(true)
    try {
      await supabase.auth.signOut()
      navigate('/login', { replace: true })
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen p-8 bg-[#F5F5F7]">
      <div className="max-w-2xl mx-auto">
        <h1 className="text-2xl font-semibold text-gray-900 tracking-tight">Profile</h1>
        <p className="text-gray-500 mt-1">Session & account details</p>

        <div className="mt-6 bg-white rounded-2xl p-6 shadow-sm border border-gray-100">
          <div className="space-y-2 text-sm">
            <div>
              <span className="text-gray-500">Email:</span>{' '}
              <span className="text-gray-900 font-medium">{user?.email ?? '-'}</span>
            </div>
            <div>
              <span className="text-gray-500">User ID:</span>{' '}
              <span className="text-gray-900 font-mono">{user?.id ?? '-'}</span>
            </div>
          </div>

          <button
            onClick={signOut}
            disabled={loading}
            className="mt-6 px-4 py-2.5 rounded-xl bg-gray-900 hover:bg-black disabled:bg-gray-600 text-white font-medium transition-colors"
          >
            {loading ? 'Signing out...' : 'Sign out'}
          </button>
        </div>
      </div>
    </div>
  )
}

