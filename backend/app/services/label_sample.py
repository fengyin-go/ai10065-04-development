"""标注样本领域服务：管理训练样本的质量评分和分布统计。

每个标注样本记录标注人员、正确标签和标注时间。
支持样本质量评分和按标签/标注人的分布统计。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class LabelSampleService(BaseModuleService):
    MODULE = "label_sample"
    ENTITY = "标注样本"
    OPERATION_TERM = "确认标注"
    ACTION_HOLD = None
    LIST_FIELDS = ["样本文本", "正确标签", "标注人员", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["样本文本", "正确标签", "标注人员"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认标注": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """确认标注时附加样本质量评分。"""
        entry, missing = super()._create_entry(values)
        if entry is None:
            return None, missing
        # 样本质量评分：基于文本长度和是否含有效关键词
        text = str(values.get("样本文本", ""))
        label = str(values.get("正确标签", ""))
        score = self._score_sample(text, label)
        entry["quality_score"] = round(score, 2)
        return entry, missing

    @staticmethod
    def _score_sample(text: str, label: str) -> float:
        """样本质量评分。

        评分因素：文本长度（太短扣分）、是否包含标签关键词（加分）、
        是否含特殊字符（减分）。
        """
        score = 5.0  # 基准分
        # 文本长度
        length = len(text)
        if length < 5:
            score -= 2.0
        elif length > 100:
            score += 1.0
        # 标签关键词包含度
        label_chars = set(label)
        text_chars = set(text)
        overlap = len(label_chars & text_chars)
        if overlap > 0:
            score += min(overlap * 0.5, 2.0)
        # 纯数字/符号扣分
        import re
        alpha = len(re.findall(r"[\u4e00-\u9fffA-Za-z]", text))
        if alpha < length * 0.3:
            score -= 1.5
        return max(0, min(10, score))

    def distribution_by_label(self) -> list[dict[str, Any]]:
        """按标签统计样本分布。"""
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        dist: dict[str, int] = {}
        for row in confirmed:
            label = str(row.get("正确标签", ""))
            dist[label] = dist.get(label, 0) + 1
        return [
            {"label": k, "count": v}
            for k, v in sorted(dist.items(), key=lambda x: x[1], reverse=True)
        ]

    def distribution_by_annotator(self) -> list[dict[str, Any]]:
        """按标注人员统计样本分布。"""
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        dist: dict[str, dict[str, Any]] = {}
        for row in confirmed:
            person = str(row.get("标注人员", ""))
            if person not in dist:
                dist[person] = {"annotator": person, "count": 0, "avg_score": 0.0}
            entry = dist[person]
            entry["count"] += 1
            entry["avg_score"] = (
                (entry["avg_score"] * (entry["count"] - 1) + row.get("quality_score", 0))
                / entry["count"]
            )
        return sorted(dist.values(), key=lambda x: x["count"], reverse=True)

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        """读取样本，同时返回同标签的其他样本参考。"""
        entry = super().get_entry(entry_id)
        if entry is None:
            return None
        label = entry.get("正确标签", "")
        peers = [
            row for row in store.rows(self.MODULE)
            if row.get("正确标签") == label and row["id"] != entry_id
        ]
        entry["peer_samples"] = peers[:5]
        entry["peer_count"] = len(peers)
        return entry

    def domain_snapshot(self) -> dict[str, Any]:
        """返回标注样本状态，包含标签分布和质量统计。"""
        base = super().domain_snapshot()
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        base["total_confirmed"] = len(confirmed)
        base["label_distribution"] = self.distribution_by_label()
        # 平均质量分
        scores = [r.get("quality_score", 0) for r in confirmed if r.get("quality_score") is not None]
        base["avg_quality_score"] = round(sum(scores) / len(scores), 2) if scores else 0
        return base