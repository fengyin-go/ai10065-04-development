<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>AI 分析面板</h2>
        <p class="page-desc">实时舆情分类预测、标签分布、趋势变化和复核队列管理</p>
      </div>
    </header>

    <!-- AI 统计卡片 -->
    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">AI 预测总数</span>
        <strong class="stat-value">{{ aiStats.total_predictions }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">分类准确率</span>
        <strong class="stat-value">{{ (aiStats.accuracy * 100).toFixed(1) }}%</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">待复核队列</span>
        <strong class="stat-value">{{ aiStats.review_queue_pending }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">训练样本数</span>
        <strong class="stat-value">{{ aiStats.total_samples }}</strong>
      </article>
    </div>

    <!-- 预测输入区 -->
    <section class="ai-section">
      <h3>舆情分类预测</h3>
      <form class="predict-form" @submit.prevent="runPredict">
        <label>
          <span>输入舆情文本</span>
          <textarea
            v-model="predictText"
            rows="3"
            minlength="2"
            maxlength="2000"
            required
            placeholder="例如：产品质量太差了，用了三天就坏了，客服也不处理"
            :disabled="predicting"
          ></textarea>
        </label>
        <button class="btn primary" type="submit" :disabled="predicting || !predictText.trim()">
          {{ predicting ? '分析中...' : 'AI 分类预测' }}
        </button>
      </form>

      <!-- 预测结果 -->
      <div v-if="prediction" class="predict-result">
        <p>
          <strong>预测标签：</strong>
          <span :class="prediction.is_low_confidence ? 'low-conf' : 'high-conf'">
            {{ prediction.predicted_label || '无法判定' }}
          </span>
          <span class="conf-badge">置信度 {{ (prediction.confidence * 100).toFixed(1) }}%</span>
        </p>
        <p v-if="prediction.runner_up_label">
          次选标签：{{ prediction.runner_up_label }}（{{ (prediction.runner_up_score * 100).toFixed(1) }}%）
        </p>
        <p v-if="prediction.needs_review" class="warning-text">
          低置信度，已自动加入人工复核队列
        </p>

        <details v-if="prediction.top_labels && prediction.top_labels.length">
          <summary>Top {{ prediction.top_labels.length }} 候选标签</summary>
          <ul>
            <li v-for="item in prediction.top_labels" :key="item.label">
              {{ item.label }}：{{ (item.score * 100).toFixed(1) }}%
              <span v-if="item.sample" class="muted">（相近样本：{{ item.sample.slice(0, 30) }}...）</span>
            </li>
          </ul>
        </details>
      </div>
      <p v-if="predictError" class="error-text">{{ predictError }}</p>
    </section>

    <!-- 标签分布 -->
    <section class="ai-section">
      <h3>标签分布（近30天）</h3>
      <div class="analysis-chart" v-if="distribution.length">
        <div
          v-for="item in distribution.slice(0, 8)"
          :key="item.label"
          class="analysis-bar"
          :style="{ height: barHeight(item.cnt) + 'px' }"
          :title="`${item.label}: ${item.cnt} 条`"
        >
          <span>{{ item.label.slice(0, 4) }}</span>
        </div>
      </div>
      <p v-else class="muted">暂无数据</p>
    </section>

    <!-- 复核队列 -->
    <section class="ai-section">
      <h3>人工复核队列</h3>
      <button class="btn" @click="loadReviewQueue">刷新队列</button>
      <div class="table-scroll" v-if="reviewQueue.length">
        <table class="data-table">
          <thead>
            <tr>
              <th>文本</th>
              <th>建议标签</th>
              <th>置信度</th>
              <th>优先级</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in reviewQueue" :key="item.id">
              <td>{{ item.text.slice(0, 50) }}{{ item.text.length > 50 ? '...' : '' }}</td>
              <td>{{ item.suggested_label }}</td>
              <td>{{ (item.confidence * 100).toFixed(1) }}%</td>
              <td>{{ item.priority }}</td>
              <td>
                <select v-model="reviewLabels[item.prediction_id]" class="small-select">
                  <option value="">选择标签</option>
                  <option v-for="label in availableLabels" :key="label" :value="label">{{ label }}</option>
                </select>
                <button
                  class="btn primary"
                  @click="submitReview(item.prediction_id, item.id)"
                  :disabled="!reviewLabels[item.prediction_id]"
                >确认</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="muted">{{ reviewQueueLoaded ? '复核队列为空' : '点击刷新加载' }}</p>
    </section>

    <!-- 增量训练 -->
    <section class="ai-section">
      <h3>增量训练</h3>
      <form class="train-form" @submit.prevent="runTrain">
        <div class="train-row">
          <input v-model="trainText" placeholder="样本文本" required />
          <select v-model="trainLabel" required>
            <option value="">选择标签</option>
            <option v-for="label in availableLabels" :key="label" :value="label">{{ label }}</option>
          </select>
          <button class="btn primary" type="submit" :disabled="training || !trainText.trim() || !trainLabel">
            {{ training ? '训练中...' : '添加样本' }}
          </button>
        </div>
      </form>
      <p v-if="trainResult" class="success-text">{{ trainResult }}</p>
      <p v-if="trainError" class="error-text">{{ trainError }}</p>
    </section>

    <footer class="page-foot">
      <span>AI 引擎状态：运行中</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { request } from '@/api/client'

const aiStats = ref({ total_predictions: 0, accuracy: 0, review_queue_pending: 0, total_samples: 0 })

const predictText = ref('')
const predicting = ref(false)
const prediction = ref<any>(null)
const predictError = ref('')

const distribution = ref<any[]>([])

const reviewQueue = ref<any[]>([])
const reviewQueueLoaded = ref(false)
const reviewLabels = ref<Record<number, string>>({})
const availableLabels = ref<string[]>([])

const trainText = ref('')
const trainLabel = ref('')
const training = ref(false)
const trainResult = ref('')
const trainError = ref('')

const errorMessage = ref('')

function barHeight(cnt: number) {
  const max = Math.max(...distribution.value.map((d: any) => d.cnt), 1)
  return Math.max(20, (cnt / max) * 120)
}

async function loadStats() {
  try {
    const resp = await request('/api/ai/stats')
    if (resp.ok) aiStats.value = await resp.json()
  } catch (e: any) {
    errorMessage.value = e.message
  }
}

async function loadLabels() {
  try {
    const resp = await request('/api/ai/labels')
    if (resp.ok) {
      const data = await resp.json()
      availableLabels.value = Object.keys(data.labels)
    }
  } catch (e: any) {
    errorMessage.value = e.message
  }
}

async function loadDistribution() {
  try {
    const resp = await request('/api/ai/distribution?days=30')
    if (resp.ok) {
      const data = await resp.json()
      distribution.value = data.distribution || []
    }
  } catch {
    // silent
  }
}

async function runPredict() {
  predicting.value = true
  predictError.value = ''
  prediction.value = null
  try {
    const resp = await request('/api/ai/predict', {
      method: 'POST',
      body: JSON.stringify({ text: predictText.value }),
    })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}))
      throw new Error(err.detail || '预测失败')
    }
    prediction.value = await resp.json()
    await loadStats()
    await loadDistribution()
  } catch (e: any) {
    predictError.value = e.message
  } finally {
    predicting.value = false
  }
}

