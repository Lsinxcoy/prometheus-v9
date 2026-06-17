# Prometheus V9 完整强化方案
## 整合：30文件深度分析 + HarnessX增强 + 代码一致性准则

---

## 0. 新增代码准则：代码一致性原则（第13条宪法）

> **规则十三：严格遵守代码一致性**
> 
> 新增代码必须与现有代码库的惯例完全一致——命名、类型签名、错误处理、日志、
> 数据结构、import风格、docstring格式，全部跟随已有代码的决定，不在同一项目
> 中建立第二种风格。具体细则：
> 
> 1. **类型签名一致性**：新增dataclass的字段类型和默认值必须与同类已有dataclass对齐。
>    例如：Node.id用`bytes = field(default_factory=generate_uuidv7)`，新dataclass的ID字段
>    必须也用bytes+generate_uuidv7，不能换成str+uuid4。
> 
> 2. **命名一致性**：同概念同命名。已有代码叫`fitness_delta`，新代码不能叫`score_change`。
>    已有代码叫`_store`/`_event_bus`/`_alive`，新代码必须沿用。
> 
> 3. **错误处理一致性**：已有代码用`logger.warning(f"...")` + 继续执行，不用raise阻断。
>    新代码必须沿用同一模式，不能突然引入try/raise/except层级中断。
> 
> 4. **日志一致性**：所有模块用`logger = logging.getLogger(__name__)`，不引入print。
>    日志格式跟随现有：`logger.info(f"xxx completed in {elapsed:.1f}s, {n} items")`
> 
> 5. **接口一致性**：每个有状态的类提供`stats`属性返回dict。新类必须也提供。
>    Store接口是SQLiteStore，不引入第二种Store实现。
> 
> 6. **Enum一致性**：所有枚举用str Enum（如`NodeType(Enum)`里值都是字符串）。
>    新枚举必须也用str值，不能混入int值。
> 
> 7. **dataclass一致性**：所有数据类用`@dataclass` + `field(default_factory=...)`。
>    不引入pydantic BaseModel，不在同一项目建立两种数据类体系。
> 
> 8. **import一致性**：`from prometheus_v9.xxx import Yyy`，不用`import prometheus_v8.xxx`。
>    相对import只在__init__.py内使用。
> 
> 9. **方法签名一致性**：process/execute等核心方法的参数顺序和类型必须与已有同类一致。
>    OrganBase.process(data: Any) → Any，新器官必须沿用。

这条准则的意思是：**一致性 > 个人品味 > 最新潮流**。同一项目里不能有两种风格并存。

---

## 1. 当前V9状态盘点

| 指标 | 数值 |
|------|------|
| 源文件 | 52个 |
| 源代码行 | 7,054行 |
| 测试 | 36/36 + 14/14 + 23/23 = 73/73 PASS |
| 最大文件 | engine.py(468), schema.py(274), organs.py(247) |

### 代码一致性现状（已有惯例清单）

| 惯例 | 现有代码决定 | 新代码必须遵守 |
|------|-------------|--------------|
| ID类型 | bytes + generate_uuidv7 | 同 |
| Enum值类型 | str Enum | 同 |
| 数据类 | @dataclass + field(default_factory) | 同，不引入pydantic |
| 状态报告 | stats → dict[str, Any] | 同 |
| 错误处理 | logger.warning + 继续执行 | 同 |
| 日志 | logger = logging.getLogger(__name__) | 同 |
| 有状态私有属性 | _store, _event_bus, _alive, _degraded | 同(下划线+描述性名) |
| Store接口 | SQLiteStore | 同，不引入新Store类 |
| EventBus接口 | EventBus.subscribe/publish | 同 |
| 时间戳 | time.time() (float) | 同 |
| JSON持久化 | json.dumps/loads | 同 |

---

## 2. 补回文件清单 — 三类整合

### A类：被误标🔴的高价值文件（必须补回，补到V9现有模块内）

