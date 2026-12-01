"""Прокладка (01.12, рефакторинг): тело в screener/sources/live_day.py. Запуск и импорт по старому имени работают как прежде."""
import project_paths
project_paths.shim(__name__, "screener/sources/live_day.py")
