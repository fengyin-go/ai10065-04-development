import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'
import type {
  PredictResult,
  ReviewQueueItem,
  LabelDistribution,
  AiStats,
  GraphNode,
  GraphEdge,
  TrendDataPoint,
} from '@/data/domain-utils'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ===== AI 分析接口 =====

/** AI 舆情分类预测 */
export async function aiPredict(text: string): Promise<PredictResult> {
  const response = await request('/api/ai/predict', {
    method: 'POST',
    body: JSON.stringify({ text }),
  })
  if (!response.ok) {
    const err = await response.json().catch(() => ({}))
    throw new Error(err.detail || 'AI 预测失败')
  }
  return await response.json()
}

/** 获取复核队列 */
export async function aiReviewQueue(
  status = 'pending',
  limit = 50
): Promise<{ status: string; count: number; items: ReviewQueueItem[] }> {
  const response = await request(
    `/api/ai/review-queue?status=${status}&limit=${limit}`
  )
  if (!response.ok) throw new Error('复核队列加载失败')
  return await response.json()
}

/** 提交人工复核 */
export async function aiSubmitReview(
  predictionId: number,
  label: string,
  reviewer = ''
): Promise<{ ok: boolean; message: string }> {
  const response = await request(`/api/ai/review/${predictionId}`, {
    method: 'POST',
    body: JSON.stringify({ label, reviewer }),
  })
  if (!response.ok) {
    const err = await response.json().catch(() => ({}))
    throw new Error(err.detail || '复核提交失败')
  }
  return await response.json()
}

/** 增量训练 */
export async function aiTrain(
  samples: { text: string; label: string }[]
): Promise<{ ok: boolean; message: string; added: number; updated: number }> {
  const response = await request('/api/ai/train', {
    method: 'POST',
    body: JSON.stringify({ samples }),
  })
  if (!response.ok) {
    const err = await response.json().catch(() => ({}))
    throw new Error(err.detail || '增量训练失败')
  }
  return await response.json()
}

/** AI 统计信息 */
export async function aiStats(): Promise<AiStats> {
  const response = await request('/api/ai/stats')
  if (!response.ok) throw new Error('AI 统计加载失败')
  return await response.json()
}

/** 标签分布 */
export async function aiDistribution(
  days = 30
): Promise<{ days: number; distribution: LabelDistribution[] }> {
  const response = await request(`/api/ai/distribution?days=${days}`)
  if (!response.ok) throw new Error('标签分布加载失败')
  return await response.json()
}

/** 标签趋势 */
export async function aiTrend(
  label: string,
  days = 14
): Promise<{
  label: string
  data: TrendDataPoint[]
  trend: string
  change_percent: number
}> {
  const response = await request(`/api/ai/trends/${encodeURIComponent(label)}?days=${days}`)
  if (!response.ok) throw new Error('趋势数据加载失败')
  return await response.json()
}

/** 标签关系图谱 */
export async function aiGraph(): Promise<{
  nodes: GraphNode[]
  edges: GraphEdge[]
  node_count: number
  edge_count: number
}> {
  const response = await request('/api/ai/graph')
  if (!response.ok) throw new Error('关系图谱加载失败')
  return await response.json()
}

/** 可用标签列表 */
export async function aiLabels(): Promise<{
  labels: Record<string, number>
  total_labels: number
}> {
  const response = await request('/api/ai/labels')
  if (!response.ok) throw new Error('标签列表加载失败')
  return await response.json()
}
