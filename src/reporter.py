"""
Модуль формування звіту: таблиця у терміналі, CSV та графіки доступності.
"""

import csv
import logging
import os
from typing import Any, Dict, List

from src.config_loader import SimulationConfig
from src.simulation_engine import Event

logger = logging.getLogger(__name__)


def print_summary(metrics: Dict[str, Any], config: SimulationConfig) -> None:
    """Виводить зведену таблицю метрик у термінал."""
    print("\n" + "=" * 168)
    print(f"  РЕЗУЛЬТАТИ СИМУЛЯЦІЇ  (горизонт: {config.horizon_hours} год, "
          f"топологія: {config.topology})")
    print("=" * 168)
    print(f"{'Вузол':<20} {'Відмов':>7} {'MTBF, год':>10} "
          f"{'MTTR, год':>10} {'A емпір.':>10} {'A теор.':>10}")
    print("-" * 168)

    for node_name, m in metrics["nodes"].items():
        print(
            f"{node_name:<20} {m['failures']:>7} {m['mtbf']:>10.3f} "
            f"{m['mttr']:>10.3f} {m['availability']:>10.4f} "
            f"{m['theoretical_availability']:>10.4f}"
        )

    print("-" * 168)
    sys_m = metrics["system"]
    print(f"{'СИСТЕМА (' + sys_m['topology'] + ')':<20} {'':>7} {'':>10} "
          f"{'':>10} {sys_m['availability']:>10.4f}")
    print("=" * 168 + "\n")


def save_csv(metrics: Dict[str, Any], path: str) -> None:
    """
    Зберігає метрики у CSV-файл.

    Args:
        metrics: Результати з compute_metrics().
        path: Шлях до вихідного CSV-файлу.
    """
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "node", "failures", "mtbf_hours", "mttr_hours",
            "availability_empirical", "availability_theoretical",
            "total_downtime_hours",
        ])
        for node_name, m in metrics["nodes"].items():
            writer.writerow([
                node_name,
                m["failures"],
                m["mtbf"],
                m["mttr"],
                m["availability"],
                m["theoretical_availability"],
                m["total_downtime_hours"],
            ])
        # Рядок системи
        sys_m = metrics["system"]
        writer.writerow([
            f"SYSTEM ({sys_m['topology']})", "", "", "",
            sys_m["availability"], "", "",
        ])
    logger.info(f"CSV збережено: {path}")


def plot_availability(
    events: List[Event],
    config: SimulationConfig,
    path: str,
) -> None:
    """
    Будує графіки часової доступності для кожного вузла та зберігає у PNG.

    Args:
        events: Журнал подій.
        config: Конфігурація симуляції.
        path: Шлях до вихідного PNG-файлу.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")  # без GUI
        import matplotlib.pyplot as plt
    except ImportError:
        logger.warning("matplotlib не встановлено. Графік не буде збережено.")
        return

    T = config.horizon_hours
    n_nodes = len(config.nodes)
    fig, axes = plt.subplots(n_nodes, 1, figsize=(12, 3 * n_nodes), sharex=True)
    if n_nodes == 1:
        axes = [axes]

    for ax, node in zip(axes, config.nodes):
        node_events = sorted(
            [e for e in events if e.node_name == node.name],
            key=lambda e: e.actual_time,
        )

        # Будуємо ступінчастий графік: 1=Working, 0=Failed
        times = [0.0]
        states = [1]

        for e in node_events:
            if e.event_type == "FAILURE":
                times.append(e.actual_time)
                states.append(1)  # Working до моменту відмови
                times.append(e.actual_time)
                states.append(0)  # Failed після відмови
            else:
                times.append(e.actual_time)
                states.append(0)  # Failed до моменту відновлення
                times.append(e.actual_time)
                states.append(1)  # Working після відновлення

        times.append(T)
        states.append(states[-1])

        ax.step(times, states, where="post", color="#2196F3", linewidth=1.5)
        ax.fill_between(times, states, step="post", alpha=0.15, color="#2196F3")
        ax.set_ylabel(node.name, fontsize=9)
        ax.set_ylim(-0.1, 1.3)
        ax.set_yticks([0, 1])
        ax.set_yticklabels(["Failed", "Working"], fontsize=8)
        ax.grid(axis="x", alpha=0.3)

        # Підпис A
        failures = sum(1 for e in node_events if e.event_type == "FAILURE")
        ax.set_title(
            f"{node.name}  |  відмов={failures}  |  "
            f"λ={node.failure_rate}/год  μ={node.recovery_rate}/год",
            fontsize=9, loc="left",
        )

    axes[-1].set_xlabel("Модельний час (год)", fontsize=10)
    fig.suptitle(
        f"Часова доступність вузлів  (горизонт={T} год, топологія={config.topology})",
        fontsize=11, y=1.01,
    )
    plt.tight_layout()

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close()
    logger.info(f"Графік збережено: {path}")
