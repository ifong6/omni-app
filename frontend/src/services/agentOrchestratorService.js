/**
 * Agent Orchestrator API 服务
 * 用于与 FastAPI 后端的 Multi-Agent 系统通信
 */

import { apiConfig } from '../config'

// 使用后端配置
const BACKEND_CONFIG = apiConfig.backend

// 生成唯一的 session ID (pure UUID for DB efficiency)
const generateSessionId = () => {
  return crypto.randomUUID()
}

// Format session ID with prefix for logging/debugging
const formatSessionId = (uuid) => {
  return `session-${uuid}`
}

// 存储当前 session ID
let currentSessionId = generateSessionId()

/**
 * Normalize an agent success payload.
 *
 * Backend can return either:
 *   - a plain string
 *   - a JSON-encoded string of shape { message, data }
 *   - an object of shape { message, data }
 *
 * Returns { message: string, data: any } so callers can just render `.message`.
 */
const extractSuccessPayload = (rawResult) => {
  let parsed = rawResult
  if (typeof parsed === 'string') {
    try {
      parsed = JSON.parse(parsed)
    } catch (e) {
      // Not JSON — treat the raw string as the message.
      return { message: rawResult || 'No response', data: rawResult }
    }
  }

  if (parsed && typeof parsed === 'object') {
    const message = typeof parsed.message === 'string'
      ? parsed.message
      : (parsed.message ? JSON.stringify(parsed.message) : 'No response')
    return { message, data: parsed }
  }

  return { message: String(parsed ?? 'No response'), data: parsed }
}

/**
 * POST to an agent route and return the parsed JSON body.
 *
 * With `onStep`, uses the route's Server-Sent-Events variant (`<path>/stream`):
 * each `{type: "step", label}` event is passed to onStep as it arrives (the first
 * one lands within milliseconds), and the final `{type: "result", ...}` event is
 * returned in exactly the shape the plain JSON route would have returned.
 * Falls back to the plain route if the stream route is unavailable.
 */
const postAgent = async (endpoint, body, onStep) => {
  const init = {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(BACKEND_CONFIG.timeout),
  }

  if (onStep) {
    const response = await fetch(`${endpoint}/stream`, {
      ...init,
      headers: { ...init.headers, Accept: 'text/event-stream' },
    })
    if (response.ok && response.body) {
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let result = null
      for (;;) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        let sep
        while ((sep = buffer.indexOf('\n\n')) !== -1) {
          const chunk = buffer.slice(0, sep)
          buffer = buffer.slice(sep + 2)
          const line = chunk.split('\n').find((l) => l.startsWith('data:'))
          if (!line) continue // keep-alive comment
          const event = JSON.parse(line.slice(5))
          if (event.type === 'step') {
            onStep({ label: event.label, event: event.event, icon: event.icon || 'dot' })
          } else if (event.type === 'result') {
            const { type: _type, ...rest } = event
            result = rest
          }
        }
      }
      if (!result) throw new Error('Stream ended without a result')
      return result
    }
    if (response.status !== 404) {
      const errorText = await response.text()
      throw new Error(`Agent request failed: ${response.status} ${response.statusText}\n${errorText}`)
    }
    // 404: backend without streaming routes — fall through to the plain route.
  }

  const response = await fetch(endpoint, {
    ...init,
    headers: { ...init.headers, Accept: 'application/json' },
  })
  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(`Agent request failed: ${response.status} ${response.statusText}\n${errorText}`)
  }
  return response.json()
}

/**
 * 重置 session（开始新对话）
 */
export const resetSession = () => {
  currentSessionId = generateSessionId()
  console.log('🔄 新会话已创建:', formatSessionId(currentSessionId))
  return currentSessionId
}

/**
 * 获取当前 session ID
 */
export const getSessionId = () => {
  return currentSessionId
}

/**
 * 调用 Agent Orchestrator（主工作流）
 * @param {string} message - 用户消息
 * @param {object|null} [context] - 当前页面上下文 (active_job_no / active_quo_no)
 * @param {((step: { label: string, event?: string, icon?: string }) => void) | null} [onStep] - streamed progress callback (uses the /stream route)
 * @returns {Promise} Agent Orchestrator 的响应
 */