| V8原文件 | V8行数 | V9目标位置 | 策略 | V9预估行数 |
|----------|--------|-----------|------|-----------|
| lifecycle/dream.py | 335 | lifecycle.py内扩充 | 合入现有lifecycle.py的DreamCycle类 | +180 |
| lifecycle/consolidation.py | 111 | lifecycle.py内扩充 | 合入ConsolidationPipeline | +80 |
| lifecycle/aging.py | 112 | metabolism.py内扩充 | 合入AgingDetector(代谢的输入) | +60 |
| lifecycle/weibull.py | 124 | metabolism.py内扩充 | 合入WeibullRecallReinforcement | +50 |
| communication/bus.py | 226 | events.py内扩充 | 合入RedisEventBus模式 | +80 |
| communication/registry.py | 141 | agents/descriptor.py内扩充 | 合入AgentRegistry+zombie收割 | +60 |
| organs/bridge.py | 192 | organs.py内扩充 | 合入OrganEvolutionBridge | +100 |

**A类总计: +530行，合入现有7个文件，不新增文件**

### B类：有价值精简补回（新增独立文件，HarnessX增强优先）

| V8原文件 | V8行数 | V9新增文件 | 精简策略 | V9预估行数 |
|----------|--------|-----------|---------|-----------|
| core/ontology_generator.py | 199 | ontology.py | 动态本体+运行时发现 | 90 |
| core/direction_selector.py | 77 | (合入layer_infra.py) | 已有UCB1Bandit | 0 |
| core/embedder.py | 71 | embedder.py | sentence-transformers+hash fallback | 60 |
| core/retry.py | 131 | retry.py | 指数退避+温度冷却+降级fallback | 80 |
| core/persistence.py | 102 | (合入checkpoint.py) | 原子写入增强 | +20 |
| safety/chain_validator.py | 169 | chain_validator.py | 7维验证链 | 90 |
| safety/forbidden_ops.py | 75 | forbidden_ops.py | 20条禁止操作+5类 | 75 |
| safety/plan_validator.py | 90 | plan_validator.py | 3层计划验证 | 70 |
| safety/dynamic_security.py | 103 | dynamic_security.py | 4级动态安全 | 80 |

**B类总计: +575行，6个新文件，3个合入现有文件**

### C类：HarnessX增强（全新机制，V8没有）

| 增强模块 | 来源 | V9新增文件 | 核心机制 | V9预估行数 |
|----------|------|-----------|---------|-----------|
| Processor协议+Hook系统 | HarnessX §3 | harness_protocol.py | HarnessConfig=(M,C), 8 Hook, Processor ABC | 180 |
| TraceStore+Digester | HarnessX §4.3 | trace_store.py | TraceRecord, Digester, TaskSummary | 150 |
| OperationalMirror+病态防御 | HarnessX §4.1-4.2 | operational_mirror.py | 三病态检测+DeterministicGate | 180 |
| ChangeManifest+Seesaw | HarnessX §4.3 | (合入harness_protocol.py) | HarnessEdit, SeesawConstraint | +80 |
| Planner+适应景观 | HarnessX §4.3 | (合入operational_mirror.py) | AdaptationLandscape | +80 |
| VariantIsolation | HarnessX §4.5 | (合入harness_protocol.py) | VariantPool, Ensemble routing | +80 |
| 9维标注 | HarnessX §3.3 | (合入schema.py) | HarnessDimension enum + layer→dimension映射 | +30 |

**C类总计: +620行，3个新文件，1个schema扩展**

### D类：确实不补（9文件，725行）

| V8原文件 | 行数 | 原因 |
|----------|------|------|
| core/synonyms.py | 100 | 硬编码同义词=静态知识，embedding搜索替代 |
| lifecycle/persona.py | 170 | MBTI分类伪科学，不值得独立模块 |
| communication/router.py | 138 | EVOBus已包含pub/sub路由 |
| visualization/dashboard.py | 312 | 纯UI，Hermes前端负责 |
| governance/broadcast.py | 140 | EventBus+autonomy.py已覆盖 |
| monitor/kpi.py | 278 | Hermes的metrics替代 |
| monitor/prediction.py | 53 | 5行回归，不值得独立模块 |
| evolution/quota.py | 67 | reasoning_budget.py已包含 |
| organs/life.py | 86 | organs.py已包含OrganPipeline |

