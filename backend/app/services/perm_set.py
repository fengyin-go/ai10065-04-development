"""访问控制领域服务：管理角色的模块访问权限和数据边界。

控制不同角色可以访问哪些业务模块和数据范围。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class PermSetService(BaseModuleService):
    MODULE = "perm_set"
    ENTITY = "访问控制"
    OPERATION_TERM = "保存配置"
    ACTION_HOLD = None
    LIST_FIELDS = ["角色名称", "模块范围", "数据边界", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["角色名称", "模块范围", "数据边界"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"保存配置": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def check_access(
        self, role: str, module_key: str
    ) -> tuple[bool, str]:
        """检查指定角色是否有权访问指定模块。

        返回 (是否允许, 原因)。
        """
        rows = store.rows(self.MODULE)
        perm = None
        for row in rows:
            if row.get("角色名称") == role and row.get("status") == "已确认":
                perm = row
                break

        if perm is None:
            return False, f"角色「{role}」未配置访问权限"

        scope = str(perm.get("模块范围", ""))
        if scope == "全部" or module_key in scope:
            return True, ""

        return False, f"角色「{role}」无权访问「{module_key}」模块"

    def role_modules(self, role: str) -> dict[str, Any]:
        """获取角色的模块访问范围和数据边界。"""
        rows = store.rows(self.MODULE)
        for row in rows:
            if row.get("角色名称") == role and row.get("status") == "已确认":
                return {
                    "role": role,
                    "modules": str(row.get("模块范围", "")),
                    "data_boundary": str(row.get("数据边界", "")),
                    "permission_id": row["id"],
                }
        return {"role": role, "modules": "", "data_boundary": "", "permission_id": None}

    def all_roles(self) -> list[dict[str, Any]]:
        """所有已确认角色的访问权限列表。"""
        rows = store.rows(self.MODULE)
        return [
            {
                "role": r.get("角色名称", ""),
                "modules": r.get("模块范围", ""),
                "data_boundary": r.get("数据边界", ""),
            }
            for r in rows
            if r.get("status") == "已确认"
        ]

    def domain_snapshot(self) -> dict[str, Any]:
        """返回访问控制状态。"""
        base = super().domain_snapshot()
        base["roles"] = self.all_roles()
        return base