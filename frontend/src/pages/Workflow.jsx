import { useNavigate } from 'react-router-dom'
import { useWorkflowWizardStore } from '../state/workflowWizardStore'
import {
  HiCheckCircle,
  HiArrowRight,
  HiArrowLeft,
  HiCloud,
  HiDocumentText,
  HiCog
} from 'react-icons/hi'

const STEPS = [
  { id: 'welcome', label: 'Welcome', icon: HiCheckCircle },
  { id: 'connect', label: 'Connect Data', icon: HiCloud },
  { id: 'templates', label: 'Templates', icon: HiDocumentText },
  { id: 'preferences', label: 'Preferences', icon: HiCog },
  { id: 'complete', label: 'Complete', icon: HiCheckCircle },
]

const Workflow = () => {
  const navigate = useNavigate()
  const { currentStep, completedSteps, setCurrentStep, markStepComplete } = useWorkflowWizardStore()

  const currentStepIndex = STEPS.findIndex(s => s.id === currentStep)
  const progressPercent = ((currentStepIndex + 1) / STEPS.length) * 100

  const handleNext = () => {
    markStepComplete(currentStep)
    const nextIndex = currentStepIndex + 1
    if (nextIndex < STEPS.length) {
      setCurrentStep(STEPS[nextIndex].id)
    } else {
      navigate('/dashboard')
    }
  }

  const handlePrevious = () => {
    const prevIndex = currentStepIndex - 1
    if (prevIndex >= 0) {
      setCurrentStep(STEPS[prevIndex].id)
    }
  }

  return (
    <div className="min-h-screen bg-[#F5F5F7] p-8">
      <div className="max-w-4xl mx-auto">
        {/* Header */}
        <div className="text-center mb-8">
          <h1 className="text-3xl font-bold text-gray-900 mb-2 tracking-tight">
            Set up your workspace
          </h1>
          <p className="text-gray-500">Let's get you started with Omnigence AI</p>
        </div>

        {/* Progress Bar */}
        <div className="bg-white rounded-2xl p-6 mb-6 shadow-sm border border-gray-100">
          <div className="flex items-center justify-between mb-4">
            {STEPS.map((step, index) => {
              const Icon = step.icon
              const isActive = step.id === currentStep
              const isCompleted = completedSteps.has(step.id)

              return (
                <div key={step.id} className="flex items-center flex-1">
                  <div className="flex flex-col items-center flex-1">
                    <div
                      className={`w-10 h-10 rounded-full flex items-center justify-center transition-all duration-300 ${
                        isCompleted
                          ? 'bg-green-500 text-white'
                          : isActive
                          ? 'bg-[#8B5CF6] text-white'
                          : 'bg-gray-200 text-gray-400'
                      }`}
                    >
                      <Icon className="text-lg" />
                    </div>
                    <span className={`text-xs mt-2 ${isActive ? 'text-gray-900 font-medium' : 'text-gray-500'}`}>
                      {step.label}
                    </span>
                  </div>
                  {index < STEPS.length - 1 && (
                    <div className="flex-1 h-0.5 bg-gray-200 mx-2 -mt-6">
                      <div
                        className="h-full bg-[#8B5CF6] transition-all duration-500"
                        style={{ width: index < currentStepIndex ? '100%' : '0%' }}
                      />
                    </div>
                  )}
                </div>
              )
            })}
          </div>

          {/* Overall progress percentage */}
          <div className="w-full bg-gray-200 rounded-full h-2">
            <div
              className="bg-[#8B5CF6] h-2 rounded-full transition-all duration-500 ease-apple"
              style={{ width: `${progressPercent}%` }}
            />
          </div>
        </div>

        {/* Step Content */}
        <div className="bg-white rounded-2xl p-8 mb-6 shadow-sm border border-gray-100 min-h-[400px]">
          {currentStep === 'welcome' && <WelcomeStep />}
          {currentStep === 'connect' && <ConnectStep />}
          {currentStep === 'templates' && <TemplatesStep />}
          {currentStep === 'preferences' && <PreferencesStep />}
          {currentStep === 'complete' && <CompleteStep />}
        </div>

        {/* Navigation Buttons */}
        <div className="flex items-center justify-between">
          <button
            onClick={handlePrevious}
            disabled={currentStepIndex === 0}
            className="flex items-center gap-2 px-6 py-3 rounded-xl bg-white text-gray-700 border border-gray-200 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed transition-all duration-300 ease-apple"
          >
            <HiArrowLeft />
            Previous
          </button>
          <button
            onClick={handleNext}
            className="flex items-center gap-2 px-6 py-3 rounded-xl bg-btn-brand text-white shadow-md hover:shadow-lg transition-all duration-300 ease-apple"
          >
            {currentStepIndex === STEPS.length - 1 ? 'Finish' : 'Next'}
            <HiArrowRight />
          </button>
        </div>
      </div>
    </div>
  )
}

