"""舆情趋势检测器：时间序列分析与异常检测。

基于预测记录的时间序列数据进行趋势分析，
支持移动平均、环比变化率和异常波动检测。
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from math import sqrt
from typing import Any

from app.store import store


class TrendDetector:
    """时间序列趋势检测器。

    从预测记录中提取标签频率时间序列，
    计算移动平均、环比变化和异常检测阈值。
    """

    # 趋势检测阈值
    SPIKE_THRESHOLD = 2.5  # 异常峰值超过均值+2.5*标准差
    SURGE_RATE = 0.5  # 环比增长超过50%为激增
    DECLINE_RATE = -0.3  # 环比下降超过30%为锐减

    def __init__(self):
        self._series_cache: dict[str, list[tuple[str, int]]] = {}

    def build_series(
        self, days: int = 30
    ) -> dict[str, list[tuple[str, int]]]:
        """从预测记录构建各标签的时间序列。

        返回 {label: [(date, count), ...]} 按日期排序。
        """
        predict_rows = store.rows("predict_log")
        confirmed = [r for r in predict_rows if r.get("status") == "已确认"]

        # 按标签和日期聚合
        daily: dict[str, dict[str, int]] = defaultdict(
            lambda: defaultdict(int)
        )
        for row in confirmed:
            label = str(row.get("预测标签", ""))
            if not label:
                continue
            # 从登记编号中提取日期或使用默认日期
            date_str = str(row.get("生效版本", "")) or "2026-09-01"
            daily[label][date_str] += 1

        # 转换为排序列表
        series: dict[str, list[tuple[str, int]]] = {}
        for label, date_counts in daily.items():
            sorted_dates = sorted(date_counts.keys())
            series[label] = [
                (d, date_counts[d]) for d in sorted_dates
            ]

        self._series_cache = series
        return series

    def moving_average(
        self, series: list[int], window: int = 3
    ) -> list[float]:
        """计算移动平均线。

        window=3 表示以当前点及前2点的平均值。
        """
        if len(series) < window:
            return [float(v) for v in series]
        result: list[float] = []
        for i in range(len(series)):
            start = max(0, i - window + 1)
            avg = sum(series[start : i + 1]) / (i - start + 1)
            result.append(round(avg, 2))
        return result

    def change_rate(self, series: list[int]) -> list[float]:
        """计算环比变化率。

        每一点相对于前一点的变化百分比。
        """
        if len(series) < 2:
            return [0.0] * len(series)
        result = [0.0]
        for i in range(1, len(series)):
            if series[i - 1] == 0:
                rate = 1.0 if series[i] > 0 else 0.0
            else:
                rate = (series[i] - series[i - 1]) / series[i - 1]
            result.append(round(rate, 4))
        return result

    def detect_spikes(
        self, series: list[int]
    ) -> list[dict[str, Any]]:
        """检测异常峰值。

        使用 Z-score 方法：超过均值+2.5*标准差视为异常。
        """
        if len(series) < 5:
            return []

        n = len(series)
        mean = sum(series) / n
        variance = sum((v - mean) ** 2 for v in series) / n
        std = sqrt(variance) if variance > 0 else 1.0

        spikes = []
        for i, val in enumerate(series):
            z_score = (val - mean) / std
            if z_score > self.SPIKE_THRESHOLD:
                spikes.append({
                    "index": i,
                    "value": val,
                    "z_score": round(z_score, 2),
                    "threshold": round(mean + self.SPIKE_THRESHOLD * std, 1),
                })
        return spikes

    def analyze_trend(self, label: str) -> dict[str, Any]:
        """分析单个标签的完整趋势。

        返回：
        - 时间序列数据
        - 移动平均线
        - 环比变化率
        - 异常峰值
        - 趋势方向（上升/下降/平稳/激增/锐减）
        """
        series = self.build_series()
        if label not in series:
            return {
                "label": label,
                "data": [],
                "trend": "无数据",
                "anomalies": [],
            }

        data_points = series[label]
        dates = [d[0] for d in data_points]
        counts = [d[1] for d in data_points]

        ma = self.moving_average(counts, window=3)
        changes = self.change_rate(counts)
        spikes = self.detect_spikes(counts)

        # 趋势方向判定
        if len(counts) >= 3:
            recent_avg = sum(counts[-3:]) / 3
            if len(counts) >= 6:
                earlier_avg = sum(counts[-6:-3]) / 3
            else:
                earlier_avg = sum(counts[:-3]) / max(len(counts) - 3, 1)
            if earlier_avg > 0:
                overall_change = (recent_avg / earlier_avg - 1)
            else:
                overall_change = 1.0 if recent_avg > 0 else 0.0

            if overall_change > self.SURGE_RATE:
                trend = "激增"
            elif overall_change > 0.15:
                trend = "上升"
            elif overall_change < self.DECLINE_RATE:
                trend = "锐减"
            elif overall_change < -0.1:
                trend = "下降"
            else:
                trend = "平稳"
        else:
            trend = "数据不足"

        return {
            "label": label,
            "data": [
                {"date": dates[i], "count": counts[i],
                 "ma3": ma[i], "change": changes[i]}
                for i in range(len(counts))
            ],
            "trend": trend,
            "overall_change": round(
                (counts[-1] / (sum(counts[:-1]) / max(len(counts) - 1, 1)) - 1), 4
            ) if len(counts) >= 2 else 0,
            "anomalies": spikes,
            "last_updated": str(datetime.now()),
        }

    def cross_label_comparison(self) -> list[dict[str, Any]]:
        """跨标签趋势对比。

        按总体增长率排序，找出上升最快和下降最快的标签。
        """
        series = self.build_series()
        comparisons = []
        for label in series:
            counts = [d[1] for d in series[label]]
            if len(counts) >= 2:
                total = sum(counts)
                change = (
                    (counts[-1] - counts[0]) / max(counts[0], 1)
                    if counts[0] > 0 else 1.0
                )
            else:
                total = counts[0] if counts else 0
                change = 0.0
            comparisons.append({
                "label": label,
                "total_count": total,
                "change_rate": round(change, 4),
            })

        comparisons.sort(key=lambda x: x["change_rate"], reverse=True)
        return comparisons

    def generate_alert_events(self) -> list[dict[str, Any]]:
        """从趋势异常中生成预警事件。

        规则：
        - 激增标签发出 'volume_surge' 预警
        - 异常峰值发出 'spike_detected' 预警
        """
        series = self.build_series()
        alerts = []

        for label in series:
            counts = [d[1] for d in series[label]]
            if len(counts) < 3:
                continue

            # 激增检测
            changes = self.change_rate(counts)
            if changes[-1] > self.SURGE_RATE:
                alerts.append({
                    "type": "volume_surge",
                    "label": label,
                    "current_count": counts[-1],
                    "change_rate": changes[-1],
                    "severity": "高" if changes[-1] > 1.0 else "中",
                    "message": f"标签「{label}」数量激增，环比增长{round(changes[-1]*100, 1)}%",
                    "detected_at": str(datetime.now()),
                })

            # 异常峰值检测
            spikes = self.detect_spikes(counts)
            for spike in spikes:
                if spike["index"] == len(counts) - 1:
                    alerts.append({
                        "type": "spike_detected",
                        "label": label,
                        "value": spike["value"],
                        "z_score": spike["z_score"],
                        "severity": "高" if spike["z_score"] > 3.0 else "中",
                        "message": f"标签「{label}」出现异常峰值，Z-score={spike['z_score']}",
                        "detected_at": str(datetime.now()),
                    })

        return alerts


# 单例
trend_detector = TrendDetector()