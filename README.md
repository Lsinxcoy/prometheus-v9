# Prometheus V9

**Self-Evolving AI Agent Memory Platform**

基于 V3-V8pro 全版本经验教训，融合2025-2026最新论文成果，从零构建的生产级自进化AI代理记忆平台。

## 架构

```
┌──────────────────────────────────────┐
│  L5 Services   │ HTTP/CLI/MCP/SDK    │
│  L4 Governance │ Autonomy + Trust    │
│  L3 Safety     │ Breaker + Gate      │
│  L2 Evolution  │ 4层可验证进化引擎    │
│  L1 Memory     │ Store+Vector+Search │
│  L0 Foundation │ Schema + Config     │
└──────────────────────────────────────┘
```

## 与V8pro对比

| 维度 | V8pro | V9 |
|------|-------|-----|
| 文件数 | 120 | 26 |
| 代码行 | 18,120 | ~4,300 |
| 进化层 | 12层(10层空壳) | 4层(全部实现) |
| 向量搜索 | hash伪向量 | sentence-transformers真嵌入 |
| 测试 | 3/10 | 63/63通过 |
| 断路器 | 全局单实例 | Per-Tool/Per-Provider隔离 |
| 遗忘曲线 | 简单Weibull | Weibull + Cognitive Sleep Cycle |
| CORAL | 随机策略 | UCB1 Bandit策略 |

## 论文支撑

| 组件 | 论文来源 |
|------|---------|
| Weibull + Sleep Cycle | maenifold: Decay in AI Memory Systems |
| RRF三路融合 | TREC 2025 RAG Track (UTokyo-HitU, 第1名) |
| Playbook演化 | ACE: Agentic Context Engineering (SambaNova/Stanford) |
| Per-Tool断路器 | AppScale 2026: Agent-Level Circuit Breaker |
| 置信度加权 | CISC: Confidence Improves Self-Consistency (arXiv:2502.06233) |
| 去中心化记忆 | DecentMem (arXiv:2605.22721) |

## 快速开始

```bash
pip install -e ".[dev]"
prometheus init
prometheus add "Python is a programming language" --type fact --importance 0.8
prometheus search "Python"
prometheus stats
prometheus serve
```

## API端点 (20个)

| 类别 | 端点 |
|------|------|
| Memory | POST /nodes, GET /nodes/{id}, DELETE /nodes/{id}, POST /search |
| Evolution | POST /evolution/init, POST /evolution/step, GET /evolution/status |
| Safety | POST /safety/check, POST /safety/validate-plan, GET /safety/breakers |
| Governance | POST /governance/autonomy, GET /governance/autonomy, POST /governance/initiative |
| System | GET /health, GET /stats, POST /coral/beat |

## 核心模块

- **schema.py** — 15种NodeType + 13种EdgeType + 5层MemoryLayer + WeibullParams + 动态类型注册表
- **store.py** — SQLite WAL + FTS5全文搜索 + ACID事务 + 版本控制 + 时态查询
- **vector.py** — sentence-transformers嵌入 + numpy余弦搜索 + LRU缓存
- **graph.py** — NetworkX知识图谱 + Louvain社区检测 + Hallway跨域桥接 + PageRank
- **search.py** — RRF三路融合(FTS+Vector+Graph) + MMR多样性后处理
- **weibull.py** — Weibull遗忘曲线 + Cognitive Sleep Cycle(整合→衰减→合成)
- **engine.py** — 4层进化引擎(L0 Thompson Sampling + L1 AST变异 + L2 Playbook演化 + L3 架构健康)
- **fitness.py** — 三阶段评估(Static + Dynamic + LLM Judge)
- **coral.py** — CORAL心跳(Reflect → Consolidate → Redirect) + UCB1策略
- **circuit_breaker.py** — Per-Tool/Per-Provider隔离 + 延迟/成本/失败三重触发
- **confidence_gate.py** — PROCEED/ASK/DEFER三门 + ImprovementCard追踪
- **rules.py** — ForbiddenOps + PlanValidator + SafeHarbor
- **autonomy.py** — L0-L4五级自治 + 频率限制 + 关键操作保护
- **trust.py** — PENDING→HIGH_SIGNAL→VERIFIED三级信任 + stale降级
- **initiative.py** — L0-L6七层自发性 + 每步安全验证

## 测试

```bash
pytest tests/ -v
# 63/63 passed
```

## 许可

MIT
