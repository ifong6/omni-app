import { useState, useRef, useEffect, useMemo } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { supabase } from '../auth/supabaseClient'
import { HiCamera, HiX, HiChevronDown } from 'react-icons/hi'

const INDUSTRY_OPTIONS = [
  'Accounting & Finance',
  'Construction & Trades',
  'Consulting',
  'Education',
  'Healthcare',
  'Hospitality',
  'Legal Services',
  'Manufacturing',
  'Real Estate',
  'Retail',
  'Technology',
  'Transportation & Logistics',
  'Other',
]

const COUNTRY_CODES = [
  { code: '+1', country: 'United States', flag: '🇺🇸' },
  { code: '+1', country: 'Canada', flag: '🇨🇦' },
  { code: '+44', country: 'United Kingdom', flag: '🇬🇧' },
  { code: '+61', country: 'Australia', flag: '🇦🇺' },
  { code: '+33', country: 'France', flag: '🇫🇷' },
  { code: '+49', country: 'Germany', flag: '🇩🇪' },
  { code: '+81', country: 'Japan', flag: '🇯🇵' },
  { code: '+86', country: 'China', flag: '🇨🇳' },
  { code: '+852', country: 'Hong Kong', flag: '🇭🇰' },
  { code: '+853', country: 'Macau', flag: '🇲🇴' },
  { code: '+65', country: 'Singapore', flag: '🇸🇬' },
  { code: '+64', country: 'New Zealand', flag: '🇳🇿' },
  { code: '+91', country: 'India', flag: '🇮🇳' },
]

const getSelectedCountry = (code) => {
  return COUNTRY_CODES.find((c) => c.code === code) || COUNTRY_CODES[0]
}

// Phone input with country code dropdown component - defined outside to prevent re-creation
const PhoneInput = ({ label, required, codeValue, onCodeChange, phoneValue, onPhoneChange, placeholder, dropdownRef, showDropdown, setShowDropdown }) => (
  <div>
    <label className="block text-sm font-medium text-gray-700 mb-1">
      {label} {required ? <span className="text-red-500">*</span> : <span className="text-gray-400 font-normal">(optional)</span>}
    </label>
    <div className="relative flex rounded-xl border border-gray-200 focus-within:ring-2 focus-within:ring-purple-500/30 focus-within:border-purple-400" ref={dropdownRef}>
      {/* Country code dropdown button */}
      <div className="relative">
        <button
          type="button"
          onClick={() => setShowDropdown(!showDropdown)}
          className="flex items-center gap-1 px-3 py-2.5 bg-gray-50 hover:bg-gray-100 text-sm text-gray-700 transition-colors focus:outline-none border-r border-gray-200 h-full rounded-l-xl"
        >
          <span>{getSelectedCountry(codeValue).flag}</span>
          <span>{codeValue}</span>
          <HiChevronDown className="w-4 h-4 text-gray-400" />
        </button>

        {/* Dropdown menu */}
        {showDropdown && (
          <div className="absolute top-full left-0 mt-1 w-56 bg-white border border-gray-200 rounded-xl shadow-lg z-50 max-h-64 overflow-y-auto">
            {COUNTRY_CODES.map((country, idx) => (
              <button
                key={`${country.code}-${idx}`}
                type="button"
                onClick={() => {
                  onCodeChange(country.code)
                  setShowDropdown(false)
                }}
                className={`w-full flex items-center gap-2 px-3 py-2 text-sm hover:bg-gray-50 transition-colors ${
                  codeValue === country.code ? 'bg-purple-50 text-purple-700' : 'text-gray-700'
                }`}
              >
                <span>{country.flag}</span>
                <span>{country.country}</span>
                <span className="text-gray-400 ml-auto">({country.code})</span>
              </button>
            ))}
          </div>
        )}
      </div>

      {/* Phone number input */}
      <input
        type="tel"
        value={phoneValue}
        onChange={(e) => onPhoneChange(e.target.value)}
        required={required}
        className="flex-1 px-4 py-2.5 focus:outline-none text-gray-900 placeholder:text-gray-400 bg-white rounded-r-xl"
        placeholder={placeholder}
      />
    </div>
  </div>
)

