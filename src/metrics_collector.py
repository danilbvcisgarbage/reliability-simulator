"""
Модуль обчислення показників надійності на основі журналу подій симуляції.
"""

import logging
from typing import Dict, List, Any

from src.config_loader import NodeConfig, SimulationConfig
from src.simulation_engine import Event

logger = logging.getLogger(__name__)


def compute_metrics(
    events: List[Event],
    config: SimulationConfig,
) -> Dict[str, Any]:
    """
    Обчислює показники надійності для кожного вузла та системи в цілому.

    Args:
        events: Список подій з SimulationEngine.run().
        config: Конфігурація симуляції.

    Returns:
        Словник з метриками:
        {
            "nodes": {
                "node_name": {
                    "mtbf": float,
                    "mttr": float,
                    "availability": float,
                    "failures": int,
                    "total_downtime_hours": float,
                    "theoretical_availability": float,
                }
            },
            "system": {
                "availability": float,
                "topology": str,
            }
        }
    """
    T = config.horizon_hours
    results: Dict[str, Any] = {"nodes": {}, "system": {}}

    for node in config.nodes:
        node_events = sorted(
            [e for e in events if e.node_name == node.name],
            key=lambda e: e.actual_time,
        )

        failures = [e for e in node_events if e.event_type == "FAILURE"]
        recoveries = [e for e in node_events if e.event_type == "RECOVERY"]

        n = min(len(failures), len(recoveries))

        if n == 0:
            # Жодної відмови за весь горизонт
            results["nodes"][node.name] = {
                "mtbf": round(T, 4),
                "mttr": 0.0,
                "availability": 1.0,
                "failures": 0,
                "total_downtime_hours": 0.0,
                "theoretical_availability": round(node.theoretical_availability, 6),
            }
            logger.info(f"'{node.name}': 0 відмов за {T} год → A=1.0")
            continue

        # Часи простою: від FAILURE до наступного RECOVERY
        downtimes = [
            recoveries[i].actual_time - failures[i].actual_time
            for i in range(n)
        ]

        # Часи безвідмовної роботи: між послідовними відмовами
        uptimes = [
            failures[i + 1].actual_time - recoveries[i].actual_time
            for i in range(n - 1)
        ]
        # Додаємо час від останнього відновлення до кінця горизонту
        if recoveries:
            last_up = T - recoveries[n - 1].actual_time
            if last_up > 0:
                uptimes.append(last_up)

        total_downtime = sum(downtimes)
        mttr = total_downtime / n
        mtbf = sum(uptimes) / len(uptimes) if uptimes else T
        availability = max(0.0, (T - total_downtime) / T)

        results["nodes"][node.name] = {
            "mtbf": round(mtbf, 4),
            "mttr": round(mttr, 4),
            "availability": round(availability, 6),
            "failures": n,
            "total_downtime_hours": round(total_downtime, 4),
            "theoretical_availability": round(node.theoretical_availability, 6),
        }

        logger.info(
            f"'{node.name}': відмов={n}, MTBF={mtbf:.2f}h, "
            f"MTTR={mttr:.2f}h, A={availability:.4f} "
            f"(теор.={node.theoretical_availability:.4f})"
        )

    # Системна готовність
    availabilities = [
        results["nodes"][n.name]["availability"]
        for n in config.nodes
    ]

    if config.topology == "sequential":
        sys_avail = 1.0
        for a in availabilities:
            sys_avail *= a
    else:  # parallel
        sys_avail = 1.0
        for a in availabilities:
            sys_avail *= (1.0 - a)
        sys_avail = 1.0 - sys_avail

    results["system"] = {
        "availability": round(sys_avail, 6),
        "topology": config.topology,
    }

    logger.info(
        f"Система ({config.topology}): A_sys={sys_avail:.4f}"
    )

    return results
