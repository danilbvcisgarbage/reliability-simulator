"""
Точка входу програмної системи імітаційного моделювання
та оцінки надійності розподілених обчислювальних мереж у середовищі Docker.

Використання:
    python main.py --config examples/simulation_config.yaml
    python main.py --config examples/simulation_config.yaml --dry-run
    python main.py --config examples/simulation_config.yaml --output results/
"""

import argparse
import logging
import os
import sys

from src.config_loader import load_config
from src.docker_manager import DockerManager
from src.simulation_engine import SimulationEngine
from src.metrics_collector import compute_metrics
from src import reporter


def setup_logging(debug: bool = False) -> None:
    """Налаштовує систему журналювання."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def parse_args() -> argparse.Namespace:
    """Парсить аргументи командного рядка."""
    parser = argparse.ArgumentParser(
        description="Імітаційне моделювання надійності розподілених мереж у Docker"
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Шлях до YAML-файлу конфігурації (наприклад: examples/simulation_config.yaml)",
    )
    parser.add_argument(
        "--output",
        default="results",
        help="Директорія для збереження результатів (за замовчуванням: results/)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Запустити без реальних Docker-операцій (для тестування)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Увімкнути детальне журналювання (DEBUG)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    setup_logging(args.debug)
    logger = logging.getLogger("main")

    # ── 1. Зчитування конфігурації ────────────────────────────────────────
    logger.info(f"Зчитування конфігурації: {args.config}")
    try:
        config = load_config(args.config)
    except FileNotFoundError:
        logger.error(f"Файл конфігурації не знайдено: {args.config}")
        sys.exit(1)
    except ValueError as e:
        logger.error(f"Помилка конфігурації: {e}")
        sys.exit(1)

    logger.info(
        f"Конфігурація: {len(config.nodes)} вузлів, "
        f"горизонт={config.horizon_hours} год, "
        f"топологія={config.topology}, seed={config.seed}"
    )

    # ── 2. Ініціалізація Docker-менеджера ─────────────────────────────────
    docker_mgr = DockerManager(dry_run=args.dry_run)

    if not args.dry_run:
        node_names = [n.name for n in config.nodes]
        images = {n.name: n.image for n in config.nodes}
        logger.info("Запуск Docker-контейнерів...")
        for name in node_names:
            docker_mgr.start_all([name], image=images[name])

    # ── 3. Симуляція ──────────────────────────────────────────────────────
    logger.info("Запуск симуляції...")
    engine = SimulationEngine(config, docker_mgr)
    events = engine.run()
    logger.info(f"Симуляція завершена. Подій: {len(events)}")

    # ── 4. Обчислення метрик ──────────────────────────────────────────────
    metrics = compute_metrics(events, config)

    # ── 5. Формування результатів ─────────────────────────────────────────
    reporter.print_summary(metrics, config)

    os.makedirs(args.output, exist_ok=True)
    csv_path = os.path.join(args.output, "metrics.csv")
    plot_path = os.path.join(args.output, "availability.png")

    reporter.save_csv(metrics, csv_path)
    reporter.plot_availability(events, config, plot_path)

    print(f"Результати збережено у директорії: {args.output}/")
    print(f"  - {csv_path}")
    print(f"  - {plot_path}")

    # ── 6. Прибирання контейнерів ─────────────────────────────────────────
    if not args.dry_run:
        logger.info("Видалення контейнерів...")
        docker_mgr.cleanup([n.name for n in config.nodes])

    logger.info("Готово.")


if __name__ == "__main__":
    main()
