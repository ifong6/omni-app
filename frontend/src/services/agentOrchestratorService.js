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
 * @returns {Promise} Agent Orchestrator 的响应
 */
export const callAgentOrchestrator = async (message) => {
  try {
    const endpoint = `${BACKEND_CONFIG.baseURL}${BACKEND_CONFIG.endpoints.callAgentOrchestrator}`
    
    console.log('🚀 调用 Agent Orchestrator API:', endpoint)
    console.log('📝 Session ID:', formatSessionId(currentSessionId))
    console.log('💬 Message:', message)

    const response = await fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      body: JSON.stringify({
        message: message,
        session_id: currentSessionId
      }),
      signal: AbortSignal.timeout(BACKEND_CONFIG.timeout)
    })

    if (!response.ok) {
      const errorText = await response.text()
      throw new Error(`❌ Agent Orchestrator API 请求失败: ${response.status} ${response.statusText}\n详情: ${errorText}`)
    }
    
    const data = await response.json()
    
    console.log('📦 Agent Orchestrator 响应:', data)
    
    // 处理不同的响应状态
    if (data.status === 'success') {
      // result may be a JSON string from finance_agent (needs parsing)
      let parsedResult = data.result

      // If result is a JSON string, parse it to get the structured data
      if (typeof parsedResult === 'string') {
        try {
          parsedResult = JSON.parse(parsedResult)
        } catch (e) {
          // If parsing fails, keep it as string
          console.warn('Could not parse result as JSON:', e)
        }
      }

      // Extract message from parsed result (if it has message field)
      let successMessage = parsedResult?.message || parsedResult || 'No response'
      if (typeof successMessage === 'object') {
        successMessage = JSON.stringify(successMessage)
      }

      return {
        success: true,
        message: successMessage,
        data: parsedResult,  // Use parsed result, not raw string
        needsHumanFeedback: false,
        quotationData: null, // Orchestrator handles extraction internally now
        ui_action: data.ui_action || null,
        attached_document: data.attached_document || null,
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
 * @returns {Promise} Finance Agent 的响应
 */
export const callFinanceDirect = async (message, intent) => {
  try {
    const endpoint = `${BACKEND_CONFIG.baseURL}/agent/finance`

    console.log('🚀 调用 Finance Agent API:', endpoint)
    console.log('📝 Session ID:', formatSessionId(currentSessionId))
    console.log('💬 Message:', message)
    console.log('🎯 Intent:', intent)

    const response = await fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      body: JSON.stringify({
        message,
        intent,
        session_id: currentSessionId
      }),
      signal: AbortSignal.timeout(BACKEND_CONFIG.timeout)
    })

    if (!response.ok) {
      const errorText = await response.text()
      throw new Error(`❌ Finance Agent API 请求失败: ${response.status} ${response.statusText}\n详情: ${errorText}`)
    }

    const data = await response.json()

    console.log('📦 Finance Agent 响应:', data)

    // 处理不同的响应状态
    if (data.status === 'success') {
      let successMessage = data.result || 'No response'
      if (typeof successMessage === 'object') {
        successMessage = JSON.stringify(successMessage)
      }

      return {
        success: true,
        message: successMessage,
        data: data.result,
        needsHumanFeedback: false,
        quotationData: null,
        attached_document: data.attached_document || null,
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
 * @returns {Promise} 反馈响应
 */
export const sendHumanFeedback = async (feedback) => {
  try {
    // ⚠️ 注意：通常 Resume 使用与 Call 相同的 endpoint（带 session_id），
    // 或者如果后端有专门的 /resume-flow 路由，请确保 config 中已定义。
    // 这里默认回退到 callAgentOrchestrator 路径，因为 LangGraph 通常通过再次调用来恢复。
    const endpointPath = BACKEND_CONFIG.endpoints.resumeAgentOrchestrator || BACKEND_CONFIG.endpoints.callAgentOrchestrator
    const endpoint = `${BACKEND_CONFIG.baseURL}${endpointPath}`

    console.log('🤝 发送人工反馈至:', endpoint)
    console.log('📝 Session ID:', formatSessionId(currentSessionId))

    const response = await fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept': 'application/json'
      },
      body: JSON.stringify({
        message: feedback,
        session_id: currentSessionId
      }),
      signal: AbortSignal.timeout(BACKEND_CONFIG.timeout)
    })

    if (!response.ok) {
      const errorText = await response.text()
      throw new Error(`人工反馈请求失败: ${response.status} ${response.statusText}\n详情: ${errorText}`)
    }

    const data = await response.json()
    console.log('📦 反馈响应:', data)

    // Resume 后的响应逻辑通常与 callAgentOrchestrator 相同
    let message = data.result
    if (typeof message === 'object') {
       // 如果结果是对象（例如包含 status: success），提取消息
       message = message.message || message.messages || JSON.stringify(message)
    }

    return {
      success: data.status === 'success',
      message: message || '反馈已接收',
      data: data.result,
      // 如果 resume 后还需要继续反馈，后端会再次返回 interrupt
      needsHumanFeedback: data.status === 'interrupt'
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
