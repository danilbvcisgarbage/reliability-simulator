# reliability-simulator

Програмна система імітаційного моделювання та оцінки надійності розподілених
обчислювальних мереж у середовищі Docker.

Система дозволяє описати топологію розподіленої мережі у конфігураційному файлі,
автоматично розгорнути відповідні Docker-контейнери, імітувати відмови та
відновлення вузлів за алгоритмом дискретно-подієвого моделювання (DES) і отримати
кількісні показники надійності — MTBF, MTTR та коефіцієнт готовності — як для
окремих вузлів, так і для системи в цілому.

## Можливості

- Завантаження конфігурації мережі з YAML-файлу з валідацією параметрів.
- Програмне розгортання Docker-контейнерів відповідно до заданої топології.
- DES-алгоритм: генерація подій відмов/відновлення за експоненційним розподілом
  з реальними операціями над контейнерами (stop/start).
- Обчислення MTBF, MTTR та коефіцієнта готовності для вузлів і системи
  (послідовна та паралельна топології).
- Формування звіту: таблиця в терміналі, CSV-файл та графік часової доступності (PNG).
- Режим `--dry-run` для запуску без реального Docker.
- Відтворюваність результатів через параметр `seed`.

## Вимоги

- Python 3.11 або вище
- Docker Desktop 4.x (Windows/macOS) або Docker Engine 24.x (Linux) — для реальних запусків
- Залежності Python — у файлі `requirements.txt`

## Встановлення

```bash
# Клонування репозиторію
git clone https://github.com/danilbvcisgarbage/reliability-simulator.git
cd reliability-simulator

# Створення та активація віртуального середовища
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# Встановлення залежностей
pip install -r requirements.txt
```

## Запуск

```bash
# Базовий сценарій
python main.py --config examples/simulation_config.yaml

# Без реального Docker (dry-run)
python main.py --config examples/simulation_config.yaml --dry-run

# Запуск тестів
python -m pytest tests/test_all.py -v --tb=short
```

Результати зберігаються у директорії `results/`: `metrics.csv` (метрики) та
`availability.png` (графік часової доступності).

## Структура проєкту

```
reliability-simulator/
├── main.py                       # точка входу, оркестрація модулів
├── src/
│   ├── config_loader.py          # завантаження та валідація конфігурації
│   ├── docker_manager.py         # управління Docker-контейнерами
│   ├── simulation_engine.py      # DES-алгоритм, черга подій
│   ├── metrics_collector.py      # обчислення MTBF, MTTR, готовності
│   └── reporter.py               # формування таблиці, CSV та графіка
├── tests/
│   └── test_all.py               # модульні тести (pytest)
├── examples/
│   └── simulation_config.yaml    # приклад конфігурації
├── requirements.txt
└── README.md
```

## Конфігурація

Приклад `examples/simulation_config.yaml`:

```yaml
simulation:
  horizon_hours: 168      # горизонт моделювання, год
  topology: sequential    # sequential або parallel
  seed: 42                # для відтворюваності

nodes:
  - name: web_service
    image: nginx:alpine
    failure_rate: 0.05    # λ — інтенсивність відмов, відмов/год
    recovery_rate: 2.0    # μ — інтенсивність відновлення, відновлень/год
```

## Автор

Глущенко Роман Володимирович

Розроблено в рамках кваліфікаційної роботи бакалавра, кафедра обчислювальної
техніки, ФІОТ, КПІ ім. Ігоря Сікорського.

## Ліцензія

Проєкт розповсюджується за ліцензією MIT — див. файл [LICENSE](LICENSE).