export const callAgentOrchestrator = async (message, context = null, onStep = null) => {
  try {
    const endpoint = `${BACKEND_CONFIG.baseURL}${BACKEND_CONFIG.endpoints.callAgentOrchestrator}`
    
    console.log('🚀 调用 Agent Orchestrator API:', endpoint)
    console.log('📝 Session ID:', formatSessionId(currentSessionId))
    console.log('💬 Message:', message)

    const data = await postAgent(endpoint, {
      message: message,
      session_id: currentSessionId,
      context: context || undefined
    }, onStep)
    
    console.log('📦 Agent Orchestrator 响应:', data)
    
    // 处理不同的响应状态
    if (data.status === 'success') {
      const { message: successMessage, data: parsedResult } = extractSuccessPayload(data.result)

      return {
        success: true,
        message: successMessage,
        data: parsedResult,
        needsHumanFeedback: false,
        quotationData: null, // Orchestrator handles extraction internally now
        ui_action: data.ui_action || null,
        attached_document: data.attached_document || null,
        suggested_actions: data.suggested_actions || [],
      }

    } else if (data.status === 'interrupt') {
      // Human-in-the-Loop 中断
      console.log('🛑 收到中断请求 (Interrupt):', data.result)

      // 解析 Python 后端传回的 interrupt_value
      // 结构通常是: { messages: "...", needsHumanFeedback: true, ... }
      const resultObj = data.result || {}

      // 优先从 messages 字段获取显示内容，否则使用整个 result
      let displayMessage = '需要您的确认'
      if (typeof resultObj === 'string') {
        displayMessage = resultObj
      } else if (resultObj.messages) {
        displayMessage = resultObj.messages
      } else if (resultObj.message) {
        displayMessage = resultObj.message
      }

      return {
        success: true,
        message: displayMessage,
        data: resultObj,
        // CRITICAL: Ensure this is true so UI switches to waiting mode
        needsHumanFeedback: true,
        showQuoteForm: false,
        quotationData: null
      }

    } else if (data.status === 'fail') {
      throw new Error(data.result || 'Agent Orchestrator 执行失败')
    } else {
      throw new Error(`未知的响应状态: ${data.status}`)
    }

  } catch (error) {
    console.error('❌ Agent Orchestrator API 调用失败:', error)

    // 友好的错误提示
    if (error.name === 'AbortError') {
      throw new Error('请求超时，请检查后端服务是否正常运行')
    } else if (error.message.includes('Failed to fetch')) {
      throw new Error(`无法连接到后端服务，请确保 FastAPI 服务已启动（${BACKEND_CONFIG.baseURL}）`)
    } else if (error.message.includes('Connection error')) {
      throw new Error('后端服务连接失败。\n\n可能的原因：\n1. Worker Agent 服务器未启动（端口 8001）\n2. 后端服务配置问题\n\n请检查后端日志获取更多信息。')
    } else {
      throw error
    }
  }
}

/**
 * 直接调用 Finance Agent（跳过 Orchestrator）
 * @param {string} message - 用户消息
 * @param {string} intent - 意图标识 (e.g. 'job:create', 'quotation:create')
 * @param {((step: { label: string, event?: string, icon?: string }) => void) | null} [onStep] - streamed progress callback (uses the /stream route)
 * @returns {Promise} Finance Agent 的响应
 */
export const callFinanceDirect = async (message, intent, onStep = null) => {
  try {
    const endpoint = `${BACKEND_CONFIG.baseURL}/agent/finance`

    console.log('🚀 调用 Finance Agent API:', endpoint)
    console.log('📝 Session ID:', formatSessionId(currentSessionId))
    console.log('💬 Message:', message)
    console.log('🎯 Intent:', intent)

    const data = await postAgent(endpoint, {
      message,
      intent,
      session_id: currentSessionId
    }, onStep)

    console.log('📦 Finance Agent 响应:', data)

    // 处理不同的响应状态
    if (data.status === 'success') {
      const { message: successMessage, data: parsedResult } = extractSuccessPayload(data.result)

      return {
        success: true,
        message: successMessage,
        data: parsedResult,
        needsHumanFeedback: false,
        quotationData: null,
        attached_document: data.attached_document || null,
        suggested_actions: data.suggested_actions || [],
      }

    } else if (data.status === 'interrupt') {
      console.log('🛑 收到中断请求 (Interrupt):', data.result)

      const resultObj = data.result || {}

      let displayMessage = '需要您的确认'
      if (typeof resultObj === 'string') {
        displayMessage = resultObj
      } else if (resultObj.messages) {
        displayMessage = resultObj.messages
      } else if (resultObj.message) {
        displayMessage = resultObj.message
      }

      return {
        success: true,
        message: displayMessage,
        data: resultObj,
        needsHumanFeedback: true,
        showQuoteForm: false,
        quotationData: null
      }

    } else if (data.status === 'fail') {
      throw new Error(data.result || 'Finance Agent 执行失败')
    } else {
      throw new Error(`未知的响应状态: ${data.status}`)
    }

  } catch (error) {
    console.error('❌ Finance Agent API 调用失败:', error)

    if (error.name === 'AbortError') {
      throw new Error('请求超时，请检查后端服务是否正常运行')
    } else if (error.message.includes('Failed to fetch')) {
      throw new Error(`无法连接到后端服务，请确保 FastAPI 服务已启动（${BACKEND_CONFIG.baseURL}）`)
    } else if (error.message.includes('Connection error')) {
      throw new Error('后端服务连接失败。\n\n可能的原因：\n1. Worker Agent 服务器未启动（端口 8001）\n2. 后端服务配置问题\n\n请检查后端日志获取更多信息。')
    } else {
      throw error
    }
  }
}

