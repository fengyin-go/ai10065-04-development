"""复核记录领域服务：管理低置信度预测的人工复核流程。

复核记录关联预测编号，记录纠正标签和复核人员。
支持复核优先级计算和复核人员工作量统计。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class HumanReviewService(BaseModuleService):
    MODULE = "human_review"
    ENTITY = "复核记录"
    OPERATION_TERM = "提交复核"
    # 复核动作约束：预测标签不能直接确认，必须经过人工复核
    ACTION_HOLD = {
        "action": "提交复核",
        "source": "predict_log",
        "match_field": "原文编号",
        "source_status": "已确认",
        "message": "关联的预测记录已被确认，无法重复提交复核",
    }
    LIST_FIELDS = ["预测编号", "纠正标签", "复核人员", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["预测编号", "纠正标签", "复核人员"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交复核": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """创建复核记录时计算复核优先级。"""
        entry, missing = super()._create_entry(values)
        if entry is None:
            return None, missing
        # 自动计算优先级：基于预测标签和置信度
        pred_id = str(values.get("预测编号", ""))
        priority = self._calc_priority(pred_id)
        entry["review_priority"] = priority
        entry["priority_reason"] = self._priority_reason(priority)
        return entry, missing

    @staticmethod
    def _calc_priority(pred_id: str) -> int:
        """计算复核优先级。

        优先级因素：
        - 预测置信度越低，优先级越高
        - 是否为高风险标签
        """
        priority = 5  # 默认中等
        for row in store.rows("predict_log"):
            if str(row.get("原文编号", "")) == pred_id:
                try:
                    conf = float(row.get("置信分数", 0))
                    if conf < 0.3:
                        priority = 9
                    elif conf < 0.5:
                        priority = 7
                    elif conf < 0.7:
                        priority = 5
                    else:
                        priority = 3
                except (ValueError, TypeError):
                    pass
                # 高风险标签提升优先级
                label = str(row.get("预测标签", ""))
                if any(kw in label for kw in ["安全", "风险", "投诉", "泄露"]):
                    priority = min(10, priority + 2)
                break
        return priority

    @staticmethod
    def _priority_reason(priority: int) -> str:
        if priority >= 8:
            return "紧急：低置信度或高风险标签"
        elif priority >= 6:
            return "重要：中低置信度"
        elif priority >= 4:
            return "常规：中等置信度"
        return "一般：高置信度"

    def reviewer_workload(self) -> list[dict[str, Any]]:
        """统计各复核人员的工作量。"""
        rows = store.rows(self.MODULE)
        workload: dict[str, dict[str, Any]] = {}
        for row in rows:
            reviewer = str(row.get("复核人员", ""))
            if not reviewer:
                continue
            if reviewer not in workload:
                workload[reviewer] = {
                    "reviewer": reviewer,
                    "total": 0,
                    "completed": 0,
                    "pending": 0,
                    "avg_priority": 0.0,
                }
            entry = workload[reviewer]
            entry["total"] += 1
            if row.get("status") == "已确认":
                entry["completed"] += 1
            else:
                entry["pending"] += 1
            priority = row.get("review_priority", 5)
            entry["avg_priority"] = (
                (entry["avg_priority"] * (entry["total"] - 1) + priority)
                / entry["total"]
            )
        return sorted(workload.values(), key=lambda x: x["pending"], reverse=True)

    def domain_snapshot(self) -> dict[str, Any]:
        """返回复核记录状态，包含工作量统计。"""
        base = super().domain_snapshot()
        base["reviewer_workload"] = self.reviewer_workload()
        return base