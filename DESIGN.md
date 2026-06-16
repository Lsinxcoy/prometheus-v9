# Prometheus V9 — 设计方案

> 基于 V3-V8pro 全版本经验教训 + 7方向最新论文/开源项目调研

---

## 一、V1-V8 核心教训

| 教训 | 来源 | V9对策 |
|------|------|--------|
| 12层进化10层空壳 | V3-V6 | 只实现4层进化，每层必须可运行 |
| 伪向量hash_embed | V8pro | 必须用sentence-transformers真嵌入 |
| FTS5 rowid与nodes不同步 | V8pro store.py | 统一用node_id hex做FTS关联 |
| 静默吞异常 | 全版本 | 禁止bare except，必须有logger |
| Genome重复定义 | V4/V7 | 单一数据源，零重复定义 |
| 测试倒退 | V8 | 测试与代码同步编写，覆盖率≥60% |
| MBTI推断荒谬 | V8pro persona.py | 砍掉，用真实行为特征 |
| 配置循环论证 | V8pro L3Config | 砍掉，配置由外部指定 |
| 无async | V8pro | IO路径全async |
| 冗余re-export | V8pro __init__.py | 禁止，直接import |

## 二、V9架构 — 6层（非9层）

```
┌──────────────────────────────────────┐
│  L5 Services   │ HTTP/CLI/MCP/SDK    │  ← 对外接口
│  L4 Governance │ Autonomy + Trust    │  ← 行为治理
│  L3 Safety     │ Breaker + Gate      │  ← 安全防线
│  L2 Evolution  │ 4层可验证进化引擎    │  ← 自我进化
│  L1 Memory     │ Store+Vector+Search │  ← 记忆核心
│  L0 Foundation │ Schema + Config     │  ← 基础设施
└──────────────────────────────────────┘
```

**为什么6层而非9层？**
- V8pro的9层中L0(Comm)/L2(Organs)/L6(Monitor)/L7(Governance)职责模糊
- 6层每层有清晰边界，层间依赖单向
- 不再单独设Communication层——Memory Bus内嵌于L1
- 不再单独设Organs层——进化管道内嵌于L2
- Monitor合并到Safety（异常即安全问题）

## 三、模块清单（每个模块必须有完整实现）

### L0 Foundation (2文件)

| 文件 | 行数估计 | 核心内容 |
|------|---------|---------|
| `schema.py` | ~300 | Node/Edge/WeibullParams/Provenance/ActionHook/NodeType/EdgeType/TrustLevel/Veracity |
| `config.py` | ~150 | PrometheusConfig dataclass + YAML加载 + ENV覆盖 + 热重载 |

### L1 Memory (5文件)

| 文件 | 行数估计 | 核心内容 |
|------|---------|---------|
| `store.py` | ~350 | SQLite WAL+FTS5+ACID事务+版本控制+时态查询 |
| `vector.py` | ~200 | sentence-transformers嵌入+numpy余弦搜索+缓存 |
| `graph.py` | ~200 | NetworkX图+社区检测+最短路径+Hallway |
| `search.py` | ~250 | RRF三路融合(FTS+Vector+Graph)+MMR多样性+时态过滤 |
| `weibull.py` | ~120 | Weibull遗忘曲线+recall reinforcement+半衰期估算+Cognitive Sleep Cycle |

### L2 Evolution (4文件，4层而非12层)

| 文件 | 行数估计 | 核心内容 |
|------|---------|---------|
| `engine.py` | ~300 | 4层顺序执行+停滞检测+CORAL心跳 |
| `fitness.py` | ~150 | 三阶段评估(Static+Dynamic+LLM Judge) |
| `mutators.py` | ~250 | L0超参ThompsonSampling + L1代码AST变异 + L2 Playbook演化 + L3架构健康 |
| `coral.py` | ~120 | Reflect→Consolidate→Redirect三心跳 |

### L3 Safety (3文件)

| 文件 | 行数估计 | 核心内容 |
|------|---------|---------|
| `circuit_breaker.py` | ~80 | Closed→Open→Half_Open + Per-Tool/Per-Provider隔离 |
| `confidence_gate.py` | ~100 | PROCEED/ASK/DEFER + ImprovementCard |
| `rules.py` | ~100 | ForbiddenOps + PlanValidator + SafeHarbor |

### L4 Governance (3文件)

| 文件 | 行数估计 | 核心内容 |
|------|---------|---------|
| `autonomy.py` | ~120 | 5级自治(L0-L4) + 频率限制 + 时间窗口 + 回调 |
| `trust.py` | ~80 | PENDING→HIGH_SIGNAL→VERIFIED三级信任 + stale降级 |
| `initiative.py` | ~150 | 7层自发性主动 + 每步安全验证 + 审计日志 |

### L5 Services (3文件)

