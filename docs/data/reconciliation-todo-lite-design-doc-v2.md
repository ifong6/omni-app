# reconciliation-todo-lite-design-doc-v2.md

> 版本：v2（整合版）  
> 方向：**适合老板 / 运营的轻量版（To-do 驱动）对账审核工作台**  
> 更新点：
> 1. 所有示例中的审核人由 **Emma** 更新为 **Monday**
> 2. 新增 **完整异常队列页**（wireframe + React/Tailwind skeleton）
> 3. 新增 **字段对比组件（Field Diff Compare）**（UI/UX 说明 + TSX skeleton）

---

## 0. 文档目标（你可以直接交给设计 / 前端）

本设计文档定义一个 **AI + Human-in-the-loop（人机协同）** 的对账审核 UI，重点面向：

- 老板 / 创始人
- 运营负责人
- 非专业会计背景的业务人员

### 核心目标（To-do 驱动）
让用户在 **10–20 分钟内**完成关键异常处理，而不是陷入复杂会计报表。

### 页面定位
当用户点击“对账异常通知”后，进入的是一个：

- **可决策工作台（Decision Workspace）**
- 不是普通详情页
- 不是单纯报表页

---

## 1. 核心设计原则（老板/运营友好）

### 1.1 To-do First（待办优先）
先展示“**你现在要处理什么**”，再展示完整数据细节。

### 1.2 Summary + Evidence（总结 + 证据）
AI 先给结论，但用户随时能看到证据（字段对比、来源数据、触发规则）。

### 1.3 Low Cognitive Load（低认知负担）
减少会计术语，强化“风险金额 / 异常数量 / 建议动作 / 下一步”。

### 1.4 Human-in-the-loop（人做最终决定）
AI 提供建议，不越权落地。用户可：

- 批准
- 修改后批准
- 拒绝建议
- 标记在途
- 请求凭证
- 升级处理 / 指派

### 1.5 Auditability（可审计）
所有操作写入审计轨迹，便于追责与复盘。

---

## 2. 页面信息架构（轻量版）

建议一个页面内完成 80% 操作，结构如下：

1. **顶部上下文区**
   - 周期、异常数量、风险金额、AI 可处理数量、审核人（Monday）
2. **关键指标卡（KPI Cards）**
   - 已匹配率 / 高风险数 / 待补资料 / 节省时间
3. **AI 总结**
   - 一句话摘要 + 推荐动作 + 置信度
4. **图表区**
   - 异常类型分布（条形图）
   - 时间线峰值图（预留）
5. **待办清单（Top Actions）**
   - 老板/运营当下应该处理的 3–6 条
6. **异常详情抽屉（HITL 核心）**
   - 字段对比 + AI解释 + 人工动作
7. **完整异常队列页**
   - 筛选 / 搜索 / 排序 / 批量操作
8. **批量确认弹窗**
9. **处理结果 + 审计轨迹**

---

## 3. 12-column Grid 规范（桌面版）

### 3.1 画布建议
- 内容区最大宽度：`1280px`
- 左右页边距：`24px`
- Grid：`12 columns`
- Gutter（列间距）：`16px`
- Spacing 基线：`8px`（8/12/16/24/32）

### 3.2 Grid 分配（主工作台）
- Header / Context：`col-span-12`
- KPI Cards：`col-span-12`（4张卡，每张 `col-span-3`）
- AI Summary：`col-span-5`
- Visualization：`col-span-7`
- Top Actions（To-do）：`col-span-8`
- Audit / Next Steps：`col-span-4`
- 详情抽屉：固定右侧 overlay（不受主 grid 限制）

### 3.3 Grid 分配（完整异常队列页）
- Header + Filter Bar：`col-span-12`
- Queue Table/List：`col-span-8`
- Right Sidebar（统计 + 批量动作 + 审计）：`col-span-4`

---

## 4. ASCII Wireframe（12-column 标注）— 主工作台（To-do 驱动）

```text
Desktop / 12-column Grid (max-width 1280)
Cols: |01|02|03|04|05|06|07|08|09|10|11|12|

┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ [Header / Context] col-span-12                                                               │
│ |01|02|03|04|05|06|07|08|09|10|11|12|                                                         │
│ 对账审核（2026年1月） · 12条异常 · 风险金额 $18,240 · AI可处理 7 条 · 4 条需你确认          │
│ 账户: HSBC-001   最近同步: 10:42 AM   审核人: Monday                                         │
│ [批量批准低风险] [导出报告] [指派]                                                            │
└──────────────────────────────────────────────────────────────────────────────────────────────┘

┌──────────────────────┬──────────────────────┬──────────────────────┬──────────────────────┐
│ KPI Card (col 1-3)   │ KPI Card (col 4-6)   │ KPI Card (col 7-9)   │ KPI Card (col 10-12) │
│ 已匹配率 94%         │ 高风险 4 条         │ 待补资料 3 条        │ 节省时间 ~42 分钟    │
└──────────────────────┴──────────────────────┴──────────────────────┴──────────────────────┘

┌───────────────────────────────────────┬──────────────────────────────────────────────────────┐
│ AI Summary (col 1-5)                  │ Visualization (col 6-12)                            │
│ |01|02|03|04|05|                      │ |06|07|08|09|10|11|12|                              │
│ "大多数问题为时间差；仅2条需要追资料" │ [异常类型分布条形图]                                 │
│ • 建议先处理高风险缺失记录            │ [时间线峰值图（可选）]                               │
│ • 低风险项可批量批准                  │                                                      │
│ • 综合置信度 86%                      │                                                      │
│ [查看全部异常] [只看需人工]           │                                                      │
└───────────────────────────────────────┴──────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┬──────────────────────────────┐
│ Top Actions / To-do List (col 1-8)                          │ Right Rail / Audit (col 9-12)│
│ |01|02|03|04|05|06|07|08|                                   │ |09|10|11|12|                │
│ 你现在需要处理的 4 件事                                      │ 审计轨迹（最近）             │
│                                                              │ • 10:58 Monday 批准 7 条AI建议│
│ 1) BK-2410 内部缺失（$8,200） [去处理] [请求凭证]            │ • 10:58 系统创建手续费调整    │
│    原因：未找到内部记录                                      │ • 10:59 Monday 升级给财务经理 │
│                                                              │                              │
│ 2) BK-2391 金额差异（$20手续费） [批准] [修改后批准]         │ 下一步建议                    │
│    原因：差额模式匹配银行手续费                              │ • 请求 BK-2410 收款凭证       │
│                                                              │ • 跟进在途款项（预计1天）     │
│ 3) BK-2477 疑似重复收据 [对比] [拒绝建议]                    │ [查看完整审计日志]            │
│                                                              │                              │
│ 4) BK-2480 时间差（在途款项） [标记在途] [忽略本次]          │                              │
│                                                              │                              │
│ [打开完整异常队列]                                           │                              │
└──────────────────────────────────────────────────────────────┴──────────────────────────────┘
```

