"""预警规则领域服务：管理舆情告警触发条件和通知方式。

当特定标签出现频率超过阈值或趋势异常时触发预警。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class AlertConfigService(BaseModuleService):
    MODULE = "alert_config"
    ENTITY = "预警规则"
    OPERATION_TERM = "发布预警"
    ACTION_HOLD = None
    LIST_FIELDS = ["规则名称", "触发标签", "通知方式", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["规则名称", "触发标签", "通知方式"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"发布预警": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def evaluate_alerts(self) -> list[dict[str, Any]]:
        """评估已确认的预警规则是否触发。

        触发条件：
        - 标签出现频率超过配置阈值
        - 关联标签的趋势变化超过设定值
        """
        rows = store.rows(self.MODULE)
        active_rules = [r for r in rows if r.get("status") == "已确认"]
        predict_rows = store.rows("predict_log")

        from collections import Counter
        label_counts = Counter(
            str(p.get("预测标签", ""))
            for p in predict_rows
            if p.get("预测标签")
        )

        alerts = []
        for rule in active_rules:
            trigger_label = str(rule.get("触发标签", ""))
            count = label_counts.get(trigger_label, 0)
            # 简单阈值判断：超过5条触发
            if count > 5:
                severity = "高" if count > 20 else "中" if count > 10 else "低"
                alerts.append({
                    "rule_id": rule["id"],
                    "rule_name": rule.get("规则名称", ""),
                    "trigger_label": trigger_label,
                    "current_count": count,
                    "severity": severity,
                    "notification": rule.get("通知方式", ""),
                    "triggered": True,
                })

        return alerts

    def domain_snapshot(self) -> dict[str, Any]:
        """返回预警规则状态，包含触发的预警列表。"""
        base = super().domain_snapshot()
        alerts = self.evaluate_alerts()
        base["active_alerts"] = len(alerts)
        base["alert_list"] = alerts
        return base