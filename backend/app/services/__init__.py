"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.sentiment import SentimentService
from app.services.tag_dict import TagDictService
from app.services.classify_rule import ClassifyRuleService
from app.services.label_sample import LabelSampleService
from app.services.predict_log import PredictLogService
from app.services.human_review import HumanReviewService
from app.services.source_channel import SourceChannelService
from app.services.trend_view import TrendViewService
from app.services.classify_batch import ClassifyBatchService
from app.services.alert_config import AlertConfigService
from app.services.report_brief import ReportBriefService
from app.services.sensitive_db import SensitiveDbService
from app.services.handle_log import HandleLogService
from app.services.tag_relation import TagRelationService
from app.services.classify_stat import ClassifyStatService
from app.services.rule_version import RuleVersionService
from app.services.perm_set import PermSetService
from app.services.ss_op_log import SsOpLogService

SERVICES: dict[str, BaseModuleService] = {
    "sentiment": SentimentService(),
    "tag_dict": TagDictService(),
    "classify_rule": ClassifyRuleService(),
    "label_sample": LabelSampleService(),
    "predict_log": PredictLogService(),
    "human_review": HumanReviewService(),
    "source_channel": SourceChannelService(),
    "trend_view": TrendViewService(),
    "classify_batch": ClassifyBatchService(),
    "alert_config": AlertConfigService(),
    "report_brief": ReportBriefService(),
    "sensitive_db": SensitiveDbService(),
    "handle_log": HandleLogService(),
    "tag_relation": TagRelationService(),
    "classify_stat": ClassifyStatService(),
    "rule_version": RuleVersionService(),
    "perm_set": PermSetService(),
    "ss_op_log": SsOpLogService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
