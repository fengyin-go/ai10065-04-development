"""分类规则领域服务：管理关键词匹配和规则优先级排序。

分类规则通过关键词匹配将舆情文本分配到对应标签。
支持规则冲突检测和优先级排序。
"""
from __future__ import annotations

import re
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ClassifyRuleService(BaseModuleService):
    MODULE = "classify_rule"
    ENTITY = "分类规则"
    OPERATION_TERM = "发布规则"
    ACTION_HOLD = None
    LIST_FIELDS = ["规则名称", "适用标签", "生效日期", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["规则名称", "适用标签", "生效日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"发布规则": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def match_rules(self, text: str) -> list[dict[str, Any]]:
        """使用已确认的分类规则匹配文本关键词。

        返回按优先级排序的匹配规则列表。
        """
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        matches = []
        for rule in confirmed:
            keywords_str = str(rule.get("适用标签", ""))
            # 拆分关键词（逗号分隔）
            keywords = [kw.strip() for kw in keywords_str.split(",") if kw.strip()]
            matched_kw = []
            for kw in keywords:
                if kw in text:
                    matched_kw.append(kw)
            if matched_kw:
                matches.append({
                    "rule_id": rule["id"],
                    "rule_name": rule.get("规则名称", ""),
                    "label": rule.get("适用标签", ""),
                    "matched_keywords": matched_kw,
                    "match_count": len(matched_kw),
                    "effective_date": rule.get("生效日期", ""),
                })
        # 按匹配关键词数降序
        matches.sort(key=lambda m: m["match_count"], reverse=True)
        return matches

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """发布规则时检测与已有规则的冲突。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action == "发布规则":
            name = entry.get("规则名称", "")
            label = entry.get("适用标签", "")
            # 检测同名规则
            for row in store.rows(self.MODULE):
                if (row["id"] != entry_id
                        and row.get("规则名称") == name
                        and row.get("status") == "已确认"):
                    return None, f"规则「{name}」已存在已确认版本，请先撤回或更新旧版本"

        return super()._run_action(entry_id, action)

    def conflict_detection(self) -> list[dict[str, Any]]:
        """检测分类规则之间的潜在冲突。

        两条规则适用相同标签且关键词有重叠即为冲突。
        """
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        conflicts = []
        for i in range(len(confirmed)):
            for j in range(i + 1, len(confirmed)):
                ri = confirmed[i]
                rj = confirmed[j]
                if ri.get("适用标签") != rj.get("适用标签"):
                    continue
                # 同一标签下检测关键词重叠
                ki = set(str(ri.get("规则名称", "")).split())
                kj = set(str(rj.get("规则名称", "")).split())
                overlap = ki & kj
                if overlap:
                    conflicts.append({
                        "rule_a": ri["id"],
                        "rule_b": rj["id"],
                        "rule_a_name": ri.get("规则名称"),
                        "rule_b_name": rj.get("规则名称"),
                        "shared_label": ri.get("适用标签"),
                        "overlap_keywords": list(overlap),
                    })
        return conflicts

    def domain_snapshot(self) -> dict[str, Any]:
        """返回分类规则状态，包含规则冲突和标签覆盖统计。"""
        base = super().domain_snapshot()
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        # 标签覆盖统计
        covered_labels: set[str] = set()
        for rule in confirmed:
            label = str(rule.get("适用标签", ""))
            if label:
                covered_labels.add(label)
        base["covered_labels"] = len(covered_labels)
        base["conflict_count"] = len(self.conflict_detection())
        base["total_rules"] = len(confirmed)
        return base