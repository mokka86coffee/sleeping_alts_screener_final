"""Прокладка (01.12, рефакторинг): тело в screener/jobs/backfill_binance.py. Запуск и импорт по старому имени работают как прежде."""
import project_paths
project_paths.shim(__name__, "screener/jobs/backfill_binance.py")
