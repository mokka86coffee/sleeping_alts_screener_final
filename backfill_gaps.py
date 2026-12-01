"""Прокладка (01.12, рефакторинг): тело в screener/jobs/backfill_gaps.py. Запуск и импорт по старому имени работают как прежде."""
import project_paths
project_paths.shim(__name__, "screener/jobs/backfill_gaps.py")