// Step Components
const WelcomeStep = () => (
  <div className="text-center py-12">
    <h2 className="text-2xl font-semibold mb-4">Welcome to Omnigence AI</h2>
    <p className="text-gray-600 mb-8">Your AI-powered business management assistant</p>
    <div className="max-w-md mx-auto text-left space-y-4">
      <div className="flex items-start gap-3">
        <HiCheckCircle className="text-green-500 text-xl flex-shrink-0 mt-0.5" />
        <div>
          <h3 className="font-medium text-gray-900">Automate your workflows</h3>
          <p className="text-sm text-gray-600">Create and manage business documents with AI</p>
        </div>
      </div>
      <div className="flex items-start gap-3">
        <HiCheckCircle className="text-green-500 text-xl flex-shrink-0 mt-0.5" />
        <div>
          <h3 className="font-medium text-gray-900">Organize your data</h3>
          <p className="text-sm text-gray-600">Connect your cloud storage and keep everything in sync</p>
        </div>
      </div>
      <div className="flex items-start gap-3">
        <HiCheckCircle className="text-green-500 text-xl flex-shrink-0 mt-0.5" />
        <div>
          <h3 className="font-medium text-gray-900">Track your finances</h3>
          <p className="text-sm text-gray-600">Monitor jobs, invoices, and payments in one place</p>
        </div>
      </div>
    </div>
  </div>
)

const ConnectStep = () => (
  <div className="py-8">
    <h2 className="text-xl font-semibold mb-4">Connect your data sources</h2>
    <p className="text-gray-600 mb-6">Link your cloud storage to sync documents and templates</p>
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
      <div className="border border-gray-200 rounded-xl p-6 text-center hover:border-[#8B5CF6] hover:shadow-md transition-all duration-300 cursor-pointer">
        <HiCloud className="text-4xl text-blue-500 mx-auto mb-3" />
        <h3 className="font-medium text-gray-900 mb-1">OneDrive</h3>
        <p className="text-sm text-gray-500">Connect Microsoft OneDrive</p>
      </div>
      <div className="border border-gray-200 rounded-xl p-6 text-center hover:border-[#8B5CF6] hover:shadow-md transition-all duration-300 cursor-pointer">
        <HiCloud className="text-4xl text-green-500 mx-auto mb-3" />
        <h3 className="font-medium text-gray-900 mb-1">Google Drive</h3>
        <p className="text-sm text-gray-500">Connect Google Drive</p>
      </div>
      <div className="border border-gray-200 rounded-xl p-6 text-center hover:border-[#8B5CF6] hover:shadow-md transition-all duration-300 cursor-pointer">
        <HiCloud className="text-4xl text-purple-500 mx-auto mb-3" />
        <h3 className="font-medium text-gray-900 mb-1">Dropbox</h3>
        <p className="text-sm text-gray-500">Connect Dropbox</p>
      </div>
    </div>
    <p className="text-sm text-gray-500 mt-6 text-center">You can skip this step and connect later in Settings</p>
  </div>
)

const TemplatesStep = () => (
  <div className="py-8">
    <h2 className="text-xl font-semibold mb-4">Choose your templates</h2>
    <p className="text-gray-600 mb-6">Select the document templates you'll use most often</p>
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
      {['Quotation', 'Invoice', 'Receipt', 'Purchase Order'].map((template) => (
        <div
          key={template}
          className="border border-gray-200 rounded-xl p-4 text-center hover:border-[#8B5CF6] hover:shadow-md transition-all duration-300 cursor-pointer"
        >
          <HiDocumentText className="text-3xl text-[#8B5CF6] mx-auto mb-2" />
          <h3 className="font-medium text-gray-900 text-sm">{template}</h3>
        </div>
      ))}
    </div>
  </div>
)

const PreferencesStep = () => (
  <div className="py-8">
    <h2 className="text-xl font-semibold mb-4">Set your preferences</h2>
    <p className="text-gray-600 mb-6">Customize how Omnigence AI works for you</p>
    <div className="space-y-4 max-w-2xl">
      <div className="flex items-center justify-between p-4 border border-gray-200 rounded-xl">
        <div>
          <h3 className="font-medium text-gray-900">Email notifications</h3>
          <p className="text-sm text-gray-500">Get notified about important updates</p>
        </div>
        <label className="relative inline-flex items-center cursor-pointer">
          <input type="checkbox" className="sr-only peer" defaultChecked />
          <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-purple-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-[#8B5CF6]"></div>
        </label>
      </div>
      <div className="flex items-center justify-between p-4 border border-gray-200 rounded-xl">
        <div>
          <h3 className="font-medium text-gray-900">Auto-sync documents</h3>
          <p className="text-sm text-gray-500">Automatically sync with cloud storage</p>
        </div>
        <label className="relative inline-flex items-center cursor-pointer">
          <input type="checkbox" className="sr-only peer" defaultChecked />
          <div className="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-purple-300 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-[#8B5CF6]"></div>
        </label>
      </div>
    </div>
  </div>
)

const CompleteStep = () => (
  <div className="text-center py-12">
    <HiCheckCircle className="text-6xl text-green-500 mx-auto mb-4" />
    <h2 className="text-2xl font-semibold mb-4">All set!</h2>
    <p className="text-gray-600 mb-8">Your workspace is ready to use</p>
    <div className="max-w-md mx-auto bg-[#F5F5F7] rounded-xl p-6">
      <h3 className="font-medium text-gray-900 mb-2">What's next?</h3>
      <ul className="text-sm text-gray-600 text-left space-y-2">
        <li>• Explore your dashboard to see an overview of your business</li>
        <li>• Create your first document using AI templates</li>
        <li>• Upload existing documents to your library</li>
        <li>• Set up your company profile in Settings</li>
      </ul>
    </div>
  </div>
)

export default Workflow
