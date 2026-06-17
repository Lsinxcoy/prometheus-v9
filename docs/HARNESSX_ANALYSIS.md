# HarnessX深度分析 × Prometheus V9强化方案

## 一、HarnessX核心贡献精要

### 1.1 三大创新

**创新1: Harness作为一等对象 (H = (M, C))**
- M = 模型配置, C = 线束配置
- C = (P, S), P: Hook→List[Processor], S = 共享基础设施
- 一等对象 = 可序列化/可比较/可哈希/可替换
- **关键洞察**: 两个agent共享C但M不同→行为差异只在模型响应; 共享M但C不同→行为完全不同

**创新2: AEGIS四阶段进化引擎**
- Digester: 压缩10M→10K tokens的trace摘要
- Planner: 构建适应景观(防欠探索)
- Evolver: 生成typed builder edits+change manifest
- Critic+Gate: 检测reward hacking+seesaw约束(防灾难性遗忘)
- **关键洞察**: 进化=MDP, RL的三种病态在符号空间有精确对偶

**创新3: Harness-Model协同进化**
- 共享replay buffer: 同一trace既是AEGIS诊断证据又是GRPO训练信号
- Cross-harness GRPO: 按任务ID分组(跨harness版本)→inter-strategy对比
- **关键洞察**: harness定义粗粒度策略架构, model学习利用它; 互补≠冗余

### 1.2 Operational Mirror — 最有理论价值的贡献

| RL概念 | 符号空间对偶 | AEGIS实现 |
|--------|-------------|----------|
| 策略π | Harness更新过程π_evo | 四阶段pipeline |
| 状态s_t | (H_t, T_t) 配置+trace库 | 配置空间+历史 |
| 动作a_t | Typed harness edit | Builder操作+change manifest |
| 反馈 | Trace τ + verifier score r | 可观测层 |
| 更新 | H_{t+1} ← U(Ĥ_t, T_t, r_t) | 确定性接受门 |

**三种病态映射**:
1. **Reward Hacking** → Evolver可构造结构化漏洞(嵌入答案/格式利用) → Critic防御
2. **Catastrophic Forgetting** → 共享组件edit非局部传播 → Seesaw约束防御
3. **Under-exploration** → 偏向低风险局部edit(提示重写/微调) → Planner景观构建防御

### 1.3 九维分类法

D1: 模型选择 | D2: 上下文组装 | D3: 记忆管理 | D4: 工具生态
D5: 执行环境 | D6: 评估与奖励 | D7: 控制与安全 | D8: 可观测性 | D9: 训练桥

**实验发现**: D2(上下文)和D4(工具)是最频繁的edit目标; D8提供进化所需的trace基底; D9关闭优化循环

### 1.4 实验关键结论

1. **逆缩放效应**: 最弱模型获益最大(Qwen +44.0% > Sonnet +11.2%) → harness弥补行为差距
2. **Variant Isolation是必要的**: Global策略在异构任务集上崩溃(73.8%→49.5%, -24.3pp)
3. **协同进化额外+4.7%**: 超越harness-only的脚手架天花板
4. **四阶段pipeline主要贡献效率(-12% tokens)而非准确率**: 在高能力meta-agent下, 单agent也行

---

## 二、Prometheus V9 vs HarnessX — 结构对比

### 2.1 架构对比

| 维度 | HarnessX | Prometheus V9当前 | 差距 |
|------|----------|------------------|------|
| **组合性** | H=(M,C), Processor协议, 8个Hook点, 替换代数 | Genome=静态dict, 无Hook, 无Processor协议 | 🔴 **关键缺失** |
| **进化目标** | 9维harness配置 | 12层进化引擎(参数/策略/架构) | 🟡 维度不同但互补 |
| **Trace驱动** | 完整执行trace→Digester→Planner→Evolver→Critic | 无trace收集, 无Digester, 无Planner | 🔴 **关键缺失** |
| **RL对偶** | Operational Mirror: RL病态↔符号空间病态 | 无正式映射 | 🔴 **关键缺失** |
| **防病态** | Critic(reward hacking) + Seesaw(遗忘) + Planner(欠探索) | CORAL+heartbeat(部分) | 🟡 有但不够系统化 |
| **Variant Isolation** | Ensemble routing: K个harness变体+per-cluster评估 | 无 | 🔴 **关键缺失** |
| **协同进化** | Cross-harness GRPO, 共享replay buffer | 无model training | 🟡 合理(V9不训练模型) |
| **九维分类** | D1-D9 typed处理器分类 | 12层进化(不同粒度) | 🟡 可映射 |
| **可观测性** | 全trace+verifier score | heartbeat+anomaly(部分) | 🟡 需加强 |
| **确定性门控** | Critic+Gate解耦LLM判断与接受 | T8 auto_apply=False | 🟢 部分对齐 |

