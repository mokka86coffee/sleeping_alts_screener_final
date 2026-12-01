"""Прокладка (01.12, рефакторинг): тело в screener/jobs/lab_scan.py. Запуск и импорт по старому имени работают как прежде."""
import project_paths
project_paths.shim(__name__, "screener/jobs/lab_scan.py")
