"""规则版本领域服务：管理分类规则的多版本控制。

支持版本对比、版本回滚和生效日期管理。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class RuleVersionService(BaseModuleService):
    MODULE = "rule_version"
    ENTITY = "规则版本"
    OPERATION_TERM = "发布版本"
    ACTION_HOLD = None
    LIST_FIELDS = ["版本编号", "生效日期", "变更说明", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["版本编号", "生效日期", "变更说明"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已回滚"]
    ACTION_RULES = {
        "发布版本": "已确认",
        "提交确认": "待确认",
        "回滚版本": "已回滚",
        "撤回记录": "已撤回",
    }
    NEGATIVE_ACTIONS = ["回滚版本", "撤回记录"]

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """发布版本时检查是否已有同版本号已确认版本。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action == "发布版本":
            ver = entry.get("版本编号", "")
            for row in store.rows(self.MODULE):
                if (row["id"] != entry_id
                        and row.get("版本编号") == ver
                        and row.get("status") == "已确认"):
                    return None, f"版本 {ver} 已存在已确认记录"

        return super()._run_action(entry_id, action)

    def version_history(self) -> list[dict[str, Any]]:
        """版本历史列表，按生效日期排序。"""
        rows = store.rows(self.MODULE)
        versions = [
            {
                "id": r["id"],
                "version": r.get("版本编号", ""),
                "effective_date": r.get("生效日期", ""),
                "changes": r.get("变更说明", ""),
                "status": r.get("status", ""),
                "owner": r.get("负责人", ""),
            }
            for r in rows
        ]
        return sorted(
            versions,
            key=lambda v: str(v.get("effective_date", "")),
            reverse=True,
        )

    def domain_snapshot(self) -> dict[str, Any]:
        """返回规则版本状态，包含版本历史。"""
        base = super().domain_snapshot()
        base["version_history"] = self.version_history()
        return base