### 2.2 Prometheus V9有而HarnessX没有的

| 机制 | 价值 | HarnessX是否有等价物 |
|------|------|---------------------|
| 5器官管道(饕餮→女娲→达尔文→进化池→守卫) | 高 | ❌ HarnessX无器官概念 |
| T4加加林通道(≥20%探索性) | 高 | 🟡 Planner欠探索防御部分覆盖,但不强制比例 |
| T5抗脆弱(器官降级) | 高 | ❌ HarnessX无降级机制 |
| T8造物主门控(auto_apply=False) | 高 | 🟢 DeterministicGate部分覆盖 |
| 记忆引力+代谢系统 | 高 | ❌ HarnessX D3只管"什么跨步骤携带" |
| Dream Cycle(5阶段离线整合) | 中 | ❌ HarnessX无离线处理 |
| CORAL UCB1重定向 | 中 | 🟡 Planner部分覆盖 |
| 多agent适配器(Hermes/Mnemosyne/Minerva) | 高 | ❌ HarnessX是封闭系统 |
| 目标系统(goal lifecycle) | 中 | ❌ HarnessX只看verifier score |
| 好奇心驱动 | 中 | ❌ HarnessX无自主探索 |

### 2.3 核心差距总结

**V9最大的3个结构性缺陷**:

1. **无Processor协议** — V9的Genome是扁平dict, 没有Hook→Processor的组合机制。HarnessX的核心洞察是: 组合性是进化的前提条件(没有组合性, variant isolation不可能)
2. **无Trace驱动** — V9的进化引擎不看执行trace, 只看fitness数值。HarnessX证明了: 标量reward无法区分reward hacking和真正改进、欠探索和收敛
3. **无病态防御体系** — V9没有operational mirror, 没有系统化的reward hacking/灾难性遗忘/欠探索防御

---

## 三、V9强化方案 — 6个增强模块

### 增强E1: Processor协议 + Hook系统 (≈200行)

**来源**: HarnessX Section 3.1-3.2
**哲学对齐**: T1涌现>设计 — 组合性是涌现的前提

```python
# schema.py扩展
class HookPoint(str, Enum):
    TASK_START = "task_start"
    STEP_START = "step_start"
    BEFORE_MODEL = "before_model"
    AFTER_MODEL = "after_model"
    BEFORE_TOOL = "before_tool"
    AFTER_TOOL = "after_tool"
    STEP_END = "step_end"     # read-only
    TASK_END = "task_end"     # read-only

@dataclass
class ProcessorEvent:
    hook: HookPoint
    payload: dict[str, Any]
    read_only: bool = False

class Processor(ABC):
    """Typed atomic component — 5种输出: pass/transform/split/intercept/interrupt"""
    _singleton_group: str = ""
    _order: int = 0  # PRE=-1, NORMAL=0, POST=1
    _after: list[str] = field(default_factory=list)

    @abstractmethod
    async def process(self, event: ProcessorEvent) -> AsyncIterator[ProcessorEvent]: ...

@dataclass
class HarnessConfig:
    """H = (M, C) — Harness as first-class object"""
    model_config: dict[str, Any]  # M: model selection
    processors: dict[HookPoint, list[Processor]]  # P: hook-indexed
    slots: dict[str, Any]  # S: shared infrastructure

    def serialize(self) -> str: ...
    def fingerprint(self) -> str: ...
    def diff(self, other: HarnessConfig) -> list[HarnessEdit]: ...

@dataclass
class HarnessEdit:
    """Typed harness modification — e: H → H preserving type contracts"""
    action: str  # insert | replace | remove
    hook: HookPoint
    target_singleton_group: str
    processor: Processor | None
    manifest: dict[str, Any]  # changed components + expected effect
```

**V9映射到九维**: 
- D1(model) → PrometheusConfig.model_config
- D2(context) → TaotieOrgan + context processors
- D3(memory) → Store + memory processors
- D4(tools) → MCPTool + tool processors
- D5(sandbox) → 执行环境
- D6(eval) → FitnessReport + eval processors
- D7(control) → InitiativeManager + safety processors
- D8(observe) → EventBus + trace processors
- D9(train) → 暂不实现(V9不训练模型)

