"""Prometheus V9 — Configuration.

8 sub-configs with YAML/ENV loading, hot reload, singleton pattern.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class StoreConfig:
    db_path: str = "data/prometheus_v9.db"
    wal_mode: bool = True
    cache_size_mb: int = 64
    fts_tokenizer: str = "unicode61"


@dataclass
class VectorConfig:
    model_name: str = "all-MiniLM-L6-v2"
    dimension: int = 384
    cache_size: int = 10000
    cache_ttl_seconds: int = 300


@dataclass
class SearchConfig:
    rrf_k: int = 60
    mmr_lambda: float = 0.5
    max_results: int = 20
    enable_synonyms: bool = True


@dataclass
class EvolutionConfig:
    max_generations: int = 100
    population_size: int = 20
    mutation_rate: float = 0.3
    crossover_rate: float = 0.7
    elite_ratio: float = 0.1
    fitness_threshold: float = 0.95
    max_stagnation: int = 20


@dataclass
class SafetyConfig:
    circuit_breaker_threshold: int = 5
    circuit_breaker_timeout: int = 60
    safe_harbor_threshold: float = 0.7
    enable_plan_validation: bool = True


@dataclass
class GovernanceConfig:
    autonomy_level: int = 1  # 0-4
    initiative_enabled: bool = True
    initiative_max_per_day: int = 3
    initiative_max_steps: int = 15
    curiosity_queue_size: int = 50


@dataclass
class LLMConfig:
    api_base: str = "https://openrouter.ai/api/v1"
    api_key: str = ""
    model: str = "qwen/qwen3-235b-a22b:free"
    temperature: float = 0.7
    timeout: int = 60
    max_retries: int = 3

    @property
    def api_key_masked(self) -> str:
        if not self.api_key or len(self.api_key) < 8:
            return "****"
        return f"{self.api_key[:4]}****{self.api_key[-4:]}"


@dataclass
class DashboardConfig:
    host: str = "0.0.0.0"
    port: int = 8082
    enable: bool = True


@dataclass
class PrometheusConfig:
    """Master configuration aggregating all sub-configs."""
    data_dir: str = "data"
    debug: bool = False
    store: StoreConfig = field(default_factory=StoreConfig)
    vector: VectorConfig = field(default_factory=VectorConfig)
    search: SearchConfig = field(default_factory=SearchConfig)
    evolution: EvolutionConfig = field(default_factory=EvolutionConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    governance: GovernanceConfig = field(default_factory=GovernanceConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    dashboard: DashboardConfig = field(default_factory=DashboardConfig)


class ConfigManager:
    """Thread-safe singleton configuration manager with hot reload."""

    _instance: PrometheusConfig | None = None
    _lock = threading.Lock()

    @classmethod
    def get(cls) -> PrometheusConfig:
        if cls._instance is not None:
            return cls._instance
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls._load()
            return cls._instance

    @classmethod
    def reload(cls) -> PrometheusConfig:
        with cls._lock:
            old = cls._instance
            try:
                cls._instance = cls._load()
                logger.info("Configuration reloaded successfully")
            except Exception as e:
                cls._instance = old
                logger.error(f"Configuration reload failed, restored previous: {e}")
            return cls._instance  # type: ignore

    @classmethod
    def _load(cls) -> PrometheusConfig:
        cfg = PrometheusConfig()
        # Layer 1: YAML file
        yaml_path = os.environ.get("PROMETHEUS_CONFIG", "config/prometheus.yaml")
        if Path(yaml_path).exists():
            try:
                import yaml
                with open(yaml_path, encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                cls._apply_yaml(cfg, data)
            except ImportError:
                logger.warning("PyYAML not installed, skipping YAML config")
            except Exception as e:
                logger.warning(f"Failed to load YAML config: {e}")
        # Layer 2: Environment variables
        cls._apply_env(cfg)
        # Layer 3: JSON override
        json_str = os.environ.get("PROMETHEUS_CONFIG_JSON", "")
        if json_str:
            try:
                cls._apply_yaml(cfg, json.loads(json_str))
            except Exception as e:
                logger.warning(f"Failed to apply JSON config: {e}")
        return cfg

    @classmethod
    def _apply_yaml(cls, cfg: PrometheusConfig, data: dict[str, Any]) -> None:
        for section_name, section_data in data.items():
            if not isinstance(section_data, dict):
                if hasattr(cfg, section_name):
                    setattr(cfg, section_name, section_data)
                continue
            sub = getattr(cfg, section_name, None)
            if sub is None:
                continue
            for key, value in section_data.items():
                if hasattr(sub, key):
                    setattr(sub, key, value)

    @classmethod
    def _apply_env(cls, cfg: PrometheusConfig) -> None:
        prefix = "PROMETHEUS_"
        for section_name in [f.name for f in cfg.__dataclass_fields__ if not f.startswith("_")]:
            sub = getattr(cfg, section_name, None)
            if sub is None or not hasattr(sub, "__dataclass_fields__"):
                continue
            for key in sub.__dataclass_fields__:
                env_key = f"{prefix}{section_name.upper()}_{key.upper()}"
                val = os.environ.get(env_key)
                if val is None:
                    continue
                current = getattr(sub, key)
                if isinstance(current, bool):
                    setattr(sub, key, val.lower() in ("true", "1", "yes"))
                elif isinstance(current, int):
                    setattr(sub, key, int(val))
                elif isinstance(current, float):
                    setattr(sub, key, float(val))
                else:
                    setattr(sub, key, val)

    @classmethod
    def export_safe(cls) -> dict[str, Any]:
        """Export config with API key masked for safe logging."""
        import dataclasses
        cfg = cls.get()
        result: dict[str, Any] = {}
        for f in dataclasses.fields(cfg):
            val = getattr(cfg, f.name)
            if dataclasses.is_dataclass(val):
                result[f.name] = dataclasses.asdict(val)
            else:
                result[f.name] = val
        result["llm"]["api_key"] = cfg.llm.api_key_masked
        return result


def get_config() -> PrometheusConfig:
    """Get the global configuration singleton."""
    return ConfigManager.get()
