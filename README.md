# AI 舆情标签分类台

AI 自动识别舆情文本主题并打标，支持低置信度转人工复核与标签关系分析。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 舆情登记 | `sentiment` | 舆情登记 | 舆情原文、收集渠道、收到日期 |
| 标签字典 | `tag_dict` | 标签字典 | 标签名称、判定说明、所属大类 |
| 分类规则 | `classify_rule` | 分类规则 | 规则名称、适用标签、生效日期 |
| 标注样本 | `label_sample` | 标注样本 | 样本文本、正确标签、标注人员 |
| 预测记录 | `predict_log` | 预测记录 | 原文编号、预测标签、置信分数 |
| 复核记录 | `human_review` | 复核记录 | 预测编号、纠正标签、复核人员 |
| 来源渠道 | `source_channel` | 来源渠道 | 渠道名称、监测范围、采集频率 |
| 趋势分析 | `trend_view` | 趋势分析 | 分析周期、标签分布、变化方向 |
| 分类批次 | `classify_batch` | 分类批次 | 批次编号、进入日期、数据范围 |
| 预警规则 | `alert_config` | 预警规则 | 规则名称、触发标签、通知方式 |
| 报告摘要 | `report_brief` | 报告摘要 | 报告周期、摘要内容、编制人员 |
| 敏感词库 | `sensitive_db` | 敏感词库 | 敏感词、风险级别、添加日期 |
| 处置记录 | `handle_log` | 处置记录 | 舆情编号、处置方式、处置人员 |
| 标签关系 | `tag_relation` | 标签关系 | 父标签、子标签、关系类型 |
| 分类统计 | `classify_stat` | 分类统计 | 统计周期、各标签数、准确率 |
| 规则版本 | `rule_version` | 规则版本 | 版本编号、生效日期、变更说明 |
| 访问控制 | `perm_set` | 访问控制 | 角色名称、模块范围、数据边界 |
| 操作日志 | `ss_op_log` | 操作日志 | 操作用户、操作模块、操作时间 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 工作台使用

分类器在本机用带标签的反馈样本构建 TF-IDF 向量，按余弦相似度寻找邻近样本。样本不足或类别分数接近时转人工复核，复核记录会进入后续预测。无需模型密钥。