### 增强E2: Trace Store + Digester (≈180行)

**来源**: HarnessX Section 4.3 (Digester) + D8(可观测性)
**哲学对齐**: T7业务指标>内部metric — trace让进化看真实行为而非数值

```python
@dataclass
class TraceRecord:
    task_id: str
    harness_version: str
    steps: list[StepRecord]
    outcome: str  # pass | fail | partial
    failure_category: str = ""
    implicated_components: list[str] = field(default_factory=list)
    evidence_excerpts: list[str] = field(default_factory=list)
    verifier_score: float = 0.0
    timestamp: float = 0.0

@dataclass
class StepRecord:
    hook: HookPoint
    processor_name: str
    input_event: dict
    output_events: list[dict]
    duration_ms: float

class TraceStore:
    """Structured trace storage with FIFO eviction."""
    def __init__(self, capacity: int = 1000): ...
    def append(self, record: TraceRecord): ...
    def query(self, task_id: str | None = None,
              harness_version: str | None = None,
              outcome: str | None = None) -> list[TraceRecord]: ...

class Digester:
    """Compress raw traces into structured per-task summaries.
    HarnessX: 10M tokens → 10K summaries."""
    def digest(self, traces: list[TraceRecord],
               history: TraceStore) -> list[TaskSummary]: ...

@dataclass
class TaskSummary:
    task_id: str
    outcome: str
    failure_category: str
    implicated_components: list[str]
    evidence: list[str]
    cross_iteration_history: list[dict]  # links to prior outcomes + shipped edits
```

### 增强E3: Operational Mirror + 病态防御 (≈200行)

**来源**: HarnessX Section 4.1-4.2
**哲学对齐**: T5抗脆弱>健壮 — 主动防御而非被动修复

```python
class OperationalMirror:
    """Maps harness evolution onto RL constructs.
    
    RL → Symbolic dual:
    - Policy π → Harness-update procedure π_evo
    - State s_t → (H_t, T_t)
    - Action a_t → Typed harness edit
    - Feedback → Trace τ + verifier score r
    - Update → H_{t+1} ← U(Ĥ_t, T_t, r_t) [deterministic gate]
    """

    def detect_reward_hacking(self, candidate: HarnessEdit,
                               traces: TraceStore) -> RiskAssessment:
        """Detect: embedding answers, format exploits, output rewriting.
        HarnessX evidence: GAIA R10 tool+prompt composite passed seesaw
        but subset passed via format regularity, not genuine retrieval."""
        ...

    def detect_catastrophic_forgetting(self, candidate: HarnessEdit,
                                       traces: TraceStore) -> RiskAssessment:
        """Detect: edit improving subset A regresses subset B.
        HarnessX evidence: τ³-Bench Telecom R7, 6 consecutive same-type
        edits accumulated sub-threshold coupling → -14.0% regression."""
        ...

    def detect_under_exploration(self, edit_history: list[HarnessEdit],
                                  traces: TraceStore) -> RiskAssessment:
        """Detect: bias toward low-risk local edits (prompt rephrasing).
        HarnessX evidence: ALFWorld R4-R7, <1% gain/round,
        ship-prediction 80%→0%, prompt-space exhausted."""
        ...

@dataclass
class RiskAssessment:
    pathology: str  # reward_hacking | catastrophic_forgetting | under_exploration
    severity: float  # 0-1
    evidence: list[str]
    recommendation: str  # reject | require_revision | accept_with_monitoring

class DeterministicGate:
    """Decouples LLM judgment from acceptance.
    Sequence: manifest_completeness → config_normalization →
    build/smoke_test → seesaw_constraint.
    First failing check halts; passing candidates committed."""

    def evaluate(self, candidate: HarnessEdit,
                 current: HarnessConfig,
                 traces: TraceStore) -> GateResult: ...

@dataclass
class GateResult:
    accepted: bool
    check_results: dict[str, bool]
    rejection_reason: str = ""
```

### 增强E4: Variant Isolation + Ensemble Routing (≈150行)

**来源**: HarnessX Section 4.5 + Table 5
**哲学对齐**: T3数量>质量 — 维护K个变体, 让竞争决定
**实验证据**: GAIA GPT-5.4从Δ=0.0% → +13.6%, peak=final(0.0退化)

