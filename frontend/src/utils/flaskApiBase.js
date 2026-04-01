const DEFAULT_FLASK_API_BASE_URL = 'http://localhost:5001'

function getDefaultHost() {
  if (typeof window !== 'undefined' && window.location?.hostname) {
    return window.location.hostname
  }
  return 'localhost'
}

function getDefaultProtocol() {
  if (typeof window !== 'undefined' && window.location?.protocol) {
    return window.location.protocol
  }
  return 'http:'
}

function stripTrailingSlash(value) {
  return value.replace(/\/+$/, '')
}

function normalizeCandidate(rawValue) {
  if (typeof rawValue !== 'string') return DEFAULT_FLASK_API_BASE_URL
  const trimmed = rawValue.trim()
  if (!trimmed) return DEFAULT_FLASK_API_BASE_URL

  if (trimmed.startsWith('//:')) {
    return `${getDefaultProtocol()}//${getDefaultHost()}${trimmed.slice(2)}`
  }
  if (trimmed.startsWith(':')) {
    return `${getDefaultProtocol()}//${getDefaultHost()}${trimmed}`
  }
  if (trimmed.startsWith('//')) {
    return `${getDefaultProtocol()}${trimmed}`
  }
  if (!/^[a-zA-Z][a-zA-Z\d+\-.]*:\/\//.test(trimmed)) {
    return `${getDefaultProtocol()}//${trimmed}`
  }
  return trimmed
}

export function resolveFlaskApiBaseUrl(rawValue = import.meta.env.VITE_FLASK_API_BASE_URL) {
  const candidate = normalizeCandidate(rawValue)
  try {
    const parsed = new URL(candidate)
    if (!parsed.hostname) return DEFAULT_FLASK_API_BASE_URL
    const origin = parsed.origin
    const path = parsed.pathname && parsed.pathname !== '/' ? stripTrailingSlash(parsed.pathname) : ''
    return `${origin}${path}`
  } catch {
    return DEFAULT_FLASK_API_BASE_URL
  }
}

export const FLASK_API_BASE_URL = resolveFlaskApiBaseUrl()

