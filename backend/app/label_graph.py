"""标签关系图谱计算：连通分量、中心性和关联推荐。

基于标签关系数据构建有向图，计算图结构特征，
支持传递闭包、中心度分析和标签关联推荐。
"""
from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from app.store import store


class LabelGraph:
    """标签关系有向图计算引擎。

    - 构建邻接表表示
    - 计算传递闭包（Floyd-Warshall 简化版）
    - 连通分量检测
    - 入度/出度中心性分析
    - 关联标签推荐（共同父标签、共同邻居）
    """

    def __init__(self):
        self._graph: dict[str, dict[str, set[str]]] = {}
        self._built = False

    def build(self) -> dict[str, dict[str, set[str]]]:
        """从标签关系数据构建有向图。

        返回 {node: {'parents': set, 'children': set, 'related': set}}。
        """
        rows = store.rows("tag_relation")
        active = [r for r in rows if r.get("status") == "已确认"]

        graph: dict[str, dict[str, set[str]]] = {}
        tag_rows = store.rows("tag_dict")
        confirmed_tags = [
            r for r in tag_rows if r.get("status") == "已确认"
        ]

        # 初始化所有标签节点
        for tag in confirmed_tags:
            name = tag.get("标签名称", "")
            if name:
                graph[name] = {
                    "parents": set(),
                    "children": set(),
                    "related": set(),
                    "category": tag.get("所属大类", ""),
                }

        # 添加关系边
        for rel in active:
            parent = rel.get("父标签", "")
            child = rel.get("子标签", "")
            rtype = rel.get("关系类型", "related")

            if parent not in graph:
                graph[parent] = {
                    "parents": set(), "children": set(),
                    "related": set(), "category": "",
                }
            if child not in graph:
                graph[child] = {
                    "parents": set(), "children": set(),
                    "related": set(), "category": "",
                }

            if rtype == "层级":
                graph[parent]["children"].add(child)
                graph[child]["parents"].add(parent)
            else:
                graph[parent]["related"].add(child)
                graph[child]["related"].add(parent)

        self._graph = graph
        self._built = True
        return graph

    @property
    def graph(self) -> dict[str, dict[str, set[str]]]:
        if not self._built:
            self.build()
        return self._graph

    def ancestors(self, node: str, max_depth: int = 10) -> list[str]:
        """获取节点的所有祖先（父节点的传递闭包）。"""
        g = self.graph
        if node not in g:
            return []
        visited: set[str] = set()
        queue = list(g[node]["parents"])
        ancestors: list[str] = []
        depth = 0
        while queue and depth < max_depth:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            ancestors.append(current)
            if current in g:
                queue.extend(g[current]["parents"] - visited)
            depth += 1
        return list(dict.fromkeys(ancestors))

    def descendants(self, node: str, max_depth: int = 10) -> list[str]:
        """获取节点的所有后代（子节点的传递闭包）。"""
        g = self.graph
        if node not in g:
            return []
        visited: set[str] = set()
        queue = list(g[node]["children"])
        descendants: list[str] = []
        depth = 0
        while queue and depth < max_depth:
            current = queue.pop(0)
            if current in visited:
                continue
            visited.add(current)
            descendants.append(current)
            if current in g:
                queue.extend(g[current]["children"] - visited)
            depth += 1
        return list(dict.fromkeys(descendants))

    def common_parents(
        self, node_a: str, node_b: str
    ) -> list[str]:
        """查找两个节点的共同父节点。"""
        ancestors_a = set(self.ancestors(node_a))
        ancestors_b = set(self.ancestors(node_b))
        return sorted(ancestors_a & ancestors_b)

    def category_members(self, category_name: str) -> list[str]:
        """获取指定大类下的所有标签。"""
        g = self.graph
        if category_name not in g:
            return [
                n for n, data in g.items()
                if data.get("category") == category_name
            ]
        return sorted(g[category_name]["children"])

    def centrality(self) -> list[dict[str, Any]]:
        """计算各节点的中心性指标。

        指标：
        - in_degree: 被引用次数（作为子标签）
        - out_degree: 引用次数（作为父标签）
        - total_connections: 总连接数
        """
        g = self.graph
        scores = []
        for node, edges in g.items():
            in_deg = len(edges["parents"])
            out_deg = len(edges["children"])
            related = len(edges["related"])
            scores.append({
                "node": node,
                "in_degree": in_deg,
                "out_degree": out_deg,
                "related_count": related,
                "total_connections": in_deg + out_deg + related,
                "category": edges.get("category", ""),
            })

        scores.sort(key=lambda x: x["total_connections"], reverse=True)
        return scores

    def recommend_related_labels(
        self, label: str, max_results: int = 5
    ) -> list[dict[str, Any]]:
        """推荐与指定标签可能相关的标签。

        推荐依据：
        - 共同父标签下的兄弟节点
        - 通过中间节点关联的标签
        - 同一大类的其他标签
        """
        g = self.graph
        if label not in g:
            return []

        recommendations: dict[str, float] = {}

        # 找到父标签下的兄弟节点
        for parent in g[label]["parents"]:
            for sibling in g.get(parent, {}).get("children", set()):
                if sibling != label:
                    recommendations[sibling] = (
                        recommendations.get(sibling, 0) + 0.8
                    )

        # 共享子标签的节点
        for child in g[label]["children"]:
            for co_parent in g.get(child, {}).get("parents", set()):
                if co_parent != label:
                    recommendations[co_parent] = (
                        recommendations.get(co_parent, 0) + 0.5
                    )

        # 同一大类
        category = g[label].get("category", "")
        if category:
            for node, edges in g.items():
                if node != label and edges.get("category") == category:
                    recommendations[node] = (
                        recommendations.get(node, 0) + 0.3
                    )

        # 排序
        ranked = sorted(
            recommendations.items(), key=lambda x: x[1], reverse=True
        )[:max_results]

        return [
            {"label": r[0], "score": round(r[1], 2)}
            for r in ranked
        ]

    def connected_components(self) -> list[list[str]]:
        """计算无向连通分量。

        忽略边方向，构建无向图找到所有连通子图。
        """
        g = self.graph
        # 构建无向邻接表
        adj: dict[str, set[str]] = {}
        for node in g:
            adj[node] = set()
            adj[node].update(g[node]["parents"])
            adj[node].update(g[node]["children"])
            adj[node].update(g[node]["related"])

        # 补充反向边
        for node, edges in g.items():
            for parent in edges["parents"]:
                if parent not in adj:
                    adj[parent] = set()
                adj[parent].add(node)
            for child in edges["children"]:
                if child not in adj:
                    adj[child] = set()
                adj[child].add(node)
            for r in edges["related"]:
                if r not in adj:
                    adj[r] = set()
                adj[r].add(node)

        # DFS 找连通分量
        visited: set[str] = set()
        components: list[list[str]] = []

        for node in sorted(adj.keys()):
            if node in visited:
                continue
            stack = [node]
            comp: list[str] = []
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

    def to_dag_format(self) -> dict[str, Any]:
        """导出为前端可视化 DAG 格式。

        包含节点位置信息和边样式。
        """
        g = self.graph
        nodes = []
        edges = []

        categories = set()
        for name, data in g.items():
            cat = data.get("category", "未分类")
            categories.add(cat)
            nodes.append({
                "id": name,
                "label": name[:10],
                "category": cat,
                "in_degree": len(data["parents"]),
                "out_degree": len(data["children"]),
            })

        # 所有节点索引
        node_ids = {n["id"]: i for i, n in enumerate(nodes)}
        for name, data in g.items():
            if name not in node_ids:
                continue
            for child in data["children"]:
                if child in node_ids:
                    edges.append({
                        "source": name,
                        "target": child,
                        "type": "hierarchy",
                        "style": "solid",
                    })
            for related in data["related"]:
                if related in node_ids:
                    edges.append({
                        "source": name,
                        "target": related,
                        "type": "related",
                        "style": "dashed",
                    })

        return {
            "nodes": nodes,
            "edges": edges,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "categories": sorted(categories),
            "components": len(self.connected_components()),
        }


# 单例
label_graph = LabelGraph()