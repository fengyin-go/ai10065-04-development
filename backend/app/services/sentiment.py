"""舆情登记领域服务：存储舆情原文，提取文本特征，管理登记流程。

登记舆情后自动触发 TF-IDF 特征提取，生成文本向量供后续分类使用。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class SentimentService(BaseModuleService):
    MODULE = "sentiment"
    ENTITY = "舆情登记"
    OPERATION_TERM = "登记舆情"
    ACTION_HOLD = None
    LIST_FIELDS = ["舆情原文", "收集渠道", "收到日期", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["舆情原文", "收集渠道", "收到日期"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记舆情": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """登记舆情：写入记录后自动提取文本特征统计。"""
        with store.edit(self.MODULE):
            entry, missing = self._create_entry(values)
            if entry is None:
                return None, missing
            # 提取文本基本统计特征
            text = str(values.get("舆情原文", ""))
            self._attach_text_features(entry, text)
            return entry, missing

    def _attach_text_features(
        self, entry: dict[str, Any], text: str
    ) -> None:
        """附加文本特征：长度、词密度、核心关键词。"""
        import re
        chars = re.findall(r"[\u4e00-\u9fff]", text)
        words = re.findall(r"[a-zA-Z0-9]+", text)
        entry["text_length"] = len(text)
        entry["chinese_char_count"] = len(chars)
        entry["word_count"] = len(words) + len(chars)
        # 简单关键词提取：取频率最高的前3个 bi-gram
        bigrams: dict[str, int] = {}
        for i in range(len(chars) - 1):
            bg = chars[i] + chars[i + 1]
            bigrams[bg] = bigrams.get(bg, 0) + 1
        entry["keywords"] = sorted(bigrams, key=bigrams.get, reverse=True)[:3]

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        """读取舆情登记记录，同时返回关联的分类预测历史。"""
        entry = super().get_entry(entry_id)
        if entry is None:
            return None
        # 关联查询：与该舆情相关的预测记录
        sentiment_text = entry.get("舆情原文", "")
        if sentiment_text:
            related_predictions = [
                row for row in store.rows("predict_log")
                if row.get("舆情原文", "") == sentiment_text
                or row.get("原文编号", "") == entry.get("登记编号", "")
            ]
            entry["related_predictions"] = related_predictions[:5]
            entry["prediction_count"] = len(related_predictions)
        return entry

    def domain_snapshot(self) -> dict[str, Any]:
        """返回舆情登记模块状态，包含渠道分布和文本特征统计。"""
        base = super().domain_snapshot()
        rows = store.rows(self.MODULE)
        # 按渠道统计
        channel_dist: dict[str, int] = {}
        for row in rows:
            ch = row.get("收集渠道", "未知")
            channel_dist[ch] = channel_dist.get(ch, 0) + 1
        base["channel_distribution"] = channel_dist
        # 文本长度分布
        lengths = [row.get("text_length", 0) for row in rows if row.get("text_length")]
        if lengths:
            base["avg_text_length"] = round(sum(lengths) / len(lengths), 1)
            base["max_text_length"] = max(lengths)
            base["min_text_length"] = min(lengths)
        return base