export default function Profile() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const fileInputRef = useRef(null)
  const phoneDropdownRef = useRef(null)
  const faxDropdownRef = useRef(null)

  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [success, setSuccess] = useState(null)

  const [companyName, setCompanyName] = useState('')
  const [address, setAddress] = useState('')
  const [email, setEmail] = useState('')
  const [phoneCode, setPhoneCode] = useState('+1')
  const [phone, setPhone] = useState('')
  const [faxCode, setFaxCode] = useState('+1')
  const [fax, setFax] = useState('')
  const [industry, setIndustry] = useState('')
  const [logo, setLogo] = useState(null)
  const [logoPreview, setLogoPreview] = useState(null)

  const [showPhoneDropdown, setShowPhoneDropdown] = useState(false)
  const [showFaxDropdown, setShowFaxDropdown] = useState(false)

  // Store initial values to track changes
  const [initialValues, setInitialValues] = useState(null)

  // Check if form has changes (using useMemo for proper reactivity)
  const hasChanges = useMemo(() => {
    if (!initialValues) return false
    return (
      companyName !== initialValues.companyName ||
      address !== initialValues.address ||
      email !== initialValues.email ||
      phoneCode !== initialValues.phoneCode ||
      phone !== initialValues.phone ||
      faxCode !== initialValues.faxCode ||
      fax !== initialValues.fax ||
      industry !== initialValues.industry ||
      logoPreview !== initialValues.logoPreview
    )
  }, [initialValues, companyName, address, email, phoneCode, phone, faxCode, fax, industry, logoPreview])

  // Check if form is empty (all required fields)
  const isFormEmpty = useMemo(() => {
    return !companyName.trim() && !address.trim() && !email.trim() && !phone.trim() && !industry
  }, [companyName, address, email, phone, industry])

  // Determine if save button should be disabled
  const isSaveDisabled = saving || !hasChanges || isFormEmpty

  // Close dropdowns when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (phoneDropdownRef.current && !phoneDropdownRef.current.contains(event.target)) {
        setShowPhoneDropdown(false)
      }
      if (faxDropdownRef.current && !faxDropdownRef.current.contains(event.target)) {
        setShowFaxDropdown(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  // Load saved profile from localStorage on mount
  useEffect(() => {
    if (user?.id) {
      const savedProfile = localStorage.getItem(`company_profile_${user.id}`)
      if (savedProfile) {
        try {
          const parsed = JSON.parse(savedProfile)
          const loadedValues = {
            companyName: parsed.companyName || '',
            address: parsed.address || '',
            email: parsed.email || '',
            phoneCode: parsed.phoneCode || '+1',
            phone: parsed.phone || '',
            faxCode: parsed.faxCode || '+1',
            fax: parsed.fax || '',
            industry: parsed.industry || '',
            logoPreview: parsed.logoBase64 || null,
          }
          setCompanyName(loadedValues.companyName)
          setAddress(loadedValues.address)
          setEmail(loadedValues.email)
          setPhoneCode(loadedValues.phoneCode)
          setPhone(loadedValues.phone)
          setFaxCode(loadedValues.faxCode)
          setFax(loadedValues.fax)
          setIndustry(loadedValues.industry)
          setLogoPreview(loadedValues.logoPreview)
          setInitialValues(loadedValues)
        } catch (e) {
          console.error('Failed to parse saved profile:', e)
        }
      } else {
        // No saved profile, set initial values to empty
        setInitialValues({
          companyName: '',
          address: '',
          email: '',
          phoneCode: '+1',
          phone: '',
          faxCode: '+1',
          fax: '',
          industry: '',
          logoPreview: null,
        })
      }
    }
  }, [user?.id])

  const handleLogoChange = (e) => {
    const file = e.target.files?.[0]
    if (!file) return

    // Validate file type
    const validTypes = ['image/png', 'image/jpeg', 'image/jpg', 'image/webp']
    if (!validTypes.includes(file.type)) {
      setError('Please upload a PNG, JPG, or WebP image')
      return
    }

    // Validate file size (max 2MB)
    if (file.size > 2 * 1024 * 1024) {
      setError('Image must be less than 2MB')
      return
    }

    setLogo(file)
    setError(null)

    // Create preview
    const reader = new FileReader()
    reader.onloadend = () => {
      setLogoPreview(reader.result)
    }
    reader.readAsDataURL(file)
  }

  const removeLogo = () => {
    setLogo(null)
    setLogoPreview(null)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }

  const handleSave = async (e) => {
    e.preventDefault()
    setError(null)
    setSuccess(null)
    setSaving(true)

    try {
      // Validate required fields
      if (!companyName.trim()) {
        throw new Error('Company name is required')
      }
      if (!address.trim()) {
        throw new Error('Address is required')
      }
      if (!email.trim()) {
        throw new Error('Email is required')
      }
      if (!phone.trim()) {
        throw new Error('Phone is required')
      }
      if (!industry) {
        throw new Error('Please select an industry')
      }

      // Save to localStorage (can be replaced with API call)
      const profileData = {
        companyName: companyName.trim(),
        address: address.trim(),
        email: email.trim(),
        phoneCode,
        phone: phone.trim(),
        faxCode,
        fax: fax.trim(),
        industry,
        logoBase64: logoPreview,
        updatedAt: Date.now(),
      }

      localStorage.setItem(`company_profile_${user.id}`, JSON.stringify(profileData))
      // Update initial values after successful save
      setInitialValues({
        companyName: companyName.trim(),
        address: address.trim(),
        email: email.trim(),
        phoneCode,
        phone: phone.trim(),
        faxCode,
        fax: fax.trim(),
        industry,
        logoPreview,
      })
      setSuccess('Profile saved successfully')
    } catch (err) {
      setError(err?.message ?? 'Failed to save profile')
    } finally {
      setSaving(false)
    }
  }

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
        <h1 className="text-2xl font-semibold text-gray-900 tracking-tight">Company Profile</h1>
        <p className="text-gray-500 mt-1">Manage your company information</p>

        {error && (
          <div className="mt-4 p-3 rounded-xl bg-red-50 border border-red-100 text-red-700 text-sm">
            {error}
          </div>
        )}

        {success && (
          <div className="mt-4 p-3 rounded-xl bg-green-50 border border-green-100 text-green-700 text-sm">
            {success}
          </div>
        )}

        <form onSubmit={handleSave} className="mt-6 space-y-6">
          {/* Logo Upload */}
          <div className="bg-white rounded-2xl p-6 shadow-sm border border-gray-100">
            <label className="block text-sm font-medium text-gray-700 mb-3">
              Company Logo
            </label>
            <div className="flex items-center gap-6">
              <div className="relative">
                {logoPreview ? (
                  <div className="relative w-24 h-24 rounded-xl overflow-hidden border border-gray-200">
                    <img
                      src={logoPreview}
                      alt="Company logo"
                      className="w-full h-full object-cover"
                    />
                    <button
                      type="button"
                      onClick={removeLogo}
                      className="absolute -top-2 -right-2 w-6 h-6 bg-red-500 hover:bg-red-600 text-white rounded-full flex items-center justify-center transition-colors"
                    >
                      <HiX className="w-4 h-4" />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="w-24 h-24 rounded-xl border-2 border-dashed border-gray-300 hover:border-purple-400 flex flex-col items-center justify-center gap-1 text-gray-400 hover:text-purple-500 transition-colors"
                  >
                    <HiCamera className="w-6 h-6" />
                    <span className="text-xs">Upload</span>
                  </button>
                )}
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/png,image/jpeg,image/jpg,image/webp"
                  onChange={handleLogoChange}
                  className="hidden"
                />
              </div>
              <div className="text-sm text-gray-500">
                <p>Upload your company logo</p>
                <p className="text-xs mt-1">PNG, JPG, or WebP. Max 2MB.</p>
              </div>
            </div>
          </div>

          {/* Company Details */}
          <div className="bg-white rounded-2xl p-6 shadow-sm border border-gray-100 space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Company Name <span className="text-red-500">*</span>
              </label>
              <input
                type="text"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                required
                className="w-full px-4 py-2.5 rounded-xl border border-gray-200 focus:outline-none focus:ring-2 focus:ring-purple-500/30 focus:border-purple-400 text-gray-900 placeholder:text-gray-400"
                placeholder="Your Company"
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Address <span className="text-red-500">*</span>
              </label>
              <textarea
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                required
                rows={2}
                className="w-full px-4 py-2.5 rounded-xl border border-gray-200 focus:outline-none focus:ring-2 focus:ring-purple-500/30 focus:border-purple-400 text-gray-900 placeholder:text-gray-400 resize-none"
                placeholder="123 Business Street, City, State 12345"
              />
            </div>

            {/* Two column grid for Email, Phone, Fax, Industry */}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Email <span className="text-red-500">*</span>
                </label>
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  className="w-full px-4 py-2.5 rounded-xl border border-gray-200 focus:outline-none focus:ring-2 focus:ring-purple-500/30 focus:border-purple-400 text-gray-900 placeholder:text-gray-400"
                  placeholder="contact@company.com"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Industry <span className="text-red-500">*</span>
                </label>
                <select
                  value={industry}
                  onChange={(e) => setIndustry(e.target.value)}
                  required
                  className="w-full px-4 py-2.5 rounded-xl border border-gray-200 focus:outline-none focus:ring-2 focus:ring-purple-500/30 focus:border-purple-400 text-gray-900 bg-white"
                >
                  <option value="">Select an industry</option>
                  {INDUSTRY_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              </div>

              <PhoneInput
                label="Phone"
                required={true}
                codeValue={phoneCode}
                onCodeChange={setPhoneCode}
                phoneValue={phone}
                onPhoneChange={setPhone}
                placeholder=""
                dropdownRef={phoneDropdownRef}
                showDropdown={showPhoneDropdown}
                setShowDropdown={setShowPhoneDropdown}
              />

              <PhoneInput
                label="Fax"
                required={false}
                codeValue={faxCode}
                onCodeChange={setFaxCode}
                phoneValue={fax}
                onPhoneChange={setFax}
                placeholder=""
                dropdownRef={faxDropdownRef}
                showDropdown={showFaxDropdown}
                setShowDropdown={setShowFaxDropdown}
              />
            </div>
          </div>

          {/* Save Button */}
          <button
            type="submit"
            disabled={isSaveDisabled}
            className={`w-full px-4 py-2.5 rounded-xl text-white font-medium transition-colors ${
              isSaveDisabled
                ? 'bg-gray-300 cursor-not-allowed'
                : 'bg-purple-600 hover:bg-purple-700'
            }`}
          >
            {saving ? 'Saving...' : 'Save Profile'}
          </button>
        </form>

        {/* Account Section */}
        <div className="mt-8 bg-white rounded-2xl p-6 shadow-sm border border-gray-100">
          <h2 className="text-lg font-medium text-gray-900 mb-4">Account</h2>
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
