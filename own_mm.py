"""Прокладка (01.12, рефакторинг): тело в bot/own_mm.py. Запуск и импорт по старому имени работают как прежде."""
import project_paths
project_paths.shim(__name__, "bot/own_mm.py")
