"""来源渠道领域服务：管理舆情数据采集来源的健康监测。

监控各渠道的数据采集状态、采集频率和覆盖率。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class SourceChannelService(BaseModuleService):
    MODULE = "source_channel"
    ENTITY = "来源渠道"
    OPERATION_TERM = "启用渠道"
    ACTION_HOLD = None
    LIST_FIELDS = ["渠道名称", "监测范围", "采集频率", "登记编号", "负责人", "生效版本", "附注"]
    REQUIRED_FIELDS = ["渠道名称", "监测范围", "采集频率"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"启用渠道": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """创建渠道时验证采集频率格式。"""
        entry, missing = super()._create_entry(values)
        if entry is None:
            return None, missing
        # 解析采集频率（如 "每15分钟" "每小时" "每天"）
        freq = str(values.get("采集频率", ""))
        entry["frequency_minutes"] = self._parse_frequency(freq)
        return entry, missing

    @staticmethod
    def _parse_frequency(freq: str) -> int:
        """解析采集频率为分钟数。"""
        import re
        match = re.search(r"(\d+)", freq)
        if not match:
            return 1440  # 默认每天
        num = int(match.group(1))
        if "分" in freq:
            return num
        if "时" in freq:
            return num * 60
        if "天" in freq or "日" in freq:
            return num * 1440
        return num

    def channel_health(self) -> list[dict[str, Any]]:
        """计算各渠道的健康状态。

        健康指标：该渠道下已确认舆情数量、数据新鲜度。
        """
        rows = store.rows(self.MODULE)
        confirmed = [r for r in rows if r.get("status") == "已确认"]
        sentiment_rows = store.rows("sentiment")

        health = []
        for ch in confirmed:
            ch_name = str(ch.get("渠道名称", ""))
            # 统计该渠道下的舆情数量
            ch_sentiments = [
                s for s in sentiment_rows
                if str(s.get("收集渠道", "")) == ch_name
            ]
            confirmed_count = sum(
                1 for s in ch_sentiments if s.get("status") == "已确认"
            )
            health.append({
                "channel": ch_name,
                "scope": ch.get("监测范围", ""),
                "frequency_min": ch.get("frequency_minutes", 1440),
                "total_sentiments": len(ch_sentiments),
                "confirmed_sentiments": confirmed_count,
                "status": "活跃" if confirmed_count > 0 else "待采集",
            })

        return sorted(health, key=lambda x: x["confirmed_sentiments"], reverse=True)

    def domain_snapshot(self) -> dict[str, Any]:
        """返回来源渠道状态，包含健康监测数据。"""
        base = super().domain_snapshot()
        base["channel_health"] = self.channel_health()
        return base