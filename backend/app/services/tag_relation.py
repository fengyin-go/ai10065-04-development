"""标签关系领域服务：管理标签之间的层级和关联关系。

支持标签关系图谱构建、传递闭包计算和环路检测。
标签关系类型包括：父子（层级）、相关（关联）、互斥（互斥）。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class TagRelationService(BaseModuleService):
    MODULE = "tag_relation"
    ENTITY = "标签关系"
    OPERATION_TERM = "建立关系"
    ACTION_HOLD = None
    LIST_FIELDS = ["父标签", "子标签", "关系类型", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["父标签", "子标签", "关系类型"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"建立关系": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        """建立关系时检测环路。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"

        if action == "建立关系":
            parent = entry.get("父标签", "")
            child = entry.get("子标签", "")
            if parent == child:
                return None, "不能建立自引用关系"
            if self._has_cycle(parent, child):
                return None, f"建立关系会导致环路：{child} → ... → {parent}"

        return super()._run_action(entry_id, action)

    def _has_cycle(
        self, parent: str, child: str, max_depth: int = 20
    ) -> bool:
        """检测添加 parent → child 是否形成环路。

        从 child 出发向上追溯，看是否能回到 parent。
        """
        rows = store.rows(self.MODULE)
        confirmed = [
            r for r in rows
            if r.get("status") == "已确认" or r.get("status") == "待确认"
        ]

        # 构建已有的父子图
        graph: dict[str, set[str]] = {}
        for row in confirmed:
            p = row.get("父标签", "")
            c = row.get("子标签", "")
            if p and c:
                if p not in graph:
                    graph[p] = set()
                graph[p].add(c)

        # 从 child 出发，检查能否到达 parent
        visited: set[str] = set()
        stack = [child]
        depth = 0
        while stack and depth < max_depth:
            current = stack.pop()
            if current == parent:
                return True
            if current in visited:
                continue
            visited.add(current)
            stack.extend(graph.get(current, set()))
            depth += 1

        return False

    def build_graph(self) -> dict[str, Any]:
        """构建标签关系图谱数据结构。"""
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]

        nodes: set[str] = set()
        edges: list[dict[str, str]] = []

        for row in confirmed:
            parent = row.get("父标签", "")
            child = row.get("子标签", "")
            rtype = row.get("关系类型", "related")
            if parent and child:
                nodes.add(parent)
                nodes.add(child)
                edges.append({
                    "from": parent,
                    "to": child,
                    "type": rtype,
                    "relation_id": str(row.get("id", "")),
                })

        return {
            "nodes": sorted(nodes),
            "edges": edges,
            "node_count": len(nodes),
            "edge_count": len(edges),
        }

    def connected_components(self) -> list[list[str]]:
        """计算连通分量（不考虑方向的联通图）。"""
        graph_data = self.build_graph()
        if not graph_data["nodes"]:
            return []

        # 无向图
        adj: dict[str, set[str]] = {}
        for n in graph_data["nodes"]:
            adj[n] = set()
        for edge in graph_data["edges"]:
            adj[edge["from"]].add(edge["to"])
            adj[edge["to"]].add(edge["from"])

        visited: set[str] = set()
        components: list[list[str]] = []

        for node in sorted(adj.keys()):
            if node in visited:
                continue
            comp: list[str] = []
            stack = [node]
            while stack:
                current = stack.pop()
                if current in visited:
                    continue
                visited.add(current)
                comp.append(current)
                stack.extend(adj.get(current, set()) - visited)
            if comp:
                components.append(sorted(comp))

        return components

    def domain_snapshot(self) -> dict[str, Any]:
        """返回标签关系状态，包含图谱统计。"""
        base = super().domain_snapshot()
        graph = self.build_graph()
        base["graph"] = {
            "node_count": graph["node_count"],
            "edge_count": graph["edge_count"],
            "components": len(self.connected_components()),
        }
        return base