| 文件 | 行数估计 | 核心内容 |
|------|---------|---------|
| `http.py` | ~200 | FastAPI 20端点 + API Key认证 + CORS |
| `cli.py` | ~150 | Typer 11命令 + Rich输出 |
| `mcp.py` | ~100 | FastMCP 8工具 |

### Tests (1文件)

| 文件 | 行数估计 | 核心内容 |
|------|---------|---------|
| `tests/test_prometheus.py` | ~600 | 全模块集成测试 + 单元测试，每个测试都真实运行 |

### 配置与部署

| 文件 | 内容 |
|------|------|
| `pyproject.toml` | 依赖+脚本+ruff+pytest配置 |
| `Dockerfile` | python:3.11-slim |
| `.github/workflows/ci.yml` | lint+test+typecheck |
| `config/prometheus.yaml` | 默认配置 |
| `README.md` | 架构+快速开始+API文档 |

## 四、关键技术选型

| 组件 | V8pro做法 | V9做法 | 依据 |
|------|----------|--------|------|
| 向量搜索 | hash_embed伪向量 | sentence-transformers all-MiniLM-L6-v2 | 已缓存在~/.cache/huggingface/ |
| 遗忘曲线 | 简单Weibull | Weibull + Cognitive Sleep Cycle | maenifold报告 |
| 进化引擎 | 12层10层空壳 | 4层全实现 | ACE Playbook演化 |
| 搜索融合 | RRF+MMR+伪向量 | RRF三路(FTS+真向量+Graph)+MMR | TREC 2025冠军方案 |
| 断路器 | 全局单实例 | Per-Tool/Per-Provider隔离 | AppScale 2026 |
| 配置 | 16子配置 | 8子配置（砍掉冗余） | Simplicity First |
| 置信度门 | 基础PROCEED/ASK/DEFER | +置信度加权 | CISC论文 |
| async | 仅1处 | IO路径全async | 生产必须 |

## 五、4层进化引擎详解

### L0: HyperParams — Thompson Sampling优化超参
- 对mutation_rate, crossover_rate, elite_ratio各维护Beta(α,β)分布
- 每代采样→应用→根据fitness_delta更新α/β
- **可验证**：运行100代，验证最优参数收敛到理论最优区间

### L1: CodeEvolution — AST变异 + LLM精炼
- 5种AST变异（常量/算子/条件/变量/表达式）+ LLM rewrite
- SHA256指纹追踪变化
- **可验证**：给定初始代码，验证变异后代可通过语法检查

### L2: PlaybookEvolution — ACE模式增量演化
- Generator→Reflector→Curator三角色
- 规则增量演化（非全量重写）
- **可验证**：给定初始规则集，验证演化后规则通过验证门

### L3: ArchitectureHealth — 代码架构健康监控
- 复杂度/模块化/可测试性/依赖度四维指标
- 超阈值触发修复建议
- **可验证**：给定代码，验证健康评分输出合理

## 六、Cognitive Sleep Cycle

替代V8pro的简单DreamCycle，实现maenifold提出的认知睡眠三阶段：

```
Integrate → Decay → Synthesize
  │           │         │
  ▼           ▼         ▼
合并新记忆   Weibull衰减  语义合并+提升层级
到工作层     排序降权     working→episodic→semantic
```

- 每6小时自动触发（可配置）
- Integrate：将待处理记忆写入工作层
- Decay：Weibull计算retention，低于阈值的降权（不删除）
- Synthesize：语义相似记忆合并，高价值记忆提升层级

## 七、文件总计

| 类别 | 文件数 | 总行数估计 |
|------|:------:|:---------:|
| L0 Foundation | 2 | ~450 |
| L1 Memory | 5 | ~1,120 |
| L2 Evolution | 4 | ~820 |
| L3 Safety | 3 | ~280 |
| L4 Governance | 3 | ~350 |
| L5 Services | 3 | ~450 |
| Tests | 1 | ~600 |
| 配置/部署 | 5 | ~200 |
| **总计** | **26** | **~4,270** |

**对比V8pro**: 120文件18,120行 → 26文件4,270行
**精简度**: 文件数-78%，代码量-76%
**但每个文件都有血有肉，零空壳。**

## 八、执行计划

| 阶段 | 内容 | 产出 |
|------|------|------|
| Phase 1 | L0 Foundation + L1 Memory | schema/config/store/vector/graph/search/weibull 7文件 |
| Phase 2 | L2 Evolution + L3 Safety | engine/fitness/mutators/coral/breaker/gate/rules 7文件 |
| Phase 3 | L4 Governance + L5 Services | autonomy/trust/initiative/http/cli/mcp 6文件 |
| Phase 4 | Tests + Config + Deploy | test_prometheus.py + pyproject.toml + Dockerfile + CI + README |
| Phase 5 | 验证全部测试通过 + GitHub上传 | 可运行的生产级项目 |

每个Phase完成后运行测试验证，不过则修复再继续。