```python
class VariantPool:
    """Maintain up to K harness variants with ensemble routing.
    
    Key insight from HarnessX:
    - Single harness on heterogeneous tasks → treadmill effect
    - Per-variant seesaw constraint → edits don't cross-contaminate
    - Fork on conflicting improvements instead of rejecting
    """

    def __init__(self, max_variants: int = 5): ...

    def route(self, task_id: str) -> str:
        """Route task to variant with highest estimated success rate."""
        ...

    def propose_edit(self, variant_id: str,
                     edit: HarnessEdit,
                     traces: TraceStore) -> EditOutcome:
        """Evaluate edit against variant's task cluster only.
        If improves subset but regresses others → fork new variant."""
        ...

    def retire_worst(self) -> str | None:
        """If pool full, retire lowest-performing variant."""
        ...

@dataclass
class EditOutcome:
    action: str  # apply | fork | reject
    target_variant: str
    affected_tasks: list[str]
    expected_delta: float
```

### 增强E5: Planner + 适应景观 (≈120行)

**来源**: HarnessX Section 4.3 (Planner) — 欠探索的核心防御
**哲学对齐**: T4假设>拟合 — 强制探索结构变更, 不仅微调

```python
class AdaptationLandscape:
    """What's failing, what's been tried, what's untried.
    
    HarnessX key insight: without explicit landscape construction,
    the pipeline converges on trace-conditional local repair.
    Structural changes rarely emerge from local hypothesis formation.
    """

    def __init__(self): ...

    def build(self, summaries: list[TaskSummary],
              edit_history: list[HarnessEdit]) -> Landscape:
        """Construct landscape from Digester output + edit history.
        Track: failing tasks, attempted edits, implicated components,
        untried edit types (prompt/tool/processor/config)."""
        ...

    def suggest_edit_types(self) -> list[str]:
        """Suggest under-explored edit types.
        If >3 consecutive same-type edits → flag concentration risk."""
        ...

    def gagarin_edits(self, ratio: float = 0.2) -> list[HarnessEdit]:
        """T4 Gagarin channel: force ≥ratio structural/exploratory edits.
        Maps to HarnessX's 'structural changes' vs 'incremental prompt edits'."""
        ...

@dataclass
class Landscape:
    failing_tasks: list[TaskSummary]
    edit_type_distribution: dict[str, int]  # prompt:5, tool:1, processor:0
    untried_dimensions: list[str]  # e.g. ["D4:tools", "D5:sandbox"]
    concentration_risk: bool  # >3 consecutive same-type edits
    exploration_ratio: float  # structural / total edits
```

### 增强E6: Change Manifest + Seesaw约束 (≈100行)

**来源**: HarnessX Section 4.3 (Evolver manifest + Gate)
**哲学对齐**: T8造物主主权>AI自治 — 每个edit可审计可回退

```python
@dataclass
class ChangeManifest:
    """Every edit carries explicit documentation of what it changes and why.
    HarnessX: 'the intended behavioral effect' and 'tasks expected to improve/regress'."""
    edit_id: str
    edited_components: list[str]
    intended_effect: str
    tasks_expected_improve: list[str]
    tasks_expected_regress: list[str]  # should be empty for safe edits
    risk_factors: list[str]
    smoke_test_passed: bool
    attribution_signature: dict  # type, tool_name, expected_min_calls

class SeesawConstraint:
    """Candidate must not regress any previously solved task.
    HarnessX: prevents catastrophic forgetting at the task level.
    Limitation (from HarnessX): pass@2 binary signal misses
    sub-threshold coupling — need trace-level monitoring too."""

    def check(self, candidate: HarnessEdit,
              traces: TraceStore,
              current: HarnessConfig) -> SeesawResult: ...

@dataclass
class SeesawResult:
    passes: bool
    regressed_tasks: list[str]
    sub_threshold_warnings: list[str]  # tasks with declining but not flipped
```

---

## 四、V9九维映射 — 从12层到9维+12层双视图

HarnessX的9维是**harness的结构分类**, V9的12层是**进化能力的层级**。二者正交:

```
         D1    D2    D3    D4    D5    D6    D7    D8    D9
L0       ·     ·           ·                       ·
L1       ·                       ·
L2             ·                 ·
L3                                         ·
L4                 ·                       ·
L5       ·     ·           ·           ·
L6             ·     ·                       ·
L7                 ·     ·     ·
L8                 ·                 ·
L9                 ·
L10            ·                 ·
L11      ·     ·     ·     ·     ·     ·     ·     ·     ·
```

**实现策略**: 不替换12层, 而是在12层之上加9维标注。每个EvolutionLayer声明自己影响哪些维度, Planner用9维视角检测欠探索(如"所有L1-L6 edits都只影响D2上下文, 从未触及D4工具")。