---

## 3. 文件间依赖关系（实施顺序）

```
Phase 0: 代码一致性准则固化 + schema扩展(9维+HookPoint+HarnessConfig)
  ↓
Phase 1: HarnessX核心(harness_protocol.py + trace_store.py + operational_mirror.py)
  ↓ 依赖Phase 0的HookPoint/HarnessConfig/HarnessEdit/TraceRecord
Phase 2: Safety增强(chain_validator + forbidden_ops + plan_validator + dynamic_security)
  ↓ 依赖Phase 0的schema，与Phase 1无依赖，可并行
Phase 3: Lifecycle增强(dream + consolidation + aging/weibull + bus/registry/bridge 合入现有文件)
  ↓ 依赖Phase 0的schema + Phase 2的chain_validator
Phase 4: 基础设施增强(embedder + retry + ontology + checkpoint原子写入)
  ↓ 依赖Phase 0的schema
Phase 5: 测试验证 + 9维映射 + __init__.py更新
  ↓ 依赖所有Phase完成
```

---

## 4. 各Phase详细设计

### Phase 0: Schema扩展 + 代码一致性准则

**目标文件**: schema.py, code-generation-integrity skill

**schema.py新增**:

```python
# ── HarnessX Integration ──────────────────────────────────────────

class HookPoint(str, Enum):
    """HarnessX §3: 8 lifecycle hook points."""
    TASK_START = "task_start"
    STEP_START = "step_start"
    BEFORE_MODEL = "before_model"
    AFTER_MODEL = "after_model"
    BEFORE_TOOL = "before_tool"
    AFTER_TOOL = "after_tool"
    STEP_END = "step_end"       # read-only
    TASK_END = "task_end"       # read-only

class HarnessDimension(str, Enum):
    """HarnessX §3.3: 9-dimensional taxonomy."""
    D1_MODEL = "model"              # model selection
    D2_CONTEXT = "context"          # context assembly
    D3_MEMORY = "memory"            # memory management
    D4_TOOL = "tool"                # tool ecosystem
    D5_SANDBOX = "sandbox"          # execution environment
    D6_EVAL = "eval"                # evaluation & reward
    D7_CONTROL = "control"          # control & safety
    D8_OBSERVE = "observe"          # observability
    D9_TRAIN = "train"              # training bridge

@dataclass
class ProcessorEvent:
    """Event flowing through a hook point."""
    hook: HookPoint = HookPoint.STEP_START
    payload: dict[str, Any] = field(default_factory=dict)
    read_only: bool = False

@dataclass
class HarnessEdit:
    """Typed harness modification — e: H → H preserving type contracts."""
    action: str = "replace"    # insert | replace | remove
    hook: HookPoint = HookPoint.BEFORE_MODEL
    target_singleton_group: str = ""
    manifest: dict[str, Any] = field(default_factory=dict)
    # manifest contains: changed_components, intended_effect,
    # tasks_expected_improve, tasks_expected_regress, risk_factors

@dataclass
class HarnessConfig:
    """H = (M, C) — Harness as first-class object (HarnessX §3.1)."""
    model_config: dict[str, Any] = field(default_factory=dict)    # M
    processors: dict[HookPoint, list] = field(default_factory=dict)  # P: hook→Processor list
    slots: dict[str, Any] = field(default_factory=dict)          # S: shared infrastructure

    def fingerprint(self) -> str:
        """Deterministic hash for comparison."""
        import hashlib, json
        data = json.dumps({
            "model": self.model_config,
            "hooks": {h.value: [p.__class__.__name__ if hasattr(p, '__class__') else str(p)
                       for p in ps] for h, ps in self.processors.items()},
            "slots": sorted(self.slots.keys()),
        }, sort_keys=True, default=str)
        return hashlib.sha256(data.encode()).hexdigest()[:16]

# ── Layer→Dimension Mapping ────────────────────────────────────────

LAYER_TO_DIMENSIONS: dict[str, list[HarnessDimension]] = {
    "L0": [HarnessDimension.D1_MODEL, HarnessDimension.D8_OBSERVE],
    "L1": [HarnessDimension.D7_CONTROL],
    "L2": [HarnessDimension.D2_CONTEXT, HarnessDimension.D4_TOOL],
    "L3": [HarnessDimension.D6_EVAL],
    "L4": [HarnessDimension.D3_MEMORY, HarnessDimension.D8_OBSERVE],
    "L5": [HarnessDimension.D1_MODEL, HarnessDimension.D2_CONTEXT,
            HarnessDimension.D4_TOOL, HarnessDimension.D7_CONTROL],
    "L6": [HarnessDimension.D2_CONTEXT, HarnessDimension.D3_MEMORY,
            HarnessDimension.D8_OBSERVE],
    "L7": [HarnessDimension.D3_MEMORY, HarnessDimension.D4_TOOL,
            HarnessDimension.D5_SANDBOX],
    "L8": [HarnessDimension.D3_MEMORY, HarnessDimension.D7_CONTROL],
    "L9": [HarnessDimension.D2_CONTEXT],
    "L10": [HarnessDimension.D2_CONTEXT, HarnessDimension.D4_TOOL],
    "L11": [HarnessDimension.D1_MODEL, HarnessDimension.D2_CONTEXT,
             HarnessDimension.D3_MEMORY, HarnessDimension.D4_TOOL,
             HarnessDimension.D5_SANDBOX, HarnessDimension.D6_EVAL,
             HarnessDimension.D7_CONTROL, HarnessDimension.D8_OBSERVE,
             HarnessDimension.D9_TRAIN],
}
```

