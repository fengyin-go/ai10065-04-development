"""AI 舆情标签分类台 后端服务入口。

启动：uvicorn app.main:app --host 127.0.0.1 --port 8000
健康检查：GET /api/health
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.triage_feature import router as feature_router
from app.config import settings
from app.routers import ROUTERS
from app.routers.ai_analysis import router as ai_router
from app.store import store

app = FastAPI(title="AI 舆情标签分类台", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
def health() -> dict[str, object]:
    """健康检查：确认服务已经监听、示例数据已经就绪。"""
    from app.sentiment_engine import create_classifier
    clf = create_classifier()
    return {
        "ok": True,
        "app": settings.app_name,
        "modules": len(store.module_names()),
        "ai_samples": clf.total_samples(),
        "ai_labels": len(clf.samples_by_label()),
    }


@app.get("/api/overview")
def overview() -> dict[str, object]:
    """运营概览：把各业务模块的待处理量汇总成看板卡片。"""
    base = store.overview()
    from app.sentiment_engine import create_classifier
    clf = create_classifier()
    ai_stats = clf.prediction_stats()
    base["ai"] = {
        "total_predictions": ai_stats["total_predictions"],
        "accuracy": ai_stats["accuracy"],
        "review_queue_pending": ai_stats["review_queue_pending"],
        "total_samples": clf.total_samples(),
    }
    return base


# 资源路由含 /api/{module}，必须放在 health / overview 之后注册，
# 否则固定路径会被动态路径抢先匹配。
app.include_router(ai_router)
app.include_router(feature_router)
for module in ROUTERS:
    app.include_router(module.router)
