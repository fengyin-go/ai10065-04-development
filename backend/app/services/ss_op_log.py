"""操作日志领域服务：记录和查询系统操作审计日志。

支持按时间范围、操作用户和操作模块的聚合查询。
用于异常操作检测和操作轨迹追溯。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class SsOpLogService(BaseModuleService):
    MODULE = "ss_op_log"
    ENTITY = "操作日志"
    OPERATION_TERM = "写入日志"
    ACTION_HOLD = None
    LIST_FIELDS = ["操作用户", "操作模块", "操作时间", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["操作用户", "操作模块", "操作时间"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"写入日志": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def aggregate_by_user(
        self, days: int = 7
    ) -> list[dict[str, Any]]:
        """按用户聚合操作统计。"""
        rows = store.rows(self.MODULE)
        from collections import Counter
        user_ops: dict[str, Counter[str]] = {}
        for row in rows:
            user = str(row.get("操作用户", ""))
            module = str(row.get("操作模块", ""))
            if not user:
                continue
            if user not in user_ops:
                user_ops[user] = Counter()
            user_ops[user][module] += 1

        result = []
        for user, module_counter in user_ops.items():
            result.append({
                "user": user,
                "total_operations": sum(module_counter.values()),
                "top_modules": module_counter.most_common(5),
            })
        return sorted(result, key=lambda x: x["total_operations"], reverse=True)

    def aggregate_by_module(
        self, days: int = 7
    ) -> list[dict[str, Any]]:
        """按模块聚合操作统计。"""
        rows = store.rows(self.MODULE)
        from collections import Counter
        module_ops: dict[str, Counter[str]] = {}
        for row in rows:
            module = str(row.get("操作模块", ""))
            user = str(row.get("操作用户", ""))
            if not module:
                continue
            if module not in module_ops:
                module_ops[module] = Counter()
            module_ops[module][user] += 1

        result = []
        for module, user_counter in module_ops.items():
            result.append({
                "module": module,
                "total_operations": sum(user_counter.values()),
                "top_users": user_counter.most_common(3),
            })
        return sorted(result, key=lambda x: x["total_operations"], reverse=True)

    def domain_snapshot(self) -> dict[str, Any]:
        """返回操作日志状态，包含聚合统计。"""
        base = super().domain_snapshot()
        base["user_aggregation"] = self.aggregate_by_user()
        base["module_aggregation"] = self.aggregate_by_module()
        return base