**代码一致性准则**: 固化到code-generation-integrity skill作为第13条宪法。

### Phase 1: HarnessX核心

**harness_protocol.py** (~260行):

```python
"""Prometheus V9 Harness Protocol — Processor ABC + VariantPool + Seesaw + Planner.

Integrates HarnessX §3 (Composition), §4.3 (AEGIS), §4.5 (Variant Isolation).
All types follow V9 schema.py conventions (bytes IDs, str Enums, @dataclass).
"""
```

核心类:
- `Processor`(ABC): process(event) → AsyncIterator[ProcessorEvent], _singleton_group/_order/_after
- `VariantPool`: max K variants, route(task_id) → variant_id, propose_edit → fork/apply/reject
- `SeesawConstraint`: check(candidate, traces) → SeesawResult
- `AdaptationLandscape`: build(summaries, edit_history) → Landscape

**trace_store.py** (~150行):

核心类:
- `TraceRecord`(@dataclass): task_id, harness_version, steps, outcome, failure_category, ...
- `StepRecord`(@dataclass): hook, processor_name, input_event, output_events, duration_ms
- `TraceStore`: FIFO capacity, append/query/compress
- `Digester`: digest(traces, history) → list[TaskSummary]
- `TaskSummary`(@dataclass): task_id, outcome, failure_category, implicated_components, ...

**operational_mirror.py** (~180行):

核心类:
- `OperationalMirror`: detect_reward_hacking/detect_catastrophic_forgetting/detect_under_exploration → RiskAssessment
- `RiskAssessment`(@dataclass): pathology, severity, evidence, recommendation
- `DeterministicGate`: evaluate(candidate, current, traces) → GateResult

### Phase 2: Safety增强

6个新文件，每个~70-90行，完全独立可并行开发。

所有safety类必须:
- 用`logger = logging.getLogger(__name__)`
- 提供`stats`属性
- 错误处理用`logger.warning` + 继续执行
- 引用schema.py已有类型(Node, Edge, etc.)
- ChainValidator的ValidationResult用@dataclass

### Phase 3: Lifecycle增强（合入现有文件）

7个合入操作，每个只扩充现有文件30-100行:

