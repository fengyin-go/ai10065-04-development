"""标签字典领域服务：管理标签体系，支持层级分类和标签激活统计。

标签按所属大类分组，大类间存在层级关系。
标签被分类规则引用后自动标记为已激活。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class TagDictService(BaseModuleService):
    MODULE = "tag_dict"
    ENTITY = "标签字典"
    OPERATION_TERM = "发布标签"
    ACTION_HOLD = None
    LIST_FIELDS = ["标签名称", "判定说明", "所属大类", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["标签名称", "判定说明", "所属大类"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"发布标签": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """发布标签时检查同名冲突。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action == "发布标签":
            name = entry.get("标签名称", "")
            # 检查是否存在同名已确认标签
            for row in store.rows(self.MODULE):
                if (row.get("标签名称") == name
                        and row["id"] != entry_id
                        and row.get("status") == "已确认"):
                    return None, f"标签「{name}」已存在已确认版本，请先撤回旧版本"

        return super()._run_action(entry_id, action)

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        """读取标签信息，同时返回引用该标签的分类规则列表。"""
        entry = super().get_entry(entry_id)
        if entry is None:
            return None
        # 关联查询：引用该标签的分类规则
        tag_name = entry.get("标签名称", "")
        related_rules = [
            row for row in store.rows("classify_rule")
            if tag_name in str(row.get("适用标签", ""))
        ]
        entry["related_rules"] = related_rules[:5]
        entry["rule_count"] = len(related_rules)
        # 关联查询：以该标签为父或子的关系
        related_relations = [
            row for row in store.rows("tag_relation")
            if row.get("父标签") == tag_name or row.get("子标签") == tag_name
        ]
        entry["related_relations"] = related_relations[:5]
        return entry

    def tree(self) -> dict[str, Any]:
        """构建标签字典树：按所属大类分组的层级结构。"""
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        tree: dict[str, list[dict[str, Any]]] = {}
        for row in confirmed:
            cat = row.get("所属大类", "未分类")
            if cat not in tree:
                tree[cat] = []
            tree[cat].append({
                "name": row.get("标签名称", ""),
                "desc": row.get("判定说明", ""),
                "version": row.get("生效版本", ""),
            })
        return {
            "categories": list(tree.keys()),
            "total_tags": len(confirmed),
            "tree": tree,
        }

    def domain_snapshot(self) -> dict[str, Any]:
        """返回标签字典状态，包含大类分布和激活统计。"""
        base = super().domain_snapshot()
        rows = store.rows(self.MODULE)
        # 大类分布
        cat_dist: dict[str, int] = {}
        for row in rows:
            cat = row.get("所属大类", "未分类")
            cat_dist[cat] = cat_dist.get(cat, 0) + 1
        base["category_distribution"] = cat_dist
        # 激活统计：被规则引用的标签数
        rule_rows = store.rows("classify_rule")
        referenced: set[str] = set()
        for rule in rule_rows:
            applicable = str(rule.get("适用标签", ""))
            for row in rows:
                if row.get("标签名称", "") in applicable:
                    referenced.add(str(row.get("id", "")))
        base["activated_tags"] = len(referenced)
        base["total_tags"] = len(rows)
        return base