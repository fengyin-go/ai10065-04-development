"""AI 舆情标签分类核心引擎。

提供 TF-IDF 特征提取、多标签分类预测、置信度计算、
低置信度复核队列管理和标注样本增量训练。

算法设计：
  - 中文采用 bi-gram 分词，英文采用单词 token
  - TF-IDF 向量化后余弦相似度排序
  - 置信度由 top1 得分和 top1-top2 差值联合判定
  - 低置信度条目自动进入人工复核队列
  - 复核后的样本作为增量训练数据，更新特征权重
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import closing
from math import log, sqrt
import os
import re
from pathlib import Path
from typing import Any

import sqlite3


def tokenize(text: str) -> Counter[str]:
    """中文 bi-gram + 英文单词分词。

    中文按连续汉字提取 bi-gram，英文按词 token 化，
    同时保留单字以捕获稀有特征。
    """
    chunks = re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", text.lower())
    tokens: Counter[str] = Counter()
    for chunk in chunks:
        if chunk.isascii():
            tokens[chunk] += 1
        elif len(chunk) == 1:
            tokens[chunk] += 1
        else:
            # bi-gram 滑动窗口
            for i in range(len(chunk) - 1):
                tokens[chunk[i : i + 2]] += 1
            # 同时保留单字，权重减半
            for ch in chunk:
                tokens[ch] += 0.5
    return tokens


def compute_tfidf(
    doc_tokens: Counter[str],
    corpus_tokens: list[Counter[str]],
) -> dict[str, float]:
    """对单个文档计算 TF-IDF 向量。

    TF 采用 log 平滑，IDF 采用标准公式。
    """
    n_docs = len(corpus_tokens)
    if n_docs == 0:
        return {}
    df: Counter[str] = Counter()
    for ct in corpus_tokens:
        for term in ct:
            df[term] += 1
    vector: dict[str, float] = {}
    for term, tf in doc_tokens.items():
        tf_log = 1 + log(tf) if tf > 0 else 0
        doc_freq = df.get(term, 0)
        idf = log((1 + n_docs) / (1 + doc_freq)) + 1
        vector[term] = tf_log * idf
    return vector


def cosine_similarity(a: dict[str, float], b: dict[str, float]) -> float:
    """计算两个 TF-IDF 向量的余弦相似度。"""
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    norm_a = sqrt(sum(v * v for v in a.values()))
    norm_b = sqrt(sum(v * v for v in b.values()))
    denom = norm_a * norm_b
    return dot / denom if denom > 0 else 0.0


class SentimentClassifier:
    """舆情多标签分类器。

    使用 TF-IDF + k-NN（最近邻样本比较）实现多标签分类。
    支持低置信度转人工复核，复核后样本自动加入训练集。
    """

    # 置信度阈值
    HIGH_CONFIDENCE = 0.22  # top1 得分 >= 此值
    MARGIN_MIN = 0.06  # top1 - top2 >= 此值

    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or os.environ.get(
            "SENTIMENT_DB", "runtime/sentiment_engine.sqlite3"
        )
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        path = Path(self.db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(str(path), timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def _init_db(self) -> None:
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS samples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL UNIQUE,
                    label TEXT NOT NULL,
                    weight REAL DEFAULT 1.0,
                    source TEXT DEFAULT 'seed',
                    created_at TEXT DEFAULT (datetime('now'))
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS predictions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    predicted_label TEXT,
                    confidence REAL,
                    runner_up_label TEXT,
                    runner_up_score REAL,
                    top_labels TEXT,
                    is_low_confidence INTEGER DEFAULT 0,
                    reviewed_label TEXT,
                    reviewer TEXT,
                    reviewed_at TEXT,
                    created_at TEXT DEFAULT (datetime('now'))
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS review_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    prediction_id INTEGER NOT NULL UNIQUE,
                    text TEXT NOT NULL,
                    suggested_label TEXT,
                    confidence REAL,
                    priority INTEGER DEFAULT 0,
                    status TEXT DEFAULT 'pending',
                    assigned_to TEXT,
                    created_at TEXT DEFAULT (datetime('now')),
                    FOREIGN KEY (prediction_id) REFERENCES predictions(id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_samples_label ON samples(label)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_predictions_confidence
                ON predictions(confidence)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_review_queue_status
                ON review_queue(status)
            """)

    def seed_samples(self, samples: dict[str, list[str]]) -> int:
        """导入种子标注样本。"""
        count = 0
        with closing(self._connect()) as db, db:
            for label, texts in samples.items():
                for text in texts:
                    try:
                        db.execute(
                            "INSERT INTO samples(text, label, source) VALUES (?,?,?)",
                            (text, label, "seed"),
                        )
                        count += 1
                    except sqlite3.IntegrityError:
                        pass
        return count

    def get_samples(self) -> dict[str, list[str]]:
        """获取所有训练样本，按标签分组。"""
        grouped: dict[str, list[str]] = defaultdict(list)
        with closing(self._connect()) as db:
            for row in db.execute(
                "SELECT label, text FROM samples ORDER BY weight DESC, id"
            ):
                grouped[row["label"]].append(row["text"])
        return dict(grouped)

    def predict(self, text: str, top_k: int = 3) -> dict[str, Any]:
        """对舆情文本进行标签分类预测。

        返回 top_k 个候选标签、置信度分数、是否需要人工复核。
        低置信度条目自动加入复核队列。
        """
        text = text.strip()
        if len(text) < 2:
            raise ValueError("文本长度不足，至少需要2个字符")

        samples = self.get_samples()
        if not samples:
            return {
                "text": text,
                "predicted_label": None,
                "confidence": 0.0,
                "top_labels": [],
                "is_low_confidence": True,
                "needs_review": True,
                "message": "尚无训练样本，需要人工标注",
            }

        # 构建语料库 TF-IDF
        all_docs: list[tuple[str, str, Counter[str]]] = []
        for label, texts in samples.items():
            for sample_text in texts:
                all_docs.append((label, sample_text, tokenize(sample_text)))

        all_tokens = [d[2] for d in all_docs]
        query_vec = compute_tfidf(tokenize(text), all_tokens)

        # 计算与每个样本的相似度，取每个标签的最高分
        label_scores: dict[str, tuple[float, str]] = {}
        for label, sample_text, doc_tokens in all_docs:
            doc_vec = compute_tfidf(doc_tokens, all_tokens)
            sim = cosine_similarity(query_vec, doc_vec)
            if label not in label_scores or sim > label_scores[label][0]:
                label_scores[label] = (sim, sample_text)

        # 排序
        ranked = sorted(
            label_scores.items(), key=lambda x: x[1][0], reverse=True
        )

        top1_label, (top1_score, top1_sample) = ranked[0] if ranked else ("", (0.0, ""))
        top2_score = ranked[1][1][0] if len(ranked) > 1 else 0.0

        is_low = not (
            top1_score >= self.HIGH_CONFIDENCE
            and top1_score - top2_score >= self.MARGIN_MIN
        )

        top_labels = [
            {"label": l, "score": round(s, 4), "sample": sp}
            for l, (s, sp) in ranked[:top_k]
        ]

        result = {
            "text": text,
            "predicted_label": top1_label,
            "confidence": round(top1_score, 4),
            "runner_up_label": ranked[1][0] if len(ranked) > 1 else "",
            "runner_up_score": round(top2_score, 4),
            "top_labels": top_labels,
            "is_low_confidence": is_low,
            "needs_review": is_low,
            "best_sample": top1_sample,
        }

        # 持久化预测记录
        with closing(self._connect()) as db, db:
            import json
            cursor = db.execute(
                """INSERT INTO predictions
                   (text, predicted_label, confidence, runner_up_label,
                    runner_up_score, top_labels, is_low_confidence)
                   VALUES (?,?,?,?,?,?,?)""",
                (
                    text,
                    top1_label,
                    top1_score,
                    ranked[1][0] if len(ranked) > 1 else "",
                    top2_score,
                    json.dumps(top_labels, ensure_ascii=False),
                    int(is_low),
                ),
            )
            pred_id = cursor.lastrowid
            result["prediction_id"] = pred_id

            # 低置信度自动入复核队列
            if is_low:
                priority = int((self.HIGH_CONFIDENCE - top1_score) * 100)
                db.execute(
                    """INSERT OR IGNORE INTO review_queue
                       (prediction_id, text, suggested_label, confidence, priority)
                       VALUES (?,?,?,?,?)""",
                    (pred_id, text, top1_label, top1_score, priority),
                )

        return result

    def get_review_queue(
        self, status: str = "pending", limit: int = 50
    ) -> list[dict[str, Any]]:
        """获取人工复核队列。"""
        with closing(self._connect()) as db:
            rows = db.execute(
                """SELECT * FROM review_queue WHERE status=?
                   ORDER BY priority DESC, created_at ASC LIMIT ?""",
                (status, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def submit_review(
        self, prediction_id: int, label: str, reviewer: str = ""
    ) -> dict[str, Any]:
        """提交人工复核结果，同时更新训练样本。"""
        with closing(self._connect()) as db, db:
            row = db.execute(
                "SELECT * FROM predictions WHERE id=?",
                (prediction_id,),
            ).fetchone()
            if not row:
                return {"ok": False, "message": f"预测记录 {prediction_id} 不存在"}

            db.execute(
                """UPDATE predictions
                   SET reviewed_label=?, reviewer=?, reviewed_at=datetime('now')
                   WHERE id=?""",
                (label, reviewer, prediction_id),
            )
            db.execute(
                "UPDATE review_queue SET status='reviewed' WHERE prediction_id=?",
                (prediction_id,),
            )

            # 将复核确认的样本加入训练集
            text = row["text"]
            try:
                db.execute(
                    "INSERT INTO samples(text, label, source, weight) VALUES (?,?,?,?)",
                    (text, label, "review", 1.5),  # 复核样本权重更高
                )
            except sqlite3.IntegrityError:
                # 已存在则提高权重
                db.execute(
                    "UPDATE samples SET weight=weight+0.5 WHERE text=? AND label=?",
                    (text, label),
                )

        return {
            "ok": True,
            "message": f"复核已完成，标签「{label}」已加入训练集",
            "prediction_id": prediction_id,
            "reviewed_label": label,
        }

    def incremental_train(
        self, new_samples: list[dict[str, str]]
    ) -> dict[str, Any]:
        """增量训练：添加新的标注样本到训练集。

        模拟朴素贝叶斯权重更新：已存在样本增加权重，
        新样本以默认权重加入。
        """
        added = 0
        updated = 0
        with closing(self._connect()) as db, db:
            for item in new_samples:
                text = item.get("text", "").strip()
                label = item.get("label", "").strip()
                if not text or not label:
                    continue
                try:
                    db.execute(
                        "INSERT INTO samples(text, label, source, weight) VALUES (?,?,?,?)",
                        (text, label, "train", 1.0),
                    )
                    added += 1
                except sqlite3.IntegrityError:
                    db.execute(
                        "UPDATE samples SET weight=weight+0.3 WHERE text=?",
                        (text,),
                    )
                    updated += 1

        return {
            "ok": True,
            "message": f"增量训练完成：新增 {added} 条，更新权重 {updated} 条",
            "added": added,
            "updated": updated,
            "total_samples": self.total_samples(),
        }

    def total_samples(self) -> int:
        """训练样本总数。"""
        with closing(self._connect()) as db:
            row = db.execute("SELECT COUNT(*) as cnt FROM samples").fetchone()
            return row["cnt"] if row else 0

    def samples_by_label(self) -> dict[str, int]:
        """各标签的样本数量分布。"""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT label, COUNT(*) as cnt FROM samples GROUP BY label ORDER BY cnt DESC"
            ).fetchall()
        return {r["label"]: r["cnt"] for r in rows}

    def prediction_stats(self) -> dict[str, Any]:
        """预测统计：准确率、各标签分布、低置信度比例。"""
        with closing(self._connect()) as db:
            total = db.execute(
                "SELECT COUNT(*) as cnt FROM predictions"
            ).fetchone()["cnt"]
            reviewed = db.execute(
                "SELECT COUNT(*) as cnt FROM predictions WHERE reviewed_label IS NOT NULL"
            ).fetchone()["cnt"]
            correct = 0
            if reviewed > 0:
                correct = db.execute(
                    """SELECT COUNT(*) as cnt FROM predictions
                       WHERE reviewed_label IS NOT NULL
                       AND predicted_label = reviewed_label"""
                ).fetchone()["cnt"]
            low_conf = db.execute(
                "SELECT COUNT(*) as cnt FROM predictions WHERE is_low_confidence=1"
            ).fetchone()["cnt"]
            queue_pending = db.execute(
                "SELECT COUNT(*) as cnt FROM review_queue WHERE status='pending'"
            ).fetchone()["cnt"]

        return {
            "total_predictions": total,
            "reviewed_count": reviewed,
            "correct_count": correct,
            "accuracy": round(correct / reviewed, 4) if reviewed > 0 else 0.0,
            "low_confidence_count": low_conf,
            "low_confidence_ratio": round(low_conf / total, 4) if total > 0 else 0.0,
            "review_queue_pending": queue_pending,
        }

    def get_label_distribution(self, days: int = 30) -> list[dict[str, Any]]:
        """获取最近 N 天预测标签分布。"""
        with closing(self._connect()) as db:
            rows = db.execute(
                """SELECT predicted_label as label, COUNT(*) as cnt
                   FROM predictions
                   WHERE created_at >= datetime('now', ?)
                   GROUP BY predicted_label
                   ORDER BY cnt DESC""",
                (f"-{days} days",),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_trend_data(self, label: str, days: int = 14) -> list[dict[str, Any]]:
        """获取特定标签的趋势数据（按天统计）。"""
        with closing(self._connect()) as db:
            rows = db.execute(
                """SELECT date(created_at) as day, COUNT(*) as cnt
                   FROM predictions
                   WHERE predicted_label=? AND created_at >= datetime('now', ?)
                   GROUP BY day ORDER BY day""",
                (label, f"-{days} days"),
            ).fetchall()
        return [dict(r) for r in rows]


# 内置种子样本：模拟真实舆情场景的分类体系
BUILTIN_SAMPLES: dict[str, list[str]] = {
    "产品投诉": [
        "产品质量太差了，用了三天就坏了，客服也不处理",
        "买的商品和描述完全不符，申请退款一直拖着不给退",
        "产品包装破损严重，里面的东西都碎了，快递太暴力",
        "售后服务太慢，等了半个月都没人联系我处理问题",
    ],
    "服务体验": [
        "客服态度特别好，耐心解答了我的所有问题，给个好评",
        "线上预约很方便，到店不用排队就直接办理了",
        "App 操作流畅，功能齐全，比之前的旧版好用多了",
        "门店环境不错，工作人员服务周到，体验很好",
    ],
    "价格争议": [
        "双十一买的比平时还贵，感觉被割韭菜了",
        "同样的产品比隔壁平台贵了30%，价格虚高",
        "会员价和非会员价差太多，老用户反而享受不到优惠",
        "运费比商品还贵，感觉不合理，希望能调整配送政策",
    ],
    "安全隐患": [
        "使用过程中闻到烧焦味，赶紧拔了电源，不敢再用了",
        "App 未经授权读取了我的通讯录，存在隐私泄露风险",
        "产品说明书缺少安全警告标志，存在使用风险",
        "发现账号被异地登录，怀疑密码已经泄露",
    ],
    "功能建议": [
        "希望增加夜间模式，晚上使用不会太刺眼",
        "建议支持多账号切换，方便家庭用户共用设备",
        "能否增加语音搜索功能，开车时使用更方便",
        "希望能导出数据为 Excel 格式，方便做分析",
    ],
    "品牌舆论": [
        "这个品牌最近口碑下滑严重，社交媒体上负面消息很多",
        "竞品推出了同类产品，价格更低配置更高",
        "公司发布了新的社会责任报告，公众反响不错",
        "行业内传出该品牌即将被收购的消息，股价波动明显",
    ],
    "政策影响": [
        "新的数据安全法规出台后，平台需要调整隐私政策",
        "税收政策变化导致进口商品成本上升了15%",
        "环保新规要求包装材料必须可降解，生产成本会增加",
        "监管机构加强了对在线内容审核的要求",
    ],
    "技术问题": [
        "更新到最新版本后频繁闪退，根本无法正常使用",
        "上传视频一直转码失败，试了好几次都不行",
        "支付页面卡住了，扣了款但订单状态没有更新",
        "登录时一直提示网络错误，检查后网络是正常的",
    ],
}


def create_classifier(db_path: str | None = None) -> SentimentClassifier:
    """工厂函数：创建分类器并导入内置种子样本。"""
    clf = SentimentClassifier(db_path)
    clf.seed_samples(BUILTIN_SAMPLES)
    return clf