"""
Unit-тести для програмної системи імітаційного моделювання надійності.
Використовують mock-об'єкти для ізоляції від реального Docker-демона.
"""

import pytest
from unittest.mock import MagicMock, patch

from src.config_loader import NodeConfig, SimulationConfig, load_config
from src.docker_manager import DockerManager
from src.simulation_engine import SimulationEngine, Event
from src.metrics_collector import compute_metrics


# ─── Фікстури ────────────────────────────────────────────────────────────────

@pytest.fixture
def single_node_config():
    """Конфігурація з одним вузлом."""
    return SimulationConfig(
        horizon_hours=10.0,
        seed=42,
        topology="sequential",
        nodes=[NodeConfig(name="node_a", image="alpine", failure_rate=1.0, recovery_rate=10.0)],
    )


@pytest.fixture
def multi_node_config():
    """Конфігурація з трьома вузлами."""
    return SimulationConfig(
        horizon_hours=100.0,
        seed=7,
        topology="sequential",
        nodes=[
            NodeConfig("web", "nginx:alpine", failure_rate=0.05, recovery_rate=2.0),
            NodeConfig("db",  "postgres:15-alpine", failure_rate=0.02, recovery_rate=1.0),
            NodeConfig("cache", "redis:alpine", failure_rate=0.03, recovery_rate=3.0),
        ],
    )


@pytest.fixture
def mock_docker():
    """Mock-об'єкт DockerManager."""
    mgr = MagicMock(spec=DockerManager)
    mgr.stop_container.return_value = True
    mgr.start_container.return_value = True
    mgr.health_check.return_value = True
    return mgr


# ─── Тести NodeConfig ─────────────────────────────────────────────────────────

class TestNodeConfig:
    def test_valid_node(self):
        node = NodeConfig("n1", "img", failure_rate=0.1, recovery_rate=2.0)
        assert node.name == "n1"
        assert node.failure_rate == 0.1

    def test_negative_failure_rate_raises(self):
        with pytest.raises(ValueError, match="failure_rate"):
            NodeConfig("n1", "img", failure_rate=-0.1, recovery_rate=1.0)

    def test_zero_recovery_rate_raises(self):
        with pytest.raises(ValueError, match="recovery_rate"):
            NodeConfig("n1", "img", failure_rate=0.1, recovery_rate=0.0)

    def test_theoretical_availability(self):
        node = NodeConfig("n1", "img", failure_rate=1.0, recovery_rate=9.0)
        assert abs(node.theoretical_availability - 0.9) < 1e-9

    def test_theoretical_mtbf(self):
        node = NodeConfig("n1", "img", failure_rate=0.5, recovery_rate=1.0)
        assert abs(node.theoretical_mtbf - 2.0) < 1e-9

    def test_theoretical_mttr(self):
        node = NodeConfig("n1", "img", failure_rate=0.1, recovery_rate=4.0)
        assert abs(node.theoretical_mttr - 0.25) < 1e-9


# ─── Тести SimulationConfig ───────────────────────────────────────────────────

class TestSimulationConfig:
    def test_invalid_horizon(self):
        with pytest.raises(ValueError, match="horizon_hours"):
            SimulationConfig(
                horizon_hours=0,
                nodes=[NodeConfig("n", "img", 1.0, 1.0)],
            )

    def test_empty_nodes(self):
        with pytest.raises(ValueError, match="порожнім"):
            SimulationConfig(horizon_hours=10, nodes=[])

    def test_invalid_topology(self):
        with pytest.raises(ValueError, match="topology"):
            SimulationConfig(
                horizon_hours=10,
                nodes=[NodeConfig("n", "img", 1.0, 1.0)],
                topology="ring",
            )


# ─── Тести SimulationEngine ───────────────────────────────────────────────────

