import { $, api, list, action, notify } from "./client.js";
let selected;
function select(item) {
  selected = item.prediction_id || item.id;
  $("result").hidden = false;
  const score = item.confidence != null ? Math.round(item.confidence * 100) : 0;
  $("prediction").textContent =
    `${item.predicted_label || "证据不足，待人工复核"} · 置信度 ${score}%`;
  $("example").textContent = item.best_sample
    ? `相近样本：${item.best_sample}`
    : item.runner_up_label
    ? `次选标签：${item.runner_up_label}`
    : "未找到相似文本特征";
  $("label").value = item.reviewed_label || item.predicted_label || "";
}
async function refresh() {
  const data = await api("/api/ai/labels");
  const labels = Object.keys(data.labels);
  if (!$("label").options.length)
    $("label").replaceChildren(
      new Option("请选择标签", ""),
      ...labels.map((t) => new Option(t, t)),
    );
  // 获取近期预测
  const statsData = await api("/api/ai/stats");
  const queueData = await api("/api/ai/review-queue?limit=25");
  const items = queueData.items || [];
  list(
    items,
    (el, row) => {
      const text = document.createElement("p");
      text.textContent = row.text.slice(0, 60) + (row.text.length > 60 ? "..." : "");
      const open = document.createElement("button");
      open.className = "secondary";
      open.textContent = row.status === "reviewed"
        ? "已复核"
        : `复核 · ${row.suggested_label || "待判断"}`;
      open.onclick = () => select(row);
      el.append(text, open);
    },
    "暂无待复核条目。",
  );
}
action($("form"), "submit", async () => {
  const item = await api("/api/ai/predict", { text: $("message").value });
  await refresh();
  select(item);
  notify("预测已保存" + (item.needs_review ? "，已加入复核队列" : ""));
});
action($("review"), "submit", async () => {
  if (!$("label").value) throw new Error("请选择确认的标签");
  await api(`/api/ai/review/${selected}`, { label: $("label").value, reviewer: "操作员" });
  await refresh();
  notify("复核已保存，该样本已加入训练集用于增量训练");
});
refresh().catch((e) => notify(e.message, true));