async function loadReviewQueue() {
  reviewQueueLoaded.value = false
  try {
    const resp = await request('/api/ai/review-queue?status=pending&limit=50')
    if (resp.ok) {
      const data = await resp.json()
      reviewQueue.value = data.items || []
      reviewQueueLoaded.value = true
    }
  } catch (e: any) {
    errorMessage.value = e.message
  }
}

async function submitReview(predictionId: number, queueId: number) {
  const label = reviewLabels.value[predictionId]
  if (!label) return
  try {
    const resp = await request(`/api/ai/review/${predictionId}`, {
      method: 'POST',
      body: JSON.stringify({ label, reviewer: 'AI面板操作员' }),
    })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}))
      throw new Error(err.detail || '复核失败')
    }
    reviewQueue.value = reviewQueue.value.filter((item: any) => item.prediction_id !== predictionId)
    delete reviewLabels.value[predictionId]
    await loadStats()
  } catch (e: any) {
    errorMessage.value = e.message
  }
}

async function runTrain() {
  training.value = true
  trainError.value = ''
  trainResult.value = ''
  try {
    const resp = await request('/api/ai/train', {
      method: 'POST',
      body: JSON.stringify({
        samples: [{ text: trainText.value, label: trainLabel.value }],
      }),
    })
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}))
      throw new Error(err.detail || '训练失败')
    }
    const data = await resp.json()
    trainResult.value = data.message
    trainText.value = ''
    trainLabel.value = ''
    await loadStats()
    await loadDistribution()
  } catch (e: any) {
    trainError.value = e.message
  } finally {
    training.value = false
  }
}

onMounted(() => {
  loadStats()
  loadLabels()
  loadDistribution()
})
</script>

<style scoped>
.ai-section {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 20px;
  margin-bottom: 16px;
}
.ai-section h3 {
  margin: 0 0 14px;
  font-size: 16px;
}
.predict-form { display: flex; flex-direction: column; gap: 10px; }
.predict-form label span { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }
.predict-form textarea { width: 100%; padding: 10px; border: 1px solid var(--border); border-radius: 6px; font: inherit; }
.predict-result { background: #f8fafc; border: 1px solid var(--border); border-radius: 8px; padding: 14px; margin-top: 12px; }
.high-conf { color: #22c55e; font-weight: 700; }
.low-conf { color: #f59e0b; font-weight: 700; }
.conf-badge { display: inline-block; background: #e2e8f0; padding: 2px 8px; border-radius: 4px; font-size: 12px; margin-left: 8px; }
.warning-text { color: #f59e0b; font-weight: 600; }
.success-text { color: #22c55e; margin-top: 8px; }
.muted { color: var(--muted); font-size: 13px; }
.train-row { display: flex; gap: 10px; align-items: center; }
.train-row input, .train-row select { padding: 8px 10px; border: 1px solid var(--border); border-radius: 6px; font: inherit; flex: 1; }
.small-select { padding: 6px 8px; border: 1px solid var(--border); border-radius: 4px; font-size: 12px; }
details { margin-top: 10px; }
details ul { padding-left: 20px; }
</style>