---

## 5. ASCII Wireframe — 异常详情抽屉（HITL 核心）

```text
Right Drawer (overlay, width ~ 460-560px)

┌──────────────────────────────────────────────────────────┐
│ 异常详情：BK-2410（内部缺失）                            │
│ 优先级：高   AI置信度：64%   建议：请求凭证后决定是否补录 │
├──────────────────────────────────────────────────────────┤
│ [Tabs] 概览 | 字段对比 | 原始数据 | 审计历史             │
├──────────────────────────────────────────────────────────┤
│ 概览                                                     │
│ • 银行流水存在，内部平台未找到匹配记录                  │
│ • 金额：$8,200   日期：2026-01-15   付款方：ACME        │
│                                                          │
│ AI 原因解释                                              │
│ • 参考号相似度低于阈值                                   │
│ • 金额与日期匹配候选为空                                 │
│ • 建议先请求收款凭证，再决定是否补录                     │
│ [查看字段对比] [打开原始数据]                            │
├──────────────────────────────────────────────────────────┤
│ 人工备注                                                 │
│ [____________________________________________________]   │
├──────────────────────────────────────────────────────────┤
│ [拒绝建议] [请求凭证] [升级处理] [批准并应用]            │
└──────────────────────────────────────────────────────────┘
```

---

## 6. ASCII Wireframe — 完整异常队列页（新增）

> 目标：和主工作台风格一致，但更适合批量筛选、排序、搜索与多条处理。

### 6.1 桌面版（12-column）

```text
Desktop / Full Exception Queue
Cols: |01|02|03|04|05|06|07|08|09|10|11|12|

┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ [Queue Header + Filters] col-span-12                                                         │
│ 完整异常队列（2026年1月） · 共 12 条 · 风险金额 $18,240                                     │
│ [搜索: 交易ID/付款方/金额] [全部状态▼] [优先级▼] [异常类型▼] [AI置信度▼] [重置] [导出CSV]   │
│ 快捷筛选: [高风险] [待补资料] [AI可处理] [待人工] [已处理]                                  │
└──────────────────────────────────────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┬──────────────────────────────┐
│ Queue Table/List (col 1-8)                                  │ Right Sidebar (col 9-12)     │
│                                                              │                              │
│ [ ] 全选   已选 0 条   [批量批准] [批量标记在途] [批量指派]  │ 本期统计                      │
│ ┌──────────────────────────────────────────────────────────┐ │ • 总异常：12                 │
│ │Pri│状态│日期 │交易ID │类型      │金额   │AI建议 │置信度│ │ • 高风险：4                 │
│ ├──────────────────────────────────────────────────────────┤ │ • 待补资料：3               │
│ │高 │待复核│1/15│BK-2410│内部缺失  │8200   │请求凭证│64% │ │ • AI可处理：7               │
│ │高 │AI可处│1/12│BK-2391│金额差异  │2500   │补手续费│78% │ │                              │
│ │中 │AI可处│1/21│BK-2480│时间差    │1150   │标在途  │91% │ │ 批量操作提示                  │
│ │中 │待复核│1/20│BK-2477│疑似重复  │960    │人工对比│72% │ │ • 仅对 AI可处理项开放批量批准 │
│ │...                                                              │ • 批量前显示影响预览        │
│ └──────────────────────────────────────────────────────────┘ │                              │
│ [上一页] 1 2 3 [下一页]                                        │ 最近审计                      │
│                                                                │ • 10:58 Monday 批量批准7条   │
│ 点击行 -> 打开右侧详情抽屉 / 底部详情面板                      │ • 10:59 Monday 请求BK-2410凭证│
└──────────────────────────────────────────────────────────────┴──────────────────────────────┘
```

### 6.2 移动端（卡片列表）

```text
Mobile / Full Queue (Card List)

┌──────────────────────────────┐
│ 完整异常队列（12）           │
│ [搜索] [筛选] [排序]         │
├──────────────────────────────┤
│ [ ] BK-2410 内部缺失         │
│ 高优先级 · 待人工复核 · 64%   │
│ 金额：$8,200                │
│ [去处理] [请求凭证]          │
├──────────────────────────────┤
│ [ ] BK-2391 金额差异         │
│ 高优先级 · AI可处理 · 78%     │
│ 金额：$2,500                │
│ [批准] [修改后批准]          │
├──────────────────────────────┤
│ [ ] BK-2480 时间差           │
│ 中优先级 · AI可处理 · 91%     │
│ 金额：$1,150                │
│ [标记在途] [去处理]          │
└──────────────────────────────┘
```

---

## 7. ASCII Wireframe — Field Diff Compare（新增，HITL 信任感核心）

> 这是“AI 可解释性”的关键，不然用户只会看到结论，不知道依据。

### 7.1 设计目标
让用户在 **10–20 秒内**看懂：
- 哪些字段匹配了
- 哪些字段不匹配
- 差异值是多少
- AI 为什么给这个建议

### 7.2 字段对比组件布局（桌面）

```text
Field Diff Compare (within Drawer tab or inline panel)

┌──────────────────────────────────────────────────────────────────────────────┐
│ 字段对比：银行流水 vs 内部收款记录                                           │
│ 匹配评分：78/100  · 建议：补录手续费                                         │
├──────────────┬─────────────────────────────┬─────────────────────────────┬────┤
│ 字段         │ 银行流水（Source A）        │ 内部记录（Source B）        │结果│
├──────────────┼─────────────────────────────┼─────────────────────────────┼────┤
│ 日期         │ 2026-01-12                  │ 2026-01-12                  │✅  │
│ 参考号       │ BK-2391                      │ RCPT-882                    │⚠️  │
│ 付款方       │ ACME                         │ ACME                        │✅  │
│ 金额         │ 2,500.00                     │ 2,480.00                    │❌  │
│ 手续费       │ 20.00                        │ 0.00                        │❌  │
│ 币种         │ USD                          │ USD                         │✅  │
│ 备注/摘要    │ Client Payment - ACME        │ ACME Jan payment            │⚠️  │
├──────────────┴─────────────────────────────┴─────────────────────────────┴────┤
│ 差异摘要                                                                      │
│ • 金额差异 = $20.00（与常见银行手续费模式一致）                               │
│ • 日期/付款方一致，实体匹配较强                                               │
│ • 参考号不一致但可接受（不同系统编码）                                         │
│ [查看匹配规则] [查看原始行 JSON] [复制差异摘要]                               │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 7.3 移动端（折叠式）
- 每个字段一行卡片
- 使用状态图标（✅⚠️❌）
- “差异摘要”固定在底部或折叠区顶部

---

## 8. 状态与交互（必须提前定）

### 8.1 页面状态
- `loading`
- `ready`
- `empty`
- `error`
- `syncing`

### 8.2 异常项状态
- `needs_review`（待人工复核）
- `ai_fixable`（AI可处理）
- `pending_docs`（待补资料）
- `in_transit`（在途）
- `approved`（已批准）
- `rejected`（已拒绝）
- `escalated`（已升级）
- `resolved`（已解决）

### 8.3 字段对比状态（Field Diff）
- `match`（✅）
- `partial`（⚠️）
- `mismatch`（❌）
- `missing`（—）

---

## 9. 文案规范（老板/运营友好）

### 9.1 术语替换建议
不用：
- 借贷平衡 / 冲销 / 科目偏差

改用：
- 金额差异
- 缺少内部记录
- 疑似重复
- 在途款项
- 待补资料

### 9.2 按钮文案统一
- 批准
- 修改后批准
- 拒绝建议
- 标记在途
- 请求凭证
- 升级处理
- 打开完整异常队列

### 9.3 AI解释风格
- 先结论
- 再原因
- 最后建议动作

示例：
> 差额 $20 与常见银行手续费模式一致，建议补录手续费后关联两条记录。

---

## 10. 主工作台 React/Tailwind Skeleton（更新为 Monday）

> 以下是可复制开工的单文件 wireframe（示例）。  
> **重点：已将示例审核人 / 审计日志全部替换为 Monday。**

```tsx
"use client";