| 合入目标 | 新增内容 | 预估行数 |
|----------|---------|---------|
| lifecycle.py | DreamCycle(5阶段+ReACT+DreamLogger) | +180 |
| lifecycle.py | ConsolidationPipeline(4级提升+合并) | +80 |
| metabolism.py | AgingDetector(4维老化) | +60 |
| metabolism.py | WeibullRecallReinforcement | +50 |
| events.py | RedisEventBus(InMemory+Redis双模式) | +80 |
| agents/descriptor.py | AgentRegistry+zombie收割 | +60 |
| organs.py | OrganEvolutionBridge(反馈闭环) | +100 |

### Phase 4: 基础设施增强

| 新文件 | 核心机制 | 预估行数 |
|--------|---------|---------|
| embedder.py | SentenceTransformerEmbedder + HashEmbedder fallback | 60 |
| retry.py | ExponentialRetry + temperature cooldown + fallback | 80 |
| ontology.py | DynamicOntology(运行时发现新类型) | 90 |
| checkpoint.py扩充 | 原子写入JSON(persistence.py合入) | +20 |

---

## 5. 最终项目规模预估

| 类别 | 新增行数 | 新增文件数 |
|------|---------|-----------|
| Phase 0: Schema扩展 | +80 | 0(扩现有) |
| Phase 1: HarnessX核心 | +620 | 3 |
| Phase 2: Safety增强 | +405 | 4 |
| Phase 3: Lifecycle增强 | +530 | 0(扩7个现有) |
| Phase 4: 基础设施增强 | +250 | 3 |
| Phase 5: 测试+映射 | +200 | 0(扩测试文件) |
| **总计** | **+2,085** | **10新文件** |

| 最终指标 | 预估 |
|---------|------|
| 源文件数 | ~62 |
| 源代码行 | ~9,139 |
| 测试项 | ~120 (36+14+23+新增47) |
| 8条哲学 | 全部有测试验证 |
| 9维覆盖 | 全部有layer→dimension映射 |
| 3RL病态 | 全部有检测+防御 |

---

## 6. 代码一致性检查清单（每个Phase完成后必须验证）

每个Phase完成后，运行以下检查:

```python
def check_consistency():
    """13条宪法的一致性验证。"""
    checks = [
        ("ID类型一致性", "所有dataclass ID字段是bytes+generate_uuidv7"),
        ("Enum值一致性", "所有Enum值是str（不是int）"),
        ("数据类一致性", "所有数据类是@dataclass（不是pydantic）"),
        ("stats属性一致性", "所有有状态类提供stats→dict"),
        ("日志一致性", "所有模块用logger=logging.getLogger(__name__)"),
        ("错误处理一致性", "无raise阻断，用logger.warning+继续"),
        ("命名一致性", "fitness_delta/score/alive/degraded沿用现有"),
        ("时间戳一致性", "所有时间戳用time.time()(float)"),
        ("import一致性", "from prometheus_v9.xxx import，无prometheus_v8引用"),
        ("私有属性一致性", "_store/_event_bus/_alive风格"),
        ("方法签名一致性", "process(data:Any)→Any, stats→dict"),
        ("JSON一致性", "json.dumps/loads，不用pickle"),
        ("Store接口一致性", "只用SQLiteStore，无第二Store实现"),
    ]
    # 每项检查通过才继续下一Phase
```

---

## 7. 实施决策总结

| 决策 | 理由 |
|------|------|
| 合入而非新增文件 | Lifecycle/Communication/Bridge等与现有文件高度相关，拆开反而增加import复杂度 |
| HarnessX增强独立3文件 | Processor/Trace/Mirror是新架构范式，不与现有文件混用 |
| Safety独立4文件 | 每个validator职责不同，独立文件便于选择性加载 |
| 9维不替换12层 | 二者正交：12层=进化深度，9维=harness结构 |
| VariantPool用Genome版本链 | V9已有versioned_resource.py，不引入第二版本系统 |
| 暂不实现GRPO | V9不训练模型，但TraceStore预留接口 |
| Dream合入lifecycle.py | V9的lifecycle.py已有weibull_retention，5阶段Dream是lifecycle的自然扩展 |
| 代码一致性第13条宪法 | 防止"补回V8代码时带入V8风格"和"新增HarnessX代码时带入Java风格" |
