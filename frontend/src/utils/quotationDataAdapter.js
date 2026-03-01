/**
 * 报价单数据格式转换工具
 * 将后端返回的quotation_data格式转换为前端QuotationSheet组件期望的格式
 */

/**
 * 转换后端报价单数据格式为前端格式
 * @param {Object} backendData - 后端返回的quotation_data
 * @returns {Object} 前端QuotationSheet期望的格式
 */
export const adaptQuotationData = (backendData) => {
  if (!backendData) {
    return null
  }

  // 转换项目列表格式
  const adaptedItems = (backendData.project_items || []).map((item, index) => ({
    sequence: item.no || (index + 1),
    project: item.content || item.description || '',
    quantity: item.quantity || 1,
    unit: item.unit || 'Lot',
    unitPrice: item.unit_price || item.price || '0.00',
    totalPrice: item.subtotal || item.total || '0.00'
  }))

  // 转换总金额格式（如果后端返回的是字符串，保持原样；如果是数字，添加货币前缀）
  let totalAmount = backendData.total_amount || '0.00'
  if (typeof totalAmount === 'number') {
    const currency = backendData.currency || 'MOP'
    totalAmount = `${currency} $ ${totalAmount.toFixed(2)}`
  } else if (typeof totalAmount === 'string' && !totalAmount.includes('MOP') && !totalAmount.includes('$')) {
    const currency = backendData.currency || 'MOP'
    totalAmount = `${currency} $ ${totalAmount}`
  }

  // 转换版本号（将revision字符串转换为版本号格式）
  let quotationVersion = '1.0'
  if (backendData.revision) {
    const revisionNum = parseInt(backendData.revision, 10)
    if (!isNaN(revisionNum)) {
      quotationVersion = (revisionNum / 10).toFixed(1)
    }
  }

  // 格式化日期
  let currentDate = backendData.date || new Date().toLocaleDateString('zh-CN')
  if (currentDate && typeof currentDate === 'string') {
    // 如果日期格式是YYYY-MM-DD，转换为中文格式
    if (currentDate.match(/^\d{4}-\d{2}-\d{2}$/)) {
      const dateObj = new Date(currentDate)
      currentDate = dateObj.toLocaleDateString('zh-CN')
    }
  }

  // 构建前端格式
  const adaptedData = {
    quotationNumber: backendData.quotation_no || backendData.quotation_number || '',
    currentDate: currentDate,
    quotationVersion: quotationVersion,
    // 公司信息（从配置文件获取默认值，或从后端数据获取）
    companyName: backendData.company_name || '港珀工程顾问有限公司',
    companyNameEn: backendData.company_name_en || 'CHUIKPAR ENGINEERING CONSULTANCY, LTD.',
    businessType: backendData.business_type || '澳门 • Engineering Consultancy',
    // 客户信息
    clientName: backendData.client_name || '',
    phoneNumber: backendData.client_phone || '',
    address: backendData.client_address || '',
    // 项目信息
    projectName: backendData.project_name || '',
    // 项目明细
    items: adaptedItems.length > 0 ? adaptedItems : [
      {
        sequence: 1,
        project: '',
        quantity: 1,
        unit: 'Lot',
        unitPrice: '0.00',
        totalPrice: '0.00'
      }
    ],
    // 总金额
    totalAmount: totalAmount,
    // 备注（后端可能不返回，使用默认值）
    notes: backendData.notes || [
      '1.本报价单包括以下所有费用除额外工作',
      '2.本报价单按现场实际作为开设数量',
      '3.本工程不包括税费',
      '4.若因客情用申报后如果得到回答'
    ],
    // 签名信息（后端可能不返回）
    managerSignature: backendData.manager_signature || null,
    managerSignDate: backendData.manager_sign_date || null,
    technicianSignature: backendData.technician_signature || null,
    technicianSignDate: backendData.technician_sign_date || null,
  }

  return adaptedData
}

/**
 * 从 Agent Orchestrator 响应中提取报价单数据
 * @param {Object} orchestratorResponse - Agent Orchestrator 的响应对象
 * @returns {Object|null} 转换后的报价单数据，如果没有则返回null
 */
export const extractQuotationFromAgentOrchestrator = (orchestratorResponse) => {
  if (!orchestratorResponse) {
    return null
  }

  // 检查多个可能的数据路径（按优先级顺序）
  let quotationData = null

  // 路径1: result.quotation_data (如果聚合器在顶层提取了数据)
  if (orchestratorResponse.quotation_data) {
    quotationData = orchestratorResponse.quotation_data
  }
  // 路径2: agent_responses.finance_agent.quotation_response.quotation_data (主要路径)
  // 根据后端 orchestrator 结构，final_response包含agent_responses，其中finance_agent返回quotation_response
  else if (orchestratorResponse.agent_responses?.finance_agent?.quotation_response?.quotation_data) {
    quotationData = orchestratorResponse.agent_responses.finance_agent.quotation_response.quotation_data
  }
  // 路径3: 备用路径 - 直接检查finance_agent响应
  else if (orchestratorResponse.agent_responses?.finance_agent) {
    const financeAgentResponse = orchestratorResponse.agent_responses.finance_agent
    // 检查quotation_response结构
    if (financeAgentResponse.quotation_response?.quotation_data) {
      quotationData = financeAgentResponse.quotation_response.quotation_data
    }
  }

  // 如果找到了数据，进行格式转换
  if (quotationData) {
    return adaptQuotationData(quotationData)
  }

  return null
}

export default {
  adaptQuotationData,
  extractQuotationFromAgentOrchestrator
}
