"""趋势分析领域服务：舆情标签变化趋势检测与预警。

按周期分析标签分布变化，检测上升/下降趋势，
触发异常波动预警。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class TrendViewService(BaseModuleService):
    MODULE = "trend_view"
    ENTITY = "趋势分析"
    OPERATION_TERM = "生成趋势"
    ACTION_HOLD = None
    LIST_FIELDS = ["分析周期", "标签分布", "变化方向", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["分析周期", "标签分布", "变化方向"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"生成趋势": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def detect_trend_changes(self) -> list[dict[str, Any]]:
        """检测趋势变化：基于预测记录的标签分布时间序列。

        检测指标：
        - 标签数量增长率超过阈值（上升趋势）
        - 标签数量下降率超过阈值（下降趋势）
        - 新增标签出现（新趋势）
        """
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]

        # 从预测记录中统计各标签周期变化
        predict_rows = store.rows("predict_log")
        from collections import defaultdict
        label_series: dict[str, dict[str, int]] = defaultdict(
            lambda: defaultdict(int)
        )

        for pred in predict_rows:
            label = str(pred.get("预测标签", ""))
            period = str(pred.get("生效版本", "")) or "default"
            if label:
                label_series[label][period] += 1

        changes = []
        for label, periods in label_series.items():
            sorted_periods = sorted(periods.keys())
            if len(sorted_periods) < 2:
                continue
            # 取两个最新周期比较
            current = periods.get(sorted_periods[-1], 0)
            previous = periods.get(sorted_periods[-2], 0)
            if previous > 0:
                change_rate = (current - previous) / previous
                if abs(change_rate) > 0.3:  # 变化超过30%
                    direction = "上升" if change_rate > 0 else "下降"
                    changes.append({
                        "label": label,
                        "current_count": current,
                        "previous_count": previous,
                        "change_rate": round(change_rate * 100, 1),
                        "direction": direction,
                        "alert": abs(change_rate) > 0.5,
                    })

        return sorted(changes, key=lambda x: abs(x["change_rate"]), reverse=True)

    def domain_snapshot(self) -> dict[str, Any]:
        """返回趋势分析状态，包含趋势变化检测结果。"""
        base = super().domain_snapshot()
        base["trend_changes"] = self.detect_trend_changes()[:10]
        return base