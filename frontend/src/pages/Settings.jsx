import { HiCog } from 'react-icons/hi'

const Settings = () => {
  return (
    <div className="min-h-screen p-8 bg-[#F5F5F7]">
      <div className="max-w-2xl mx-auto">
        <div className="flex items-center gap-3 mb-8">
          <div className="p-3 bg-purple-500/10 rounded-xl">
            <HiCog className="text-2xl text-purple-600" />
          </div>
          <div>
            <h1 className="text-2xl font-semibold text-gray-900 tracking-tight">Settings</h1>
            <p className="text-gray-500">Manage your preferences</p>
          </div>
        </div>

        <div className="bg-white rounded-2xl p-8 text-center shadow-sm border border-gray-100">
          <p className="text-gray-500">Settings page coming soon...</p>
        </div>
      </div>
    </div>
  )
}

export default Settings
