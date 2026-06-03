"""
Модуль управління Docker-контейнерами через Docker SDK для Python.
"""

import logging
import time
from typing import List

try:
    import docker
    import docker.errors
    DOCKER_AVAILABLE = True
except ImportError:
    DOCKER_AVAILABLE = False

logger = logging.getLogger(__name__)


class DockerManager:
    """
    Інкапсулює взаємодію з Docker Engine API.
    Якщо Docker недоступний — працює у режимі симуляції (dry_run=True).
    """

    def __init__(self, dry_run: bool = False):
        """
        Args:
            dry_run: Якщо True — не виконує реальних Docker-операцій
                     (корисно для тестування без Docker).
        """
        self.dry_run = dry_run
        self.client = None

        if not dry_run:
            if not DOCKER_AVAILABLE:
                logger.warning("Бібліотека docker-py не встановлена. Увімкнено dry_run.")
                self.dry_run = True
            else:
                try:
                    self.client = docker.from_env()
                    self.client.ping()
                    logger.info("Підключено до Docker Engine.")
                except Exception as e:
                    logger.warning(f"Docker недоступний ({e}). Увімкнено dry_run.")
                    self.dry_run = True

    def start_container(self, name: str) -> bool:
        """
        Запускає Docker-контейнер.

        Args:
            name: Ім'я контейнера.

        Returns:
            True якщо успішно, False при помилці.
        """
        if self.dry_run:
            logger.debug(f"[DRY-RUN] start_container({name})")
            return True
        try:
            container = self.client.containers.get(name)
            container.start()
            logger.info(f"[DOCKER] Контейнер '{name}' запущено.")
            return True
        except docker.errors.NotFound:
            logger.error(f"Контейнер '{name}' не знайдено.")
            return False
        except docker.errors.APIError as e:
            logger.error(f"Помилка запуску '{name}': {e}")
            return False

    def stop_container(self, name: str) -> bool:
        """
        Зупиняє Docker-контейнер (імітація раптової відмови, timeout=0).

        Args:
            name: Ім'я контейнера.

        Returns:
            True якщо успішно, False при помилці.
        """
        if self.dry_run:
            logger.debug(f"[DRY-RUN] stop_container({name})")
            return True
        try:
            container = self.client.containers.get(name)
            container.stop(timeout=0)
            logger.info(f"[DOCKER] Контейнер '{name}' зупинено (відмова).")
            return True
        except docker.errors.NotFound:
            logger.error(f"Контейнер '{name}' не знайдено.")
            return False
        except docker.errors.APIError as e:
            logger.error(f"Помилка зупинки '{name}': {e}")
            return False

    def health_check(self, name: str, retries: int = 10, interval: float = 0.5) -> bool:
        """
        Перевіряє готовність контейнера після запуску.

        Args:
            name: Ім'я контейнера.
            retries: Кількість спроб.
            interval: Інтервал між спробами (сек).

        Returns:
            True якщо контейнер запущений та готовий.
        """
        if self.dry_run:
            logger.debug(f"[DRY-RUN] health_check({name}) -> True")
            return True
        for attempt in range(retries):
            try:
                container = self.client.containers.get(name)
                if container.status == "running":
                    logger.info(f"[DOCKER] Health check '{name}': OK (спроба {attempt + 1}).")
                    return True
            except docker.errors.NotFound:
                pass
            time.sleep(interval)
        logger.warning(f"[DOCKER] Health check '{name}': FAILED після {retries} спроб.")
        return False

    def get_status(self, name: str) -> str:
        """
        Повертає поточний статус контейнера.

        Returns:
            Рядок статусу: 'running', 'exited', 'unknown' тощо.
        """
        if self.dry_run:
            return "running"
        try:
            container = self.client.containers.get(name)
            return container.status
        except Exception:
            return "unknown"

    def start_all(self, node_names: List[str], image: str = "alpine:latest") -> None:
        """
        Запускає всі контейнери для симуляції.
        Якщо контейнер не існує — створює його.
        """
        if self.dry_run:
            logger.info(f"[DRY-RUN] start_all({node_names})")
            return
        for name in node_names:
            try:
                container = self.client.containers.get(name)
                if container.status != "running":
                    container.start()
            except docker.errors.NotFound:
                # Створюємо новий контейнер
                self.client.containers.run(
                    image,
                    name=name,
                    detach=True,
                    command="sh -c 'while true; do sleep 1; done'",
                )
            logger.info(f"[DOCKER] Контейнер '{name}' готовий.")

    def cleanup(self, node_names: List[str]) -> None:
        """Зупиняє та видаляє всі контейнери симуляції."""
        if self.dry_run:
            logger.info(f"[DRY-RUN] cleanup({node_names})")
            return
        for name in node_names:
            try:
                container = self.client.containers.get(name)
                container.stop(timeout=0)
                container.remove()
                logger.info(f"[DOCKER] Контейнер '{name}' видалено.")
            except Exception as e:
                logger.warning(f"Cleanup '{name}': {e}")
