"""AI 舆情分析 API：预测、复核、训练、趋势。"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.sentiment_engine import SentimentClassifier, create_classifier
from app.store import store

router = APIRouter(prefix="/api/ai", tags=["AI 舆情分析"])

_clf: SentimentClassifier | None = None


def get_classifier() -> SentimentClassifier:
    global _clf
    if _clf is None:
        _clf = create_classifier()
    return _clf


class PredictInput(BaseModel):
    text: str = Field(min_length=2, max_length=2000, description="舆情文本内容")


class ReviewInput(BaseModel):
    label: str = Field(min_length=1, max_length=100, description="复核确认的标签")
    reviewer: str = Field(default="", max_length=50)


class TrainInput(BaseModel):
    samples: list[dict[str, str]] = Field(
        default_factory=list,
        description="增量训练样本，每项包含 text 和 label",
    )


class TagRelationInput(BaseModel):
    parent: str
    child: str
    relation_type: str = "related"


@router.post("/predict")
def predict(item: PredictInput) -> dict[str, Any]:
    """对舆情文本进行标签分类预测。

    返回预测标签、置信度分数、Top-K 候选列表。
    低置信度条目自动进入人工复核队列。
    """
    clf = get_classifier()
    try:
        result = clf.predict(item.text)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return result


@router.get("/review-queue")
def review_queue(status: str = "pending", limit: int = 50) -> dict[str, Any]:
    """获取人工复核队列。"""
    clf = get_classifier()
    items = clf.get_review_queue(status=status, limit=limit)
    return {"status": status, "count": len(items), "items": items}


@router.post("/review/{prediction_id}")
def submit_review(prediction_id: int, item: ReviewInput) -> dict[str, Any]:
    """提交人工复核结果。

    复核后的标签会自动加入训练样本集，提升后续分类精度。
    """
    clf = get_classifier()
    result = clf.submit_review(prediction_id, item.label, item.reviewer)
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("message", "复核失败"))
    return result


@router.post("/train")
def incremental_train(item: TrainInput) -> dict[str, Any]:
    """增量训练：添加新的标注样本到训练集。

    已存在的样本会提高权重，新样本以默认权重加入。
    """
    if not item.samples:
        raise HTTPException(status_code=422, detail="请至少提供一条训练样本")
    clf = get_classifier()
    return clf.incremental_train(item.samples)


@router.get("/stats")
def ai_stats() -> dict[str, Any]:
    """AI 预测统计：准确率、样本分布、低置信度比例。"""
    clf = get_classifier()
    stats = clf.prediction_stats()
    stats["samples_by_label"] = clf.samples_by_label()
    stats["total_samples"] = clf.total_samples()
    return stats


@router.get("/distribution")
def label_distribution(days: int = 30) -> dict[str, Any]:
    """获取标签预测分布。"""
    clf = get_classifier()
    distribution = clf.get_label_distribution(days=days)
    return {"days": days, "distribution": distribution}


@router.get("/trends/{label}")
def label_trend(label: str, days: int = 14) -> dict[str, Any]:
    """获取特定标签的趋势数据。"""
    clf = get_classifier()
    data = clf.get_trend_data(label, days=days)
    # 趋势变化检测
    if len(data) >= 3:
        recent = sum(d["cnt"] for d in data[-3:])
        earlier = sum(d["cnt"] for d in data[:-3]) / max(len(data) - 3, 1)
        change_pct = round((recent / (earlier * 3) - 1) * 100, 1) if earlier > 0 else 0
        trend = "上升" if change_pct > 20 else "下降" if change_pct < -20 else "平稳"
    else:
        change_pct = 0
        trend = "数据不足"
    return {
        "label": label,
        "days": days,
        "data": data,
        "change_percent": change_pct,
        "trend": trend,
    }


@router.get("/graph")
def label_graph() -> dict[str, Any]:
    """构建标签关系图谱。

    基于标签字典数据和分类规则数据，
    推断标签之间的层级关系和关联关系。
    """
    clf = get_classifier()
    samples = clf.samples_by_label()

    # 从 store 读取标签字典和标签关系
    tag_rows = store.rows("tag_dict")
    relation_rows = store.rows("tag_relation")

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []

    # 标签节点
    seen = set()
    for tag in tag_rows:
        name = tag.get("标签名称", "")
        if not name or name in seen:
            continue
        seen.add(name)
        category = tag.get("所属大类", "")
        nodes.append({
            "id": name,
            "label": name,
            "category": category,
            "sample_count": samples.get(name, 0),
            "status": tag.get("status", ""),
        })

    # 从分类规则中提取标签（可能不在字典中）
    for label, count in samples.items():
        if label not in seen:
            nodes.append({
                "id": label,
                "label": label,
                "category": "",
                "sample_count": count,
                "status": "已确认",
            })
            seen.add(label)

    # 标签关系边
    for rel in relation_rows:
        parent = rel.get("父标签", "")
        child = rel.get("子标签", "")
        rtype = rel.get("关系类型", "related")
        if parent and child:
            edges.append({
                "source": parent,
                "target": child,
                "type": rtype,
                "status": rel.get("status", ""),
            })

    return {
        "nodes": nodes,
        "edges": edges,
        "node_count": len(nodes),
        "edge_count": len(edges),
    }


@router.get("/labels")
def list_labels() -> dict[str, Any]:
    """获取所有可用标签列表及样本数。"""
    clf = get_classifier()
    return {
        "labels": clf.samples_by_label(),
        "total_labels": len(clf.samples_by_label()),
        "total_samples": clf.total_samples(),
    }