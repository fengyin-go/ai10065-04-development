"""处置记录领域服务：管理舆情处置流程和升级规则。

记录每一条舆情的处置方式、处置人员和处置时间。
支持处置升级规则和处置轨迹追溯。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class HandleLogService(BaseModuleService):
    MODULE = "handle_log"
    ENTITY = "处置记录"
    OPERATION_TERM = "登记处置"
    ACTION_HOLD = None
    LIST_FIELDS = ["舆情编号", "处置方式", "处置人员", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["舆情编号", "处置方式", "处置人员"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记处置": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        """读取处置记录，同时返回同舆情的历史处置轨迹。"""
        entry = super().get_entry(entry_id)
        if entry is None:
            return None
        sentiment_id = entry.get("舆情编号", "")
        history = [
            row for row in store.rows(self.MODULE)
            if row.get("舆情编号") == sentiment_id and row["id"] != entry_id
        ]
        entry["handle_history"] = sorted(
            history, key=lambda r: str(r.get("生效版本", "")), reverse=True
        )
        entry["handle_count"] = len(history) + 1
        return entry

    def escalation_rules(self) -> list[dict[str, Any]]:
        """处置升级规则：基于标签风险级别的自动升级建议。

        高风险舆情：安全、投诉类标签 → 建议升级处置
        中风险舆情：价格、隐私类标签 → 关注处置
        """
        rules = [
            {
                "trigger_labels": ["安全隐患", "产品投诉"],
                "action": "升级处置",
                "reason": "涉及安全或投诉，建议提升处置优先级",
            },
            {
                "trigger_labels": ["价格争议", "品牌舆论"],
                "action": "关注处置",
                "reason": "涉及品牌形象和用户权益，需要定期跟进",
            },
            {
                "trigger_labels": ["功能建议", "服务体验"],
                "action": "常规处置",
                "reason": "属于正常反馈，按标准流程处理",
            },
        ]
        return rules

    def domain_snapshot(self) -> dict[str, Any]:
        """返回处置记录状态。"""
        base = super().domain_snapshot()
        # 各处置方式分布
        rows = store.rows(self.MODULE)
        from collections import Counter
        method_dist = Counter(
            str(row.get("处置方式", ""))
            for row in rows
            if row.get("处置方式")
        )
        base["method_distribution"] = dict(method_dist.most_common())
        return base