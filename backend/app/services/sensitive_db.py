"""敏感词库领域服务：管理敏感词与风险级别，支持词库匹配和风险升级。

提供敏感词匹配功能，检测舆情文本是否包含敏感词并给出风险评级。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class SensitiveDbService(BaseModuleService):
    MODULE = "sensitive_db"
    ENTITY = "敏感词库"
    OPERATION_TERM = "维护词库"
    ACTION_HOLD = None
    LIST_FIELDS = ["敏感词", "风险级别", "添加日期", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["敏感词", "风险级别", "添加日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"维护词库": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def match_text(self, text: str) -> dict[str, Any]:
        """检测文本中的敏感词。

        返回匹配到的敏感词列表及最高风险级别。
        """
        rows = store.rows(self.MODULE)
        active = [r for r in rows if r.get("status") == "已确认"]
        matched = []
        max_risk_level = 0

        risk_order = {"低": 1, "中": 2, "高": 3, "极高": 4}

        for row in active:
            keyword = str(row.get("敏感词", ""))
            if keyword and keyword in text:
                risk = str(row.get("风险级别", "低"))
                risk_level = risk_order.get(risk, 1)
                matched.append({
                    "keyword": keyword,
                    "risk_level": risk,
                    "added_date": row.get("添加日期", ""),
                })
                max_risk_level = max(max_risk_level, risk_level)

        risk_label = (
            "极高" if max_risk_level >= 4
            else "高" if max_risk_level >= 3
            else "中" if max_risk_level >= 2
            else "低" if max_risk_level >= 1
            else "无"
        )

        return {
            "text": text[:100],
            "matched_count": len(matched),
            "matched_keywords": [m["keyword"] for m in matched],
            "max_risk_level": risk_label,
            "details": matched,
        }

    def risk_distribution(self) -> dict[str, int]:
        """按风险级别统计敏感词分布。"""
        rows = store.rows(self.MODULE)
        dist: dict[str, int] = {}
        for row in rows:
            risk = str(row.get("风险级别", "低"))
            dist[risk] = dist.get(risk, 0) + 1
        return dist

    def domain_snapshot(self) -> dict[str, Any]:
        """返回敏感词库状态。"""
        base = super().domain_snapshot()
        base["risk_distribution"] = self.risk_distribution()
        return base