"""Прокладка (01.12, рефакторинг): тело в screener/jobs/oi_types.py. Запуск и импорт по старому имени работают как прежде."""
import project_paths
project_paths.shim(__name__, "screener/jobs/oi_types.py")