import React, { useMemo, useState } from "react";

type ExceptionStatus =
  | "needs_review"
  | "ai_fixable"
  | "pending_docs"
  | "in_transit"
  | "approved"
  | "rejected"
  | "escalated"
  | "resolved";

type Priority = "high" | "medium" | "low";

type TodoItem = {
  id: string;
  title: string;
  reason: string;
  amount: number;
  priority: Priority;
  aiConfidence: number;
  suggestedAction: string;
  status: ExceptionStatus;
  category: "missing_internal" | "amount_mismatch" | "duplicate" | "timing_diff";
  date: string;
  payer?: string;
};

type AuditLog = {
  id: string;
  time: string;
  text: string;
};

const mockTodos: TodoItem[] = [
  {
    id: "BK-2410",
    title: "内部缺失记录",
    reason: "未找到匹配内部记录",
    amount: 8200,
    priority: "high",
    aiConfidence: 64,
    suggestedAction: "请求凭证后决定是否补录",
    status: "needs_review",
    category: "missing_internal",
    date: "2026-01-15",
    payer: "ACME",
  },
  {
    id: "BK-2391",
    title: "金额差异（疑似手续费）",
    reason: "差额 $20 与常见银行手续费模式一致",
    amount: 2500,
    priority: "high",
    aiConfidence: 78,
    suggestedAction: "补录手续费",
    status: "ai_fixable",
    category: "amount_mismatch",
    date: "2026-01-12",
    payer: "ACME",
  },
  {
    id: "BK-2477",
    title: "疑似重复收据",
    reason: "相同金额 + 相近时间 + 相似付款方",
    amount: 960,
    priority: "medium",
    aiConfidence: 72,
    suggestedAction: "人工对比确认",
    status: "needs_review",
    category: "duplicate",
    date: "2026-01-20",
    payer: "Beta LLC",
  },
  {
    id: "BK-2480",
    title: "时间差（在途款项）",
    reason: "内部记录比银行晚 1 天",
    amount: 1150,
    priority: "medium",
    aiConfidence: 91,
    suggestedAction: "标记在途",
    status: "ai_fixable",
    category: "timing_diff",
    date: "2026-01-21",
    payer: "Gamma Co",
  },
];

const initialAudit: AuditLog[] = [
  { id: "a1", time: "10:58", text: "Monday 批准 7 条 AI 建议" },
  { id: "a2", time: "10:58", text: "系统创建手续费调整记录" },
  { id: "a3", time: "10:59", text: "Monday 将 BK-2410 升级给财务经理" },
];

function cn(...classes: Array<string | false | null | undefined>) {
  return classes.filter(Boolean).join(" ");
}

function formatCurrency(n: number) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(n);
}

function priorityBadgeClass(priority: Priority) {
  switch (priority) {
    case "high":
      return "bg-red-50 text-red-700 ring-red-200";
    case "medium":
      return "bg-amber-50 text-amber-700 ring-amber-200";
    case "low":
      return "bg-slate-50 text-slate-700 ring-slate-200";
  }
}

function statusLabel(status: ExceptionStatus) {
  switch (status) {
    case "needs_review":
      return "待人工复核";
    case "ai_fixable":
      return "AI可处理";
    case "pending_docs":
      return "待补资料";
    case "in_transit":
      return "在途";
    case "approved":
      return "已批准";
    case "rejected":
      return "已拒绝";
    case "escalated":
      return "已升级";
    case "resolved":
      return "已解决";
    default:
      return status;
  }
}

function getCategoryLabel(category: TodoItem["category"]) {
  switch (category) {
    case "missing_internal":
      return "内部缺失";
    case "amount_mismatch":
      return "金额差异";
    case "duplicate":
      return "疑似重复";
    case "timing_diff":
      return "时间差";
  }
}

