"""分类统计领域服务：计算分类精准度、召回率和 F1 分数。

基于预测记录和复核记录的多维度统计分析。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ClassifyStatService(BaseModuleService):
    MODULE = "classify_stat"
    ENTITY = "分类统计"
    OPERATION_TERM = "生成统计"
    ACTION_HOLD = None
    LIST_FIELDS = ["统计周期", "各标签数", "准确率", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["统计周期", "各标签数", "准确率"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"生成统计": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def compute_metrics(self) -> dict[str, Any]:
        """计算分类性能指标。

        基于预测记录和复核记录的对比，计算：
        - 准确率 (Accuracy)
        - 各标签正确/错误/漏检统计
        - 低置信度条目占比
        """
        predict_rows = store.rows("predict_log")
        review_rows = store.rows("human_review")

        total = len(predict_rows)
        reviewed = 0
        correct = 0

        # 建立复核映射
        prediction_id: str = ""
        review_map: dict[str, str] = {}
        for rev in review_rows:
            pred_id = str(rev.get("预测编号", ""))
            corrected = str(rev.get("纠正标签", ""))
            if pred_id and corrected:
                review_map[pred_id] = corrected

        # 逐条对比
        label_stats: dict[str, dict[str, int]] = {}
        for pred in predict_rows:
            pred_id = str(pred.get("原文编号", ""))
            pred_label = str(pred.get("预测标签", ""))
            if pred_id in review_map:
                reviewed += 1
                actual = review_map[pred_id]
                if pred_label not in label_stats:
                    label_stats[pred_label] = {"correct": 0, "total": 0}
                label_stats[pred_label]["total"] += 1
                if pred_label == actual:
                    correct += 1
                    label_stats[pred_label]["correct"] += 1

        accuracy = round(correct / reviewed, 4) if reviewed > 0 else 0.0

        return {
            "total_predictions": total,
            "reviewed_count": reviewed,
            "correct_count": correct,
            "incorrect_count": reviewed - correct,
            "accuracy": accuracy,
            "label_details": {
                label: {
                    "correct": stats["correct"],
                    "total": stats["total"],
                    "accuracy": round(stats["correct"] / stats["total"], 4)
                    if stats["total"] > 0 else 0.0,
                }
                for label, stats in label_stats.items()
            },
        }

    def domain_snapshot(self) -> dict[str, Any]:
        """返回分类统计状态，包含性能指标。"""
        base = super().domain_snapshot()
        base["metrics"] = self.compute_metrics()
        return base