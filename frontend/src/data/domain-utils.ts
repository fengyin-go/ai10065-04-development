/** AI 舆情分析领域数据处理。

提供预测结果格式化、置信度分级、标签分布聚合、
趋势数据转换等前端数据处理逻辑。
*/

export interface PredictResult {
  text: string
  predicted_label: string | null
  confidence: number
  runner_up_label: string
  runner_up_score: number
  top_labels: { label: string; score: number; sample?: string }[]
  is_low_confidence: boolean
  needs_review: boolean
  best_sample: string
  prediction_id?: number
}

export interface ReviewQueueItem {
  id: number
  prediction_id: number
  text: string
  suggested_label: string
  confidence: number
  priority: number
  status: string
}

export interface LabelDistribution {
  label: string
  cnt: number
}

export interface TrendDataPoint {
  date: string
  count: number
  ma3?: number
  change?: number
}

export interface GraphNode {
  id: string
  label: string
  category: string
  sample_count: number
}

export interface GraphEdge {
  source: string
  target: string
  type: string
}

export interface AiStats {
  total_predictions: number
  accuracy: number
  review_queue_pending: number
  total_samples: number
  samples_by_label: Record<string, number>
}

/** 置信度等级中文描述 */
export function confidenceLevel(score: number): {
  level: string
  color: string
  class: string
} {
  if (score >= 0.8) return { level: '高', color: '#22c55e', class: 'high' }
  if (score >= 0.5) return { level: '中', color: '#3b82f6', class: 'medium' }
  if (score > 0) return { level: '低', color: '#f59e0b', class: 'low' }
  return { level: '无法判定', color: '#94a3b8', class: 'none' }
}

/** 趋势方向中文描述 */
export function trendDirection(changePercent: number): {
  direction: string
  icon: string
  color: string
} {
  if (changePercent > 50) return { direction: '激增', icon: '↑↑', color: '#ef4444' }
  if (changePercent > 15) return { direction: '上升', icon: '↑', color: '#f59e0b' }
  if (changePercent < -30) return { direction: '锐减', icon: '↓↓', color: '#22c55e' }
  if (changePercent < -10) return { direction: '下降', icon: '↓', color: '#3b82f6' }
  return { direction: '平稳', icon: '→', color: '#94a3b8' }
}

/** 风险级别颜色 */
export function riskLevelColor(level: string): string {
  const map: Record<string, string> = {
    '极高': '#ef4444',
    '高': '#f59e0b',
    '中': '#3b82f6',
    '低': '#22c55e',
    '无': '#94a3b8',
  }
  return map[level] || '#94a3b8'
}

/** 格式化为百分比字符串 */
export function percent(value: number, decimals = 1): string {
  return `${(value * 100).toFixed(decimals)}%`
}

/** 截断文本 */
export function truncate(text: string, maxLen = 60): string {
  if (text.length <= maxLen) return text
  return text.slice(0, maxLen) + '...'
}

/** 聚合标签分布为柱状图数据 */
export function toChartData(
  distribution: LabelDistribution[],
  topN = 8
): { name: string; value: number; percent: number }[] {
  const total = distribution.reduce((sum, d) => sum + d.cnt, 0) || 1
  return distribution.slice(0, topN).map((d) => ({
    name: d.label,
    value: d.cnt,
    percent: Math.round((d.cnt / total) * 100),
  }))
}

/** 趋势数据转换为图表坐标 */
export function trendToPoints(
  data: TrendDataPoint[],
  width = 600,
  height = 200
): { x: number; y: number; label: string }[] {
  if (!data.length) return []
  const maxCount = Math.max(...data.map((d) => d.count), 1)
  const stepX = width / Math.max(data.length - 1, 1)

  return data.map((d, i) => ({
    x: Math.round(i * stepX),
    y: Math.round(height - (d.count / maxCount) * (height - 20) - 10),
    label: `${d.date}: ${d.count}`,
  }))
}

/** 复核队列按优先级排序并分组 */
export function groupReviewQueue(items: ReviewQueueItem[]): {
  urgent: ReviewQueueItem[]
  important: ReviewQueueItem[]
  normal: ReviewQueueItem[]
} {
  const urgent: ReviewQueueItem[] = []
  const important: ReviewQueueItem[] = []
  const normal: ReviewQueueItem[] = []

  for (const item of items) {
    if (item.priority >= 8) {
      urgent.push(item)
    } else if (item.priority >= 6) {
      important.push(item)
    } else {
      normal.push(item)
    }
  }

  return { urgent, important, normal }
}

/** 关系图谱节点排序 - 按连接数 */
export function sortGraphNodes(
  nodes: GraphNode[],
  edges: GraphEdge[]
): (GraphNode & { connections: number })[] {
  const connCount: Record<string, number> = {}
  for (const edge of edges) {
    connCount[edge.source] = (connCount[edge.source] || 0) + 1
    connCount[edge.target] = (connCount[edge.target] || 0) + 1
  }
  return nodes
    .map((n) => ({ ...n, connections: connCount[n.id] || 0 }))
    .sort((a, b) => b.connections - a.connections)
}

/** 预测结果摘要文本 */
export function predictSummary(result: PredictResult): string {
  const parts: string[] = []
  if (result.predicted_label) {
    parts.push(`主标签: ${result.predicted_label}`)
  }
  parts.push(`置信度: ${percent(result.confidence)}`)
  if (result.runner_up_label) {
    parts.push(`次选: ${result.runner_up_label}`)
  }
  if (result.is_low_confidence) {
    parts.push('【需人工复核】')
  }
  return parts.join(' | ')
}