class TestSimulationEngine:
    def test_events_are_generated(self, single_node_config, mock_docker):
        engine = SimulationEngine(single_node_config, mock_docker)
        events = engine.run()
        assert len(events) > 0

    def test_event_types_present(self, single_node_config, mock_docker):
        engine = SimulationEngine(single_node_config, mock_docker)
        events = engine.run()
        types = {e.event_type for e in events}
        assert "FAILURE" in types
        assert "RECOVERY" in types

    def test_all_events_within_horizon(self, single_node_config, mock_docker):
        engine = SimulationEngine(single_node_config, mock_docker)
        events = engine.run()
        T = single_node_config.horizon_hours
        for e in events:
            assert e.timestamp <= T, f"Подія t={e.timestamp} > горизонт {T}"

    def test_events_belong_to_known_nodes(self, multi_node_config, mock_docker):
        engine = SimulationEngine(multi_node_config, mock_docker)
        events = engine.run()
        node_names = {n.name for n in multi_node_config.nodes}
        for e in events:
            assert e.node_name in node_names

    def test_reproducibility_with_same_seed(self, mock_docker):
        cfg = SimulationConfig(
            horizon_hours=50, seed=123,
            nodes=[NodeConfig("n", "img", 0.1, 1.0)]
        )
        e1 = SimulationEngine(cfg, mock_docker).run()
        e2 = SimulationEngine(cfg, mock_docker).run()
        assert len(e1) == len(e2)
        for a, b in zip(e1, e2):
            assert abs(a.timestamp - b.timestamp) < 1e-9

    def test_docker_stop_called_on_failure(self, single_node_config, mock_docker):
        engine = SimulationEngine(single_node_config, mock_docker)
        engine.run()
        assert mock_docker.stop_container.called

    def test_docker_start_called_on_recovery(self, single_node_config, mock_docker):
        engine = SimulationEngine(single_node_config, mock_docker)
        engine.run()
        assert mock_docker.start_container.called


# ─── Тести compute_metrics ────────────────────────────────────────────────────

class TestComputeMetrics:
    def _make_events(self, failure_times, recovery_times, node="n"):
        """Допоміжна функція для створення списку подій."""
        events = []
        for t in failure_times:
            events.append(Event(t, node, "FAILURE", t))
        for t in recovery_times:
            events.append(Event(t, node, "RECOVERY", t))
        return events

    def test_no_failures_gives_availability_one(self):
        cfg = SimulationConfig(
            horizon_hours=10,
            nodes=[NodeConfig("n", "img", 0.01, 1.0)]
        )
        metrics = compute_metrics([], cfg)
        assert metrics["nodes"]["n"]["availability"] == 1.0
        assert metrics["nodes"]["n"]["failures"] == 0

    def test_known_downtime_gives_correct_availability(self):
        """Одна відмова на 1 год, відновлення на 2 год → downtime=1, T=10 → A=0.9"""
        cfg = SimulationConfig(
            horizon_hours=10,
            nodes=[NodeConfig("n", "img", 0.1, 1.0)]
        )
        events = self._make_events([1.0], [2.0])
        metrics = compute_metrics(events, cfg)
        assert abs(metrics["nodes"]["n"]["availability"] - 0.9) < 0.001

    def test_mttr_calculation(self):
        """Дві відмови: downtime 1 год і 2 год → MTTR = 1.5"""
        cfg = SimulationConfig(
            horizon_hours=20,
            nodes=[NodeConfig("n", "img", 0.1, 1.0)]
        )
        events = self._make_events([1.0, 5.0], [2.0, 7.0])
        metrics = compute_metrics(events, cfg)
        assert abs(metrics["nodes"]["n"]["mttr"] - 1.5) < 0.001

    def test_sequential_system_availability(self):
        """Послідовна система: A_sys = A1 * A2"""
        cfg = SimulationConfig(
            horizon_hours=10, topology="sequential",
            nodes=[
                NodeConfig("n1", "img", 0.1, 1.0),
                NodeConfig("n2", "img", 0.1, 1.0),
            ]
        )
        # Кожен вузол: downtime=1, T=10 → A=0.9
        events = (
            self._make_events([1.0], [2.0], "n1") +
            self._make_events([3.0], [4.0], "n2")
        )
        metrics = compute_metrics(events, cfg)
        expected = 0.9 * 0.9
        assert abs(metrics["system"]["availability"] - expected) < 0.001

    def test_parallel_system_availability(self):
        """Паралельна система: A_sys = 1 - (1-A1)*(1-A2)"""
        cfg = SimulationConfig(
            horizon_hours=10, topology="parallel",
            nodes=[
                NodeConfig("n1", "img", 0.1, 1.0),
                NodeConfig("n2", "img", 0.1, 1.0),
            ]
        )
        events = (
            self._make_events([1.0], [2.0], "n1") +
            self._make_events([3.0], [4.0], "n2")
        )
        metrics = compute_metrics(events, cfg)
        expected = 1 - (1 - 0.9) * (1 - 0.9)
        assert abs(metrics["system"]["availability"] - expected) < 0.001


# ─── Тест load_config ─────────────────────────────────────────────────────────

class TestLoadConfig:
    def test_load_example_config(self):
        cfg = load_config("examples/simulation_config.yaml")
        assert cfg.horizon_hours == 72
        assert len(cfg.nodes) == 3
        assert cfg.topology == "sequential"

    def test_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            load_config("nonexistent.yaml")