export default function ReconciliationTodoLitePage() {
  const [todos, setTodos] = useState<TodoItem[]>(mockTodos);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>(initialAudit);
  const [selectedId, setSelectedId] = useState<string | null>("BK-2410");
  const [activeFilter, setActiveFilter] = useState<"all" | "needs_review" | "ai_fixable">("all");

  const selected = useMemo(
    () => todos.find((t) => t.id === selectedId) ?? null,
    [todos, selectedId]
  );

  const filteredTodos = useMemo(() => {
    if (activeFilter === "all") return todos;
    return todos.filter((t) => t.status === activeFilter);
  }, [todos, activeFilter]);

  const stats = useMemo(() => {
    const highRiskCount = todos.filter((t) => t.priority === "high").length;
    const pendingDocsCount = todos.filter((t) => t.status === "pending_docs").length;
    const aiFixableCount = todos.filter((t) => t.status === "ai_fixable").length;
    const totalFlaggedAmount = todos.reduce((sum, t) => sum + t.amount, 0);

    return {
      matchRate: 94,
      highRiskCount,
      pendingDocsCount,
      estimatedTimeSavedMinutes: 42,
      aiFixableCount,
      totalFlaggedAmount,
    };
  }, [todos]);

  const distribution = useMemo(() => {
    const map = {
      timing_diff: 0,
      amount_mismatch: 0,
      missing_internal: 0,
      duplicate: 0,
    };
    for (const t of todos) map[t.category] += 1;
    return [
      { label: "时间差", key: "timing_diff", count: map.timing_diff },
      { label: "金额差异", key: "amount_mismatch", count: map.amount_mismatch },
      { label: "内部缺失", key: "missing_internal", count: map.missing_internal },
      { label: "疑似重复", key: "duplicate", count: map.duplicate },
    ];
  }, [todos]);

  const maxBar = Math.max(...distribution.map((d) => d.count), 1);

  function pushAudit(text: string) {
    const now = new Date();
    const time = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    setAuditLogs((prev) => [{ id: crypto.randomUUID(), time, text }, ...prev].slice(0, 8));
  }

  function updateStatus(id: string, status: ExceptionStatus, auditText: string) {
    setTodos((prev) => prev.map((t) => (t.id === id ? { ...t, status } : t)));
    pushAudit(auditText);
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
                <span className="rounded-full bg-slate-100 px-2 py-1">HSBC-001</span>
                <span>2026年1月对账审核</span>
                <span>•</span>
                <span>最近同步 10:42 AM</span>
                <span>•</span>
                <span>审核人 Monday</span>
              </div>
              <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">
                12条异常 · 风险金额 {formatCurrency(stats.totalFlaggedAmount)} · AI可处理 {stats.aiFixableCount} 条 · 4条需你确认
              </h1>
              <p className="text-sm text-slate-600">轻量审核模式（To-do 驱动）</p>
            </div>

            <div className="flex flex-wrap gap-2">
              <button className="rounded-xl bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800">
                批量批准低风险
              </button>
              <button className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-medium hover:bg-slate-50">
                导出报告
              </button>
              <button className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-medium hover:bg-slate-50">
                指派
              </button>
            </div>
          </div>
        </section>

        <section className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard title="已匹配率" value={`${stats.matchRate}%`} hint="本期对账覆盖率" />
          <KpiCard title="高风险异常" value={`${stats.highRiskCount} 条`} hint="优先处理" />
          <KpiCard title="待补资料" value={`${stats.pendingDocsCount} 条`} hint="可发起请求" />
          <KpiCard title="预计节省时间" value={`~${stats.estimatedTimeSavedMinutes} 分钟`} hint="基于AI建议与批量处理" />
        </section>

        <section className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-12">
          <div className="xl:col-span-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">AI 总结</h2>
              <span className="text-xs text-slate-500">综合置信度 86%</span>
            </div>

            <div className="mt-4 rounded-xl bg-slate-50 p-4 text-sm leading-6 text-slate-700">
              大多数问题为时间差或小额手续费差异；仅少数项需要你确认或追资料。建议先处理高风险的“内部缺失”，其余低风险项可批量批准。
            </div>

            <ul className="mt-4 space-y-2 text-sm text-slate-700">
              <li>• 优先处理：内部缺失（高风险）</li>
              <li>• 可批量处理：时间差 / 高置信度手续费差异</li>
              <li>• 待资料：缺少收款凭证的项目</li>
            </ul>

            <div className="mt-4 flex flex-wrap gap-2">
              <FilterPill active={activeFilter === "all"} onClick={() => setActiveFilter("all")} label="全部" />
              <FilterPill active={activeFilter === "needs_review"} onClick={() => setActiveFilter("needs_review")} label="需人工" />
              <FilterPill active={activeFilter === "ai_fixable"} onClick={() => setActiveFilter("ai_fixable")} label="AI可处理" />
            </div>
          </div>

          <div className="xl:col-span-7 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">异常类型分布</h2>
              <button className="text-sm text-slate-600 hover:text-slate-900">查看时间线趋势</button>
            </div>

            <div className="mt-4 space-y-3">
              {distribution.map((d) => (
                <div key={d.key} className="grid grid-cols-[88px_1fr_40px] items-center gap-3">
                  <div className="text-sm text-slate-600">{d.label}</div>
                  <div className="h-3 rounded-full bg-slate-100">
                    <div className="h-3 rounded-full bg-slate-700" style={{ width: `${(d.count / maxBar) * 100}%` }} />
                  </div>
                  <div className="text-right text-sm font-medium text-slate-700">{d.count}</div>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-12">
          <div className="xl:col-span-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">你现在需要处理的事项</h2>
              <button className="text-sm text-slate-600 hover:text-slate-900">打开完整异常队列</button>
            </div>

            <div className="mt-4 space-y-3">
              {filteredTodos.map((item, idx) => (
                <div key={item.id} className={cn("rounded-xl border p-4", selectedId === item.id ? "border-slate-900 bg-slate-50" : "border-slate-200 bg-white")}>
                  <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold">{idx + 1}) {item.id} {item.title}</span>
                        <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset", priorityBadgeClass(item.priority))}>
                          {item.priority === "high" ? "高优先级" : item.priority === "medium" ? "中优先级" : "低优先级"}
                        </span>
                        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{statusLabel(item.status)}</span>
                      </div>
                      <p className="mt-2 text-sm text-slate-700">
                        金额：<span className="font-medium">{formatCurrency(item.amount)}</span> · 类型：{getCategoryLabel(item.category)} · 原因：{item.reason}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">AI建议：{item.suggestedAction}（置信度 {item.aiConfidence}%）</p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button onClick={() => setSelectedId(item.id)} className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50">
                        去处理
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <aside className="xl:col-span-4 space-y-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-base font-semibold">审计轨迹（最近）</h3>
              <div className="mt-4 space-y-3">
                {auditLogs.map((log) => (
                  <div key={log.id} className="rounded-lg bg-slate-50 p-3">
                    <div className="text-xs text-slate-500">{log.time}</div>
                    <div className="mt-1 text-sm text-slate-700">{log.text}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-base font-semibold">下一步建议</h3>
              <ul className="mt-3 space-y-2 text-sm text-slate-700">
                <li>• 请求 BK-2410 对应收款凭证</li>
                <li>• 复核疑似重复项（2条）</li>
                <li>• 跟进在途款项（预计1天）</li>
              </ul>
            </div>
          </aside>
        </section>
      </div>

      {selected && (
        <div className="fixed inset-y-0 right-0 z-40 w-full max-w-xl border-l border-slate-200 bg-white shadow-2xl">
          <div className="flex h-full flex-col">
            <div className="border-b border-slate-200 p-5">
              <h2 className="text-lg font-semibold">异常详情：{selected.id}（{selected.title}）</h2>
              <p className="mt-1 text-sm text-slate-600">
                优先级：{selected.priority === "high" ? "高" : selected.priority === "medium" ? "中" : "低"} · AI置信度：{selected.aiConfidence}% · 建议动作：{selected.suggestedAction}
              </p>
            </div>
            <div className="flex-1 overflow-y-auto p-5 text-sm text-slate-700">详情内容（可嵌入 FieldDiffCompare 组件）</div>
            <div className="border-t border-slate-200 p-4">
              <div className="flex flex-wrap gap-2">
                <button className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm hover:bg-slate-50">拒绝建议</button>
                <button className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm hover:bg-slate-50">请求凭证</button>
                <button className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm hover:bg-slate-50">升级处理</button>
                <button className="ml-auto rounded-lg bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800">批准并应用</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function KpiCard({ title, value, hint }: { title: string; value: string; hint: string }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="text-sm text-slate-600">{title}</div>
      <div className="mt-2 text-xl font-semibold tracking-tight">{value}</div>
      <div className="mt-1 text-xs text-slate-500">{hint}</div>
    </div>
  );
}

function FilterPill({
  active,
  onClick,
  label,
}: {
  active: boolean;
  onClick: () => void;
  label: string;
}) {
  return (
    <button
      onClick={onClick}
      className={active
        ? "rounded-full bg-slate-900 px-3 py-1.5 text-sm text-white"
        : "rounded-full border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"}
    >
      {label}
    </button>
  );
}
```

---

## 11. 完整异常队列页 React/Tailwind Skeleton（新增）

> 和主工作台风格保持一致；适合批量处理与筛选。  
> 可作为 `/reconciliation/queue/page.tsx`。

```tsx
"use client";

import React, { useMemo, useState } from "react";

type ExceptionStatus =
  | "needs_review"
  | "ai_fixable"
  | "pending_docs"
  | "in_transit"
  | "approved"
  | "rejected"
  | "escalated"
  | "resolved";

type Priority = "high" | "medium" | "low";

type ExceptionRow = {
  id: string;
  date: string;
  type: "missing_internal" | "amount_mismatch" | "duplicate" | "timing_diff";
  amount: number;
  priority: Priority;
  aiConfidence: number;
  status: ExceptionStatus;
  aiSuggestion: string;
  payer?: string;
};

const seedRows: ExceptionRow[] = [
  { id: "BK-2410", date: "2026-01-15", type: "missing_internal", amount: 8200, priority: "high", aiConfidence: 64, status: "needs_review", aiSuggestion: "请求凭证", payer: "ACME" },
  { id: "BK-2391", date: "2026-01-12", type: "amount_mismatch", amount: 2500, priority: "high", aiConfidence: 78, status: "ai_fixable", aiSuggestion: "补录手续费", payer: "ACME" },
  { id: "BK-2480", date: "2026-01-21", type: "timing_diff", amount: 1150, priority: "medium", aiConfidence: 91, status: "ai_fixable", aiSuggestion: "标记在途", payer: "Gamma Co" },
  { id: "BK-2477", date: "2026-01-20", type: "duplicate", amount: 960, priority: "medium", aiConfidence: 72, status: "needs_review", aiSuggestion: "人工对比", payer: "Beta LLC" },
  { id: "BK-2499", date: "2026-01-24", type: "timing_diff", amount: 420, priority: "low", aiConfidence: 95, status: "ai_fixable", aiSuggestion: "标记在途", payer: "Omega Inc" },
];

function formatCurrency(n: number) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(n);
}
function typeLabel(t: ExceptionRow["type"]) {
  return ({
    missing_internal: "内部缺失",
    amount_mismatch: "金额差异",
    duplicate: "疑似重复",
    timing_diff: "时间差",
  } as const)[t];
}
function statusLabel(s: ExceptionStatus) {
  return ({
    needs_review: "待人工复核",
    ai_fixable: "AI可处理",
    pending_docs: "待补资料",
    in_transit: "在途",
    approved: "已批准",
    rejected: "已拒绝",
    escalated: "已升级",
    resolved: "已解决",
  } as const)[s];
}
function priorityBadge(p: Priority) {
  if (p === "high") return "bg-red-50 text-red-700 ring-red-200";
  if (p === "medium") return "bg-amber-50 text-amber-700 ring-amber-200";
  return "bg-slate-50 text-slate-700 ring-slate-200";
}

export default function ReconciliationQueuePage() {
  const [rows, setRows] = useState<ExceptionRow[]>(seedRows);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | ExceptionStatus>("all");
  const [typeFilter, setTypeFilter] = useState<"all" | ExceptionRow["type"]>("all");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [selectedRowId, setSelectedRowId] = useState<string | null>(rows[0]?.id ?? null);

  const filtered = useMemo(() => {
    return rows.filter((r) => {
      const q = query.trim().toLowerCase();
      const hitQ =
        !q ||
        r.id.toLowerCase().includes(q) ||
        (r.payer ?? "").toLowerCase().includes(q) ||
        String(r.amount).includes(q);
      const hitStatus = statusFilter === "all" || r.status === statusFilter;
      const hitType = typeFilter === "all" || r.type === typeFilter;
      return hitQ && hitStatus && hitType;
    });
  }, [rows, query, statusFilter, typeFilter]);

  const totals = useMemo(() => {
    const total = filtered.length;
    const riskAmount = filtered.reduce((s, r) => s + r.amount, 0);
    const highRisk = filtered.filter((r) => r.priority === "high").length;
    const aiFixable = filtered.filter((r) => r.status === "ai_fixable").length;
    return { total, riskAmount, highRisk, aiFixable };
  }, [filtered]);

  const selectedRow = filtered.find((r) => r.id === selectedRowId) ?? null;

  function toggleSelect(id: string) {
    setSelectedIds((prev) => prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]);
  }

  function toggleSelectAllCurrent() {
    const ids = filtered.map((r) => r.id);
    const allSelected = ids.every((id) => selectedIds.includes(id));
    setSelectedIds((prev) => {
      if (allSelected) return prev.filter((id) => !ids.includes(id));
      const merged = new Set([...prev, ...ids]);
      return Array.from(merged);
    });
  }

  function bulkApproveAiFixable() {
    const allowed = new Set(rows.filter((r) => r.status === "ai_fixable").map((r) => r.id));
    setRows((prev) =>
      prev.map((r) =>
        selectedIds.includes(r.id) && allowed.has(r.id) ? { ...r, status: "approved" } : r
      )
    );
    setSelectedIds([]);
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        {/* Header + Filters */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-2 lg:flex-row lg:items-end lg:justify-between">
              <div>
                <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">
                  完整异常队列（2026年1月）
                </h1>
                <p className="mt-1 text-sm text-slate-600">
                  共 {totals.total} 条 · 风险金额 {formatCurrency(totals.riskAmount)} · 高风险 {totals.highRisk} 条 · AI可处理 {totals.aiFixable} 条
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm hover:bg-slate-50">导出 CSV</button>
                <button className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm hover:bg-slate-50">返回工作台</button>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 lg:grid-cols-12">
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="搜索：交易ID / 付款方 / 金额"
                className="lg:col-span-5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-slate-400"
              />
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as any)}
                className="lg:col-span-3 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="all">全部状态</option>
                <option value="needs_review">待人工复核</option>
                <option value="ai_fixable">AI可处理</option>
                <option value="pending_docs">待补资料</option>
                <option value="approved">已批准</option>
                <option value="escalated">已升级</option>
              </select>
              <select
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value as any)}
                className="lg:col-span-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="all">全部类型</option>
                <option value="missing_internal">内部缺失</option>
                <option value="amount_mismatch">金额差异</option>
                <option value="duplicate">疑似重复</option>
                <option value="timing_diff">时间差</option>
              </select>
              <button
                onClick={() => { setQuery(""); setStatusFilter("all"); setTypeFilter("all"); }}
                className="lg:col-span-2 rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm hover:bg-slate-50"
              >
                重置筛选
              </button>
            </div>

            <div className="flex flex-wrap gap-2">
              <QuickPill label="高风险" onClick={() => { /* TODO: add dedicated filter */ }} />
              <QuickPill label="待补资料" onClick={() => setStatusFilter("pending_docs")} />
              <QuickPill label="AI可处理" onClick={() => setStatusFilter("ai_fixable")} />
              <QuickPill label="待人工" onClick={() => setStatusFilter("needs_review")} />
              <QuickPill label="已处理" onClick={() => setStatusFilter("approved")} />
            </div>
          </div>
        </section>

        <section className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-12">
          {/* Table/List */}
          <div className="xl:col-span-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-center gap-2">
              <label className="inline-flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  onChange={toggleSelectAllCurrent}
                  checked={filtered.length > 0 && filtered.every((r) => selectedIds.includes(r.id))}
                />
                全选（当前筛选）
              </label>
              <span className="text-sm text-slate-500">已选 {selectedIds.length} 条</span>
              <button
                onClick={bulkApproveAiFixable}
                className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm text-white hover:bg-slate-800 disabled:opacity-50"
                disabled={selectedIds.length === 0}
              >
                批量批准（仅AI可处理）
              </button>
              <button className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50">
                批量标记在途
              </button>
              <button className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50">
                批量指派
              </button>
            </div>

            {/* Desktop table */}
            <div className="mt-4 hidden overflow-x-auto xl:block">
              <table className="min-w-full text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-xs text-slate-500">
                    <th className="px-2 py-2"></th>
                    <th className="px-2 py-2">Pri</th>
                    <th className="px-2 py-2">状态</th>
                    <th className="px-2 py-2">日期</th>
                    <th className="px-2 py-2">交易ID</th>
                    <th className="px-2 py-2">类型</th>
                    <th className="px-2 py-2 text-right">金额</th>
                    <th className="px-2 py-2">AI建议</th>
                    <th className="px-2 py-2 text-right">置信度</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((r) => (
                    <tr
                      key={r.id}
                      onClick={() => setSelectedRowId(r.id)}
                      className="cursor-pointer border-b border-slate-100 hover:bg-slate-50"
                    >
                      <td className="px-2 py-3" onClick={(e) => e.stopPropagation()}>
                        <input type="checkbox" checked={selectedIds.includes(r.id)} onChange={() => toggleSelect(r.id)} />
                      </td>
                      <td className="px-2 py-3">
                        <span className={`inline-flex rounded-full px-2 py-0.5 text-xs ring-1 ring-inset ${priorityBadge(r.priority)}`}>
                          {r.priority === "high" ? "高" : r.priority === "medium" ? "中" : "低"}
                        </span>
                      </td>
                      <td className="px-2 py-3 text-sm text-slate-700">{statusLabel(r.status)}</td>
                      <td className="px-2 py-3 text-sm text-slate-700">{r.date.slice(5)}</td>
                      <td className="px-2 py-3 text-sm font-medium text-slate-900">{r.id}</td>
                      <td className="px-2 py-3 text-sm text-slate-700">{typeLabel(r.type)}</td>
                      <td className="px-2 py-3 text-right text-sm text-slate-700">{formatCurrency(r.amount)}</td>
                      <td className="px-2 py-3 text-sm text-slate-700">{r.aiSuggestion}</td>
                      <td className="px-2 py-3 text-right text-sm text-slate-700">{r.aiConfidence}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Mobile/Tablet cards */}
            <div className="mt-4 space-y-3 xl:hidden">
              {filtered.map((r) => (
                <div key={r.id} className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <input type="checkbox" checked={selectedIds.includes(r.id)} onChange={() => toggleSelect(r.id)} />
                        <span className="text-sm font-semibold">{r.id} {typeLabel(r.type)}</span>
                      </div>
                      <p className="mt-2 text-sm text-slate-700">
                        {statusLabel(r.status)} · {r.aiConfidence}% · {formatCurrency(r.amount)}
                      </p>
                      <p className="mt-1 text-xs text-slate-500">AI建议：{r.aiSuggestion}</p>
                    </div>
                    <button
                      onClick={() => setSelectedRowId(r.id)}
                      className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50"
                    >
                      去处理
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Right Sidebar */}
          <aside className="xl:col-span-4 space-y-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-base font-semibold">本期统计</h3>
              <ul className="mt-3 space-y-2 text-sm text-slate-700">
                <li>• 总异常：{totals.total}</li>
                <li>• 高风险：{totals.highRisk}</li>
                <li>• AI可处理：{totals.aiFixable}</li>
                <li>• 风险金额：{formatCurrency(totals.riskAmount)}</li>
              </ul>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-base font-semibold">批量操作提示</h3>
              <ul className="mt-3 space-y-2 text-sm text-slate-700">
                <li>• 仅对 AI可处理项开放批量批准</li>
                <li>• 批量前建议先看影响预览</li>
                <li>• 高风险项建议逐条复核</li>
              </ul>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="text-base font-semibold">当前选中详情</h3>
              {selectedRow ? (
                <div className="mt-3 text-sm text-slate-700">
                  <p className="font-medium text-slate-900">{selectedRow.id} {typeLabel(selectedRow.type)}</p>
                  <p className="mt-1">{statusLabel(selectedRow.status)} · {selectedRow.aiConfidence}%</p>
                  <p className="mt-1">金额：{formatCurrency(selectedRow.amount)}</p>
                  <p className="mt-1">AI建议：{selectedRow.aiSuggestion}</p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50">
                      打开详情抽屉
                    </button>
                    <button className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm text-white hover:bg-slate-800">
                      去处理
                    </button>
                  </div>
                </div>
              ) : (
                <p className="mt-3 text-sm text-slate-500">未选择异常项</p>
              )}
            </div>
          </aside>
        </section>
      </div>
    </div>
  );
}

function QuickPill({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button onClick={onClick} className="rounded-full border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
      {label}
    </button>
  );
}
```

---

## 12. Field Diff Compare 组件 UI/UX 设计要点（新增）

### 12.1 什么时候显示？
建议显示在以下位置之一（可二选一）：

- **异常详情抽屉**中的 `字段对比` Tab（推荐）
- 详情抽屉中“概览”下方的折叠块（快速模式）

### 12.2 必须展示的信息
- 字段名
- Source A（银行流水）
- Source B（内部记录）
- 匹配结果（✅/⚠️/❌/—）
- 差异摘要（自然语言）

### 12.3 交互建议
- 支持切换 `简洁模式 / 详细模式`
- 支持 `仅看差异字段`
- 支持 `复制差异摘要`
- 支持查看 `raw JSON`

### 12.4 颜色语义（Tailwind）
- 匹配：绿色浅底（如 `bg-emerald-50 text-emerald-700`）
- 部分匹配：黄色浅底（如 `bg-amber-50 text-amber-700`）
- 不匹配：红色浅底（如 `bg-rose-50 text-rose-700`）
- 缺失：灰色浅底（如 `bg-slate-100 text-slate-600`）

---

## 13. Field Diff Compare TSX Skeleton（新增，可直接复用）

> 你可以把这个组件放进 `components/reconciliation/FieldDiffCompare.tsx`，然后在详情抽屉里引用。

```tsx
"use client";

import React, { useMemo, useState } from "react";

type DiffStatus = "match" | "partial" | "mismatch" | "missing";

type DiffRow = {
  field: string;
  sourceA: string | number | null;
  sourceB: string | number | null;
  status: DiffStatus;
  note?: string;
};

type Props = {
  title?: string;
  score?: number; // 0-100
  recommendation?: string;
  rows: DiffRow[];
  onViewRules?: () => void;
  onViewRaw?: () => void;
};

function cn(...classes: Array<string | false | null | undefined>) {
  return classes.filter(Boolean).join(" ");
}

function statusChip(status: DiffStatus) {
  switch (status) {
    case "match":
      return { label: "✅ 匹配", cls: "bg-emerald-50 text-emerald-700 ring-emerald-200" };
    case "partial":
      return { label: "⚠️ 部分匹配", cls: "bg-amber-50 text-amber-700 ring-amber-200" };
    case "mismatch":
      return { label: "❌ 不匹配", cls: "bg-rose-50 text-rose-700 ring-rose-200" };
    case "missing":
      return { label: "— 缺失", cls: "bg-slate-100 text-slate-600 ring-slate-200" };
  }
}

function summarizeDiff(rows: DiffRow[]) {
  const match = rows.filter((r) => r.status === "match").length;
  const partial = rows.filter((r) => r.status === "partial").length;
  const mismatch = rows.filter((r) => r.status === "mismatch").length;
  const missing = rows.filter((r) => r.status === "missing").length;

  const bullets: string[] = [];
  bullets.push(`匹配字段 ${match} 个，部分匹配 ${partial} 个，不匹配 ${mismatch} 个，缺失 ${missing} 个。`);

  const amount = rows.find((r) => r.field === "金额");
  if (amount && amount.status === "mismatch") {
    const a = Number(amount.sourceA ?? 0);
    const b = Number(amount.sourceB ?? 0);
    if (!Number.isNaN(a) && !Number.isNaN(b)) {
      const diff = Math.abs(a - b);
      bullets.push(`金额差异为 ${diff.toFixed(2)}。`);
    }
  }

  const matchedIdentity = rows.some((r) => r.field === "付款方" && r.status === "match");
  const matchedDate = rows.some((r) => r.field === "日期" && r.status === "match");
  if (matchedIdentity && matchedDate) {
    bullets.push("日期与付款方匹配，实体匹配较强。");
  }

  return bullets;
}

export default function FieldDiffCompare({
  title = "字段对比：银行流水 vs 内部记录",
  score = 78,
  recommendation = "补录手续费",
  rows,
  onViewRules,
  onViewRaw,
}: Props) {
  const [showOnlyDiff, setShowOnlyDiff] = useState(false);
  const [mode, setMode] = useState<"simple" | "detailed">("simple");

  const visibleRows = useMemo(() => {
    return showOnlyDiff ? rows.filter((r) => r.status !== "match") : rows;
  }, [rows, showOnlyDiff]);

  const summary = useMemo(() => summarizeDiff(rows), [rows]);

  return (
    <div className="rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="border-b border-slate-200 p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h3 className="text-base font-semibold text-slate-900">{title}</h3>
            <p className="mt-1 text-sm text-slate-600">
              匹配评分：<span className="font-medium text-slate-900">{score}/100</span> · 建议：{recommendation}
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => setMode(mode === "simple" ? "detailed" : "simple")}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50"
            >
              {mode === "simple" ? "详细模式" : "简洁模式"}
            </button>
            <button
              onClick={() => setShowOnlyDiff((v) => !v)}
              className={cn(
                "rounded-lg px-3 py-1.5 text-sm",
                showOnlyDiff
                  ? "bg-slate-900 text-white"
                  : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
              )}
            >
              {showOnlyDiff ? "显示全部字段" : "仅看差异字段"}
            </button>
          </div>
        </div>
      </div>

      {/* Desktop table */}
      <div className="hidden overflow-x-auto md:block">
        <table className="min-w-full">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-left text-xs text-slate-500">
              <th className="px-4 py-3 font-medium">字段</th>
              <th className="px-4 py-3 font-medium">银行流水（Source A）</th>
              <th className="px-4 py-3 font-medium">内部记录（Source B）</th>
              <th className="px-4 py-3 font-medium">结果</th>
            </tr>
          </thead>
          <tbody>
            {visibleRows.map((row) => {
              const chip = statusChip(row.status);
              return (
                <tr key={row.field} className="border-b border-slate-100 align-top">
                  <td className="px-4 py-3 text-sm font-medium text-slate-900">{row.field}</td>
                  <td className="px-4 py-3 text-sm text-slate-700">{row.sourceA ?? "—"}</td>
                  <td className="px-4 py-3 text-sm text-slate-700">{row.sourceB ?? "—"}</td>
                  <td className="px-4 py-3">
                    <span className={cn("inline-flex rounded-full px-2 py-1 text-xs ring-1 ring-inset", chip.cls)}>
                      {chip.label}
                    </span>
                    {mode === "detailed" && row.note ? (
                      <p className="mt-2 max-w-xs text-xs leading-5 text-slate-500">{row.note}</p>
                    ) : null}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Mobile cards */}
      <div className="space-y-3 p-4 md:hidden">
        {visibleRows.map((row) => {
          const chip = statusChip(row.status);
          return (
            <div key={row.field} className="rounded-xl border border-slate-200 p-3">
              <div className="flex items-start justify-between gap-2">
                <div className="text-sm font-medium text-slate-900">{row.field}</div>
                <span className={cn("inline-flex rounded-full px-2 py-1 text-xs ring-1 ring-inset", chip.cls)}>
                  {chip.label}
                </span>
              </div>
              <div className="mt-2 grid grid-cols-1 gap-2 text-sm text-slate-700">
                <div className="rounded-lg bg-slate-50 p-2">
                  <div className="text-xs text-slate-500">银行流水（A）</div>
                  <div className="mt-1">{row.sourceA ?? "—"}</div>
                </div>
                <div className="rounded-lg bg-slate-50 p-2">
                  <div className="text-xs text-slate-500">内部记录（B）</div>
                  <div className="mt-1">{row.sourceB ?? "—"}</div>
                </div>
              </div>
              {mode === "detailed" && row.note ? (
                <p className="mt-2 text-xs leading-5 text-slate-500">{row.note}</p>
              ) : null}
            </div>
          );
        })}
      </div>

      <div className="border-t border-slate-200 p-4">
        <div className="rounded-xl bg-slate-50 p-3">
          <div className="text-sm font-medium text-slate-900">差异摘要</div>
          <ul className="mt-2 space-y-1 text-sm text-slate-700">
            {summary.map((line, idx) => (
              <li key={idx}>• {line}</li>
            ))}
          </ul>
        </div>

        <div className="mt-3 flex flex-wrap gap-2">
          <button
            onClick={onViewRules}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50"
          >
            查看匹配规则
          </button>
          <button
            onClick={onViewRaw}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50"
          >
            查看原始行 JSON
          </button>
          <button
            onClick={() => navigator.clipboard.writeText(summary.map((s) => `• ${s}`).join("\n"))}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50"
          >
            复制差异摘要
          </button>
        </div>
      </div>
    </div>
  );
}
```

---

## 14. 在详情抽屉中接入 FieldDiffCompare（示例）

```tsx
import FieldDiffCompare from "@/components/reconciliation/FieldDiffCompare";

const diffRows = [
  { field: "日期", sourceA: "2026-01-12", sourceB: "2026-01-12", status: "match" as const },
  { field: "参考号", sourceA: "BK-2391", sourceB: "RCPT-882", status: "partial" as const, note: "跨系统编号不同，但可通过付款方+日期辅助匹配" },
  { field: "付款方", sourceA: "ACME", sourceB: "ACME", status: "match" as const },
  { field: "金额", sourceA: 2500.0, sourceB: 2480.0, status: "mismatch" as const, note: "差额 20.00，疑似银行手续费" },
  { field: "手续费", sourceA: 20.0, sourceB: 0.0, status: "mismatch" as const, note: "内部系统未记录手续费" },
  { field: "币种", sourceA: "USD", sourceB: "USD", status: "match" as const },
];

<FieldDiffCompare
  score={78}
  recommendation="补录手续费"
  rows={diffRows}
  onViewRules={() => console.log("view rules")}
  onViewRaw={() => console.log("view raw")}
/>;
```

---

## 15. 建议文件结构（从 wireframe 走向 MVP）

```text
/app
  /reconciliation
    page.tsx                 # 主工作台（To-do 驱动）
  /reconciliation/queue
    page.tsx                 # 完整异常队列页

/components/reconciliation
  KpiCard.tsx
  AiSummaryCard.tsx
  ExceptionDistributionChart.tsx
  TodoActionList.tsx
  AuditTrailPanel.tsx
  ExceptionDetailDrawer.tsx
  FieldDiffCompare.tsx       # 新增（HITL 信任感核心）
  BulkApproveModal.tsx
```

---

## 16. API 接口建议（前后端对齐）

### 16.1 主工作台
- `GET /reconciliation/summary`
- `GET /reconciliation/todos`
- `GET /reconciliation/audit-logs`

### 16.2 完整异常队列
- `GET /reconciliation/exceptions`
  - 支持查询参数：`status` / `type` / `priority` / `q` / `page` / `sort`

### 16.3 异常详情 + 字段对比
- `GET /reconciliation/exceptions/:id`
- `GET /reconciliation/exceptions/:id/diff`

### 16.4 动作
- `POST /reconciliation/exceptions/:id/action`
  - `approve | approve_with_edit | reject | request_doc | mark_in_transit | escalate`
- `POST /reconciliation/exceptions/bulk-actions`

---

## 17. 设计验收清单（你审 UI 时直接用）

### 17.1 老板/运营是否 3 秒看懂
- [ ] 异常数量、风险金额、需决策数清晰
- [ ] 主动作明显（批量批准低风险 / 打开完整队列）

### 17.2 To-do 是否真的“任务驱动”
- [ ] 每条待办都有明确主按钮
- [ ] 不需要先进入深层报表才能操作
- [ ] 已处理状态会即时反馈

### 17.3 HITL 信任感是否足够
- [ ] AI建议可解释（原因 + 证据）
- [ ] 有字段级对比（Field Diff）
- [ ] 用户可修改/拒绝 AI 建议

### 17.4 批量操作是否有护栏
- [ ] 批量批准仅限低风险 / AI可处理项
- [ ] 批量前有影响预览
- [ ] 审计轨迹记录完整

---

## 18. 推荐落地顺序（最快演示路径）

### Day 1
- 跑通主工作台 wireframe（本文件第10节）

### Day 2
- 做完整异常队列页（本文件第11节）

### Day 3
- 接入详情抽屉 + FieldDiffCompare（本文件第13节）

### Day 4–5
- 接 mock API / 真 API
- 打通动作按钮 & 状态更新

### Day 6+
- 加批量操作影响预览
- 加真实图表（时间线峰值）
- 加权限 / 角色视图

---

## 19. 你对外演示时可直接说的话（中文）

这不是一个“AI 自动替你做决定”的黑盒系统，而是一个：

- **AI 做初筛与总结**
- **AI 提供证据与字段对比**
- **人做最终决策**
- **系统保留审计轨迹**

的 **对账决策工作台（Decision Workspace）**。

它特别适合 SMB 场景下老板/运营快速处理关键异常，在效率与可控性之间取得平衡。

---

## 20. 附：示例 Diff 数据（可直接粘到前端调试）

```ts
export const demoDiffRows = [
  { field: "日期", sourceA: "2026-01-12", sourceB: "2026-01-12", status: "match", note: "同日入账" },
  { field: "参考号", sourceA: "BK-2391", sourceB: "RCPT-882", status: "partial", note: "跨系统编号映射差异" },
  { field: "付款方", sourceA: "ACME", sourceB: "ACME", status: "match", note: "实体名一致" },
  { field: "金额", sourceA: 2500.0, sourceB: 2480.0, status: "mismatch", note: "差额 20.00，疑似银行手续费" },
  { field: "手续费", sourceA: 20.0, sourceB: 0.0, status: "mismatch", note: "内部系统未记录手续费" },
  { field: "币种", sourceA: "USD", sourceB: "USD", status: "match", note: "币种一致" },
];
```

---

## 21. 下一步（如果你要我继续）

我可以继续给你这两份（保持同样风格）：

1. **批量操作影响预览 Modal（ASCII + TSX）**
2. **异常详情抽屉 Tabs 完整版（概览 / 字段对比 / 原始数据 / 审计历史）TSX skeleton**

