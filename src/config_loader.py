"""
Модуль зчитування та валідації конфігурації симуляції з YAML-файлу.
"""

from dataclasses import dataclass, field
from typing import List
import yaml


@dataclass
class NodeConfig:
    """Конфігурація окремого вузла розподіленої мережі."""

    name: str
    image: str
    failure_rate: float  # λ — відмов/год
    recovery_rate: float  # μ — відновлень/год

    def __post_init__(self):
        if self.failure_rate <= 0:
            raise ValueError(
                f"Вузол '{self.name}': failure_rate має бути > 0, отримано {self.failure_rate}"
            )
        if self.recovery_rate <= 0:
            raise ValueError(
                f"Вузол '{self.name}': recovery_rate має бути > 0, отримано {self.recovery_rate}"
            )

    @property
    def theoretical_mtbf(self) -> float:
        """Теоретичний MTBF = 1/λ (год)."""
        return 1.0 / self.failure_rate

    @property
    def theoretical_mttr(self) -> float:
        """Теоретичний MTTR = 1/μ (год)."""
        return 1.0 / self.recovery_rate

    @property
    def theoretical_availability(self) -> float:
        """Теоретична готовність = μ / (λ + μ)."""
        return self.recovery_rate / (self.failure_rate + self.recovery_rate)


@dataclass
class SimulationConfig:
    """Глобальна конфігурація симуляції."""

    horizon_hours: float
    nodes: List[NodeConfig]
    topology: str = "sequential"  # sequential або parallel
    seed: int = 42

    def __post_init__(self):
        if self.horizon_hours <= 0:
            raise ValueError(f"horizon_hours має бути > 0, отримано {self.horizon_hours}")
        if not self.nodes:
            raise ValueError("Список вузлів не може бути порожнім")
        if self.topology not in ("sequential", "parallel"):
            raise ValueError(
                f"topology має бути 'sequential' або 'parallel', отримано '{self.topology}'"
            )


def load_config(path: str) -> SimulationConfig:
    """
    Зчитує конфігурацію симуляції з YAML-файлу.

    Args:
        path: Шлях до YAML-файлу конфігурації.

    Returns:
        Об'єкт SimulationConfig з валідованими параметрами.

    Raises:
        FileNotFoundError: Якщо файл не знайдено.
        ValueError: Якщо параметри некоректні.
    """
    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    sim = raw.get("simulation", {})
    nodes_raw = raw.get("nodes", [])

    nodes = [
        NodeConfig(
            name=n["name"],
            image=n["image"],
            failure_rate=float(n["failure_rate"]),
            recovery_rate=float(n["recovery_rate"]),
        )
        for n in nodes_raw
    ]

    return SimulationConfig(
        horizon_hours=float(sim.get("horizon_hours", 168)),
        topology=sim.get("topology", "sequential"),
        seed=int(sim.get("seed", 42)),
        nodes=nodes,
    )
