"""报告摘要领域服务：自动生成舆情分析简报。

基于标签分布、趋势变化和预测统计，
自动生成周期性的舆情分析摘要报告。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ReportBriefService(BaseModuleService):
    MODULE = "report_brief"
    ENTITY = "报告摘要"
    OPERATION_TERM = "发布摘要"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告周期", "摘要内容", "编制人员", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["报告周期", "摘要内容", "编制人员"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"发布摘要": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def auto_generate(self, period: str = "") -> dict[str, Any]:
        """自动生成舆情分析简报。

        聚合内容：
        - 总预测数和新标注样本数
        - Top 5 高频标签
        - 低置信度比例
        - 趋势变化预警
        """
        predict_rows = store.rows("predict_log")
        sample_rows = store.rows("label_sample")
        review_rows = store.rows("human_review")

        from collections import Counter
        # Top 标签
        label_counts = Counter(
            str(p.get("预测标签", ""))
            for p in predict_rows
            if p.get("预测标签")
        )
        top_labels = label_counts.most_common(5)

        # 低置信度
        low_conf = sum(
            1 for p in predict_rows
            if float(p.get("置信分数", 1)) < 0.3
        )
        total_pred = len(predict_rows)

        # 复核统计
        reviewed = sum(1 for r in review_rows if r.get("status") == "已确认")

        summary_lines = []
        if not period:
            period = "当前周期"
        summary_lines.append(f"【{period}舆情分析简报】")
        summary_lines.append(f"预测总数：{total_pred} 条")
        summary_lines.append(f"低置信度条目：{low_conf} 条（{round(low_conf/max(total_pred,1)*100,1)}%）")
        summary_lines.append(f"人工复核完成：{reviewed} 条")
        summary_lines.append(f"新增标注样本：{len(sample_rows)} 条")
        summary_lines.append("")
        summary_lines.append("高频标签 Top 5：")
        for i, (label, count) in enumerate(top_labels, 1):
            summary_lines.append(f"  {i}. {label}：{count} 条")
        summary_lines.append("")
        summary_lines.append("信息来源：AI 舆情标签分类台自动生成")

        return {
            "period": period or "自动生成",
            "summary": "\n".join(summary_lines),
            "top_labels": [{"label": l, "count": c} for l, c in top_labels],
            "total_predictions": total_pred,
            "low_confidence_count": low_conf,
            "reviewed_count": reviewed,
        }

    def domain_snapshot(self) -> dict[str, Any]:
        """返回报告摘要状态。"""
        base = super().domain_snapshot()
        return base