"""预测记录领域服务：管理 AI 分类预测的历史记录和统计分析。

每次 AI 预测后生成预测记录，记录预测标签、置信度分数。
支持按时间范围和标签筛选的准确率统计。
"""
from __future__ import annotations

from statistics import mean, stdev
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class PredictLogService(BaseModuleService):
    MODULE = "predict_log"
    ENTITY = "预测记录"
    OPERATION_TERM = "执行预测"
    ACTION_HOLD = None
    LIST_FIELDS = ["原文编号", "预测标签", "置信分数", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["原文编号", "预测标签", "置信分数"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"执行预测": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """创建预测记录时验证置信度范围为 0-1。"""
        entry, missing = super()._create_entry(values)
        if entry is None:
            return None, missing
        try:
            conf = float(values.get("置信分数", 0))
            if conf < 0 or conf > 1:
                return None, ["置信分数范围应为 0 到 1"]
            entry["confidence_level"] = self._confidence_level(conf)
        except (ValueError, TypeError):
            return None, ["置信分数格式无效"]
        return entry, missing

    @staticmethod
    def _confidence_level(score: float) -> str:
        if score >= 0.8:
            return "高"
        elif score >= 0.5:
            return "中"
        elif score > 0:
            return "低"
        return "无法判定"

    def accuracy_stats(self) -> dict[str, Any]:
        """计算预测准确率统计。

        将预测标签与复核记录中的纠正标签对比得出准确率。
        """
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        review_rows = store.rows("human_review")
        correct = 0
        reviewed = 0
        for pred in confirmed:
            pred_label = str(pred.get("预测标签", ""))
            # 查找对应的复核记录
            for review in review_rows:
                if str(review.get("预测编号", "")) == str(pred.get("原文编号", "")):
                    reviewed += 1
                    if review.get("纠正标签") == pred_label:
                        correct += 1
                    break
        accuracy = round(correct / reviewed, 4) if reviewed > 0 else 0.0
        # 置信度分布
        conf_scores = [
            float(r.get("置信分数", 0))
            for r in confirmed
            if r.get("置信分数") is not None
        ]
        return {
            "total_predictions": len(confirmed),
            "reviewed_count": reviewed,
            "correct_count": correct,
            "accuracy": accuracy,
            "avg_confidence": round(mean(conf_scores), 4) if conf_scores else 0,
            "min_confidence": round(min(conf_scores), 4) if conf_scores else 0,
            "max_confidence": round(max(conf_scores), 4) if conf_scores else 0,
        }

    def domain_snapshot(self) -> dict[str, Any]:
        """返回预测记录状态，包含准确率和置信度统计。"""
        base = super().domain_snapshot()
        stats = self.accuracy_stats()
        base["accuracy"] = stats["accuracy"]
        base["avg_confidence"] = stats["avg_confidence"]
        return base