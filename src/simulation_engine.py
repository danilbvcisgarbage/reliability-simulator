"""
Рушій дискретно-подієвого моделювання (DES) надійності розподіленої мережі.
"""

import heapq
import logging
import random
import time
from dataclasses import dataclass, field
from typing import List, Optional

from src.config_loader import SimulationConfig, NodeConfig
from src.docker_manager import DockerManager

logger = logging.getLogger(__name__)


@dataclass
class Event:
    """Подія у черзі DES-моделювання."""

    timestamp: float        # модельний час настання події (год)
    node_name: str          # ім'я вузла
    event_type: str         # 'FAILURE' або 'RECOVERY'
    actual_time: float = 0.0  # фактичний час після Docker-операції

    def __lt__(self, other: "Event") -> bool:
        return self.timestamp < other.timestamp


class SimulationEngine:
    """
    Реалізує алгоритм дискретно-подієвого моделювання надійності
    розподіленої обчислювальної мережі у середовищі Docker.

    Алгоритм:
        1. Ініціалізація: для кожного вузла генерується перша подія FAILURE.
        2. Основний цикл: вилучення події з черги, виконання Docker-операції,
           генерація наступної події.
        3. Збір журналу подій для подальшого обчислення метрик.
    """

    def __init__(self, config: SimulationConfig, docker_mgr: DockerManager):
        """
        Args:
            config: Конфігурація симуляції.
            docker_mgr: Менеджер Docker-контейнерів.
        """
        self.config = config
        self.docker = docker_mgr
        self.event_log: List[Event] = []
        random.seed(config.seed)

    def _exp_time(self, rate: float) -> float:
        """
        Генерує випадковий час з експоненційного розподілу Exp(rate).

        Args:
            rate: Інтенсивність (λ або μ).

        Returns:
            Час у годинах.
        """
        return random.expovariate(rate)

    def _get_node(self, name: str) -> Optional[NodeConfig]:
        """Повертає конфігурацію вузла за іменем."""
        for node in self.config.nodes:
            if node.name == name:
                return node
        return None

    def run(self) -> List[Event]:
        """
        Виконує основний цикл DES-моделювання.

        Returns:
            Список всіх зафіксованих подій Event.
        """
        logger.info(
            f"Запуск симуляції: {len(self.config.nodes)} вузлів, "
            f"горизонт={self.config.horizon_hours} год, seed={self.config.seed}"
        )

        # Ініціалізація черги подій (min-heap)
        queue: List[tuple] = []
        for node in self.config.nodes:
            t0 = self._exp_time(node.failure_rate)
            heapq.heappush(queue, (t0, node.name, "FAILURE"))
            logger.debug(f"Перша відмова '{node.name}' заплановано на t={t0:.4f} год")

        total_events = 0

        # Основний цикл
        while queue:
            t, name, etype = heapq.heappop(queue)

            # Перевірка горизонту
            if t > self.config.horizon_hours:
                logger.debug(f"Подія t={t:.4f} > горизонт={self.config.horizon_hours}. Завершення.")
                break

            node_cfg = self._get_node(name)
            if node_cfg is None:
                logger.warning(f"Вузол '{name}' не знайдено в конфігурації. Пропущено.")
                continue

            if etype == "FAILURE":
                logger.info(f"[t={t:.4f}h] FAILURE '{name}'")

                # Виконуємо реальну Docker-операцію
                self.docker.stop_container(name)
                actual_t = t  # у dry_run час = модельний

                # Фіксуємо подію
                self.event_log.append(Event(t, name, "FAILURE", actual_t))
                total_events += 1

                # Плануємо відновлення
                t_rec = t + self._exp_time(node_cfg.recovery_rate)
                heapq.heappush(queue, (t_rec, name, "RECOVERY"))

            elif etype == "RECOVERY":
                logger.info(f"[t={t:.4f}h] RECOVERY '{name}'")

                # Запускаємо контейнер та виконуємо health check
                self.docker.start_container(name)
                ok = self.docker.health_check(name)
                actual_t = t if ok else t + 0.05  # +3 хв якщо health check провалився

                # Фіксуємо подію
                self.event_log.append(Event(t, name, "RECOVERY", actual_t))
                total_events += 1

                # Плануємо наступну відмову
                t_fail = actual_t + self._exp_time(node_cfg.failure_rate)
                heapq.heappush(queue, (t_fail, name, "FAILURE"))

        logger.info(
            f"Симуляція завершена. Зафіксовано {total_events} подій."
        )
        return self.event_log
