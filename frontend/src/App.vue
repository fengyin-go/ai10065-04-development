<template>
  <div class="app-shell">
    <aside class="app-side">
      <h1 class="app-title">AI 舆情标签分类台</h1>
      <nav class="nav-list">
        <RouterLink to="/" class="nav-item">运营概览</RouterLink>
        <p class="nav-section">AI 分析</p>
        <RouterLink to="/ai" class="nav-item">AI 分析面板</RouterLink>
        <p class="nav-section">业务模块</p>
        <RouterLink v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
          {{ item.label }}
        </RouterLink>
      </nav>
    </aside>
    <main class="app-main">
      <header class="app-head">
        <span class="head-desc">AI 自动识别舆情文本主题并打标，支持低置信度转人工复核与标签关系分析。</span>
      </header>
      <RouterView :key="$route.path" />
    </main>
  </div>
</template>

<script setup lang="ts">
const navItems = [
  { label: "舆情登记", path: "/sentiment" },
  { label: "标签字典", path: "/tag_dict" },
  { label: "分类规则", path: "/classify_rule" },
  { label: "标注样本", path: "/label_sample" },
  { label: "预测记录", path: "/predict_log" },
  { label: "复核记录", path: "/human_review" },
  { label: "来源渠道", path: "/source_channel" },
  { label: "趋势分析", path: "/trend_view" },
  { label: "分类批次", path: "/classify_batch" },
  { label: "预警规则", path: "/alert_config" },
  { label: "报告摘要", path: "/report_brief" },
  { label: "敏感词库", path: "/sensitive_db" },
  { label: "处置记录", path: "/handle_log" },
  { label: "标签关系", path: "/tag_relation" },
  { label: "分类统计", path: "/classify_stat" },
  { label: "规则版本", path: "/rule_version" },
  { label: "访问控制", path: "/perm_set" },
  { label: "操作日志", path: "/ss_op_log" },
]
</script>

<style>
.nav-section {
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 0.12em;
  color: #5a7b6e;
  padding: 8px 11px 4px;
  margin: 0;
}
</style>