"""分类批次领域服务：管理批量分类任务的进度和聚合结果。

批量对舆情文本进行分类时，追踪批次进度、完成率和聚合标签分布。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ClassifyBatchService(BaseModuleService):
    MODULE = "classify_batch"
    ENTITY = "分类批次"
    OPERATION_TERM = "启动批次"
    ACTION_HOLD = None
    LIST_FIELDS = ["批次编号", "进入日期", "数据范围", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["批次编号", "进入日期", "数据范围"]
    STATUS_ORDER = ["草稿", "待执行", "执行中", "已完成", "已撤回"]
    ACTION_RULES = {
        "启动批次": "已完成",
        "提交确认": "待执行",
        "开始执行": "执行中",
        "完成批次": "已完成",
        "撤回记录": "已撤回",
    }
    NEGATIVE_ACTIONS = ["撤回记录"]

    def batch_progress(self, batch_id: int) -> dict[str, Any]:
        """获取批次进度：已完成/总数、标签分布。"""
        batch = store.find(self.MODULE, batch_id)
        if not batch:
            return {"batch_id": batch_id, "status": "not_found"}
        # 查找该批次的预测记录
        predict_rows = store.rows("predict_log")
        related = [
            p for p in predict_rows
            if str(p.get("登记编号", "")).startswith(str(batch.get("批次编号", "")))
        ]
        from collections import Counter
        label_dist = Counter(str(p.get("预测标签", "")) for p in related if p.get("预测标签"))

        return {
            "batch_id": batch_id,
            "batch_name": batch.get("批次编号", ""),
            "total_items": len(related),
            "status": batch.get("status", ""),
            "label_distribution": dict(label_dist.most_common(10)),
            "start_date": batch.get("进入日期", ""),
            "scope": batch.get("数据范围", ""),
        }

    def domain_snapshot(self) -> dict[str, Any]:
        """返回分类批次状态。"""
        base = super().domain_snapshot()
        rows = store.rows(self.MODULE)
        completed = sum(1 for r in rows if r.get("status") == "已完成")
        in_progress = sum(1 for r in rows if r.get("status") == "执行中")
        base["completed_batches"] = completed
        base["in_progress_batches"] = in_progress
        return base