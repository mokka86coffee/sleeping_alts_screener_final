"""Прокладка (01.12, рефакторинг): тело в screener/jobs/liq_log.py. Запуск и импорт по старому имени работают как прежде."""
import project_paths
project_paths.shim(__name__, "screener/jobs/liq_log.py")