---

## 五、实施优先级

| 优先级 | 增强 | 估计行数 | 依赖 | 哲学对齐 | HarnessX证据 |
|--------|------|---------|------|---------|-------------|
| **P0** | E1 Processor+Hook | ~200 | schema.py | T1涌现 | 组合性=进化前提 |
| **P0** | E2 TraceStore+Digester | ~180 | E1 | T7业务 | 10M→10K压缩 |
| **P0** | E3 OperationalMirror | ~200 | E2 | T5抗脆弱 | 三病态检测 |
| **P1** | E6 ChangeManifest+Seesaw | ~100 | E1 | T8主权 | 可审计edit |
| **P1** | E5 Planner+Landscape | ~120 | E2 | T4假设 | 欠探索防御 |
| **P2** | E4 VariantIsolation | ~150 | E1+E6 | T3数量 | +13.6%逆转 |

**总增代码**: ~950行
**最终项目**: ~8,000行

---

## 六、关键设计决策

### Q1: HarnessX的9维分类要替换V9的12层吗?
**决策: 不替换, 双视图并存。**
- 12层是进化能力的深度分级(参数→策略→架构→元架构)
- 9维是harness的结构分类(模型/上下文/记忆/工具/环境/评估/控制/观测/训练)
- 二者正交: 同一层(L5 MetaEvolution)可以影响多个维度(D1模型+D2上下文+D4工具)
- Planner同时用两个视角: "L5已执行8次但只影响D2, D4从未被触及"

### Q2: V9需要Cross-harness GRPO吗?
**决策: 暂不实现。**
- GRPO需要可训练的模型参数, V9跑在Hermes上不训练模型
- 但TraceStore+VariantPool为未来协同进化预留了接口
- 替代方案: 用Hermes的memory/skill系统做"非参数学习"(跨harness版本的经验积累)

### Q3: Processor协议和V9现有器官系统冲突吗?
**决策: 互补不冲突。**
- 器官=进化管道的宏观阶段(饕餮→女娲→达尔文→进化池→守卫)
- Processor=harness内部的微观行为单元(每个器官内部可挂多个Processor)
- 映射: TaotieOrgan在task_start hook挂SignalIngestionProcessor, 在step_end挂DualScoringProcessor

### Q4: V9如何做Variant Isolation?
**决策: 用Genome版本链+per-cluster评估。**
- V9已有versioned_resource.py的Genome版本链
- 新增: 每个Genome版本记录它专攻的task cluster
- 进化时: edit只对目标cluster的tasks做seesaw检查
- 冲突时: fork新Genome而非拒绝edit(与HarnessX一致)

---

## 七、预期收益

| 指标 | V9当前 | 强化后 | HarnessX对照 |
|------|--------|--------|-------------|
| 进化可审计性 | fitness数值 | trace+manifest+9维标注 | Digester→10K摘要 |
| 欠探索防御 | 加加林通道(20%强制) | +Planner景观+9维覆盖检测 | Planner landscape |
| 灾难性遗忘防御 | T5降级+safe_harbor回滚 | +Seesaw约束+sub-threshold预警 | DeterministicGate |
| Reward hacking防御 | 无 | Critic+trace交叉验证 | Critic R10-R12 |
| 异构任务稳定性 | 无 | VariantPool ensemble | 0.0→+13.6% |
| 编辑可追溯性 | 无 | ChangeManifest+attribution | manifest per edit |
| 病态检测 | heartbeat+anomaly | +OperationalMirror三病态 | RL对偶理论 |

---

## 八、风险与局限

1. **Processor协议引入的复杂度**: HarnessX有8个hook点, V9的进化管道不一定都有对应的hook映射。需要V9特化的hook定义(如evolution_start, after_mutation, before_selection等)

2. **Trace收集的性能开销**: HarnessX报告GAIA单轮~10M tokens的trace。V9在Hermes内运行, 不能承受这种开销。需要采样+压缩策略

3. **Operational Mirror是启发式不是理论**: HarnessX自己承认这是设计检查清单而非预测理论。三病态不穷尽, 不预测排序/时机/严重度

4. **Variant Pool在V9的适配**: HarnessX的variant是harness配置, V9的variant是Genome。Genome比HarnessConfig更重(含完整进化状态), fork成本更高

5. **无model training**: HarnessX最大的+4.7%来自协同进化。V9不训练模型, 损失这个增益。但V9的非参数学习(Hermes memory+skill)可能部分补偿