/**
 * 发送人工反馈以恢复中断的流程
 * @param {string} feedback - 用户反馈内容
 * @param {'orchestrator'|'finance'} [via] - which graph to resume
 * @param {((step: { label: string, event?: string, icon?: string }) => void) | null} [onStep] - streamed progress callback (uses the /stream route)
 * @returns {Promise} 反馈响应
 */
export const sendHumanFeedback = async (feedback, via = 'orchestrator', onStep = null) => {
  try {
    // The interrupt lives in different graphs depending on how the flow started:
    // - 'finance'      → finance-direct (pendingIntent) interrupt → /agent/finance/resume
    // - 'orchestrator' → plain-chat interrupt → /agent/resume-flow
    // Both routes accept { message, session_id } and return the same shape.
    const endpointPath = via === 'finance'
      ? BACKEND_CONFIG.endpoints.resumeFinanceDirect
      : (BACKEND_CONFIG.endpoints.resumeAgentOrchestrator || BACKEND_CONFIG.endpoints.callAgentOrchestrator)
    const endpoint = `${BACKEND_CONFIG.baseURL}${endpointPath}`

    console.log(`🤝 发送人工反馈至 (${via}):`, endpoint)
    console.log('📝 Session ID:', formatSessionId(currentSessionId))

    const data = await postAgent(endpoint, {
      message: feedback,
      session_id: currentSessionId
    }, onStep)
    console.log('📦 反馈响应:', data)

    // Normalize message extraction across success / interrupt / fail.
    // Backend shapes:
    //   success:   { status: 'success',   result: <string | obj> }
    //   interrupt: { status: 'interrupt', result: <clarifier message string>, session_id }
    //   fail:      { status: 'fail',      result: <error string> }
    let message = data.result
    if (typeof message === 'object' && message !== null) {
       message = message.messages || message.message || JSON.stringify(message)
    }

    if (data.status === 'fail') {
      throw new Error(message || '反馈处理失败')
    }

    return {
      success: data.status === 'success',
      // For interrupts, the backend already returns the clarifier text in `result`.
      message: message || (data.status === 'interrupt' ? '需要您的确认' : '反馈已接收'),
      data: data.result,
      // If resume produced another interrupt, keep the chat in waiting mode.
      needsHumanFeedback: data.status === 'interrupt',
      attached_document: data.attached_document || null,
        suggested_actions: data.suggested_actions || [],
    }

  } catch (error) {
    console.error('❌ 人工反馈失败:', error)
    throw error
  }
}

/**
 * 健康检查
 * @returns {Promise<boolean>} 后端是否可用
 */
export const checkBackendHealth = async () => {
  try {
    const response = await fetch(`${BACKEND_CONFIG.baseURL}/health`, {
      method: 'GET',
      signal: AbortSignal.timeout(5000)
    })
    if (response.ok) {
      const data = await response.json()
      console.log('✅ 后端健康检查成功:', data)
      return true
    }
    return false
  } catch (error) {
    console.warn('⚠️ 后端健康检查失败:', error)
    return false
  }
}

/**
 * 从对话中提取项目信息（用于报价单生成）
 * @param {Array} messages - 对话历史
 * @returns {Object} 提取的项目信息
 */
export const extractProjectInfoFromMessages = (messages) => {
  const userMessages = messages
    .filter(msg => msg.role === 'user')
    .map(msg => msg.content)
    .join(' ')

  const info = {
    companyName: '',
    projectName: '',
    budget: ''
  }

  const companyMatch = userMessages.match(/([^\n]+(?:公司|工程|建筑))/i)
  if (companyMatch) info.companyName = companyMatch[1].trim()

  const projectMatch = userMessages.match(/([^\n]+(?:项目|工程|计算))/i)
  if (projectMatch) info.projectName = projectMatch[1].trim()

  const budgetMatch = userMessages.match(/(\d+)\s*(?:MOP|澳门元|元)/i)
  if (budgetMatch) info.budget = budgetMatch[1]

  return info
}

export default {
  callAgentOrchestrator,
  callFinanceDirect,
  sendHumanFeedback,
  resetSession,
  getSessionId,
  checkBackendHealth,
  extractProjectInfoFromMessages
}
