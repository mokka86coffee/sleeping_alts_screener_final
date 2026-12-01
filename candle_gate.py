"""Прокладка (01.12, рефакторинг): тело в core/candle_gate.py. Запуск и импорт по старому имени работают как прежде."""
import project_paths
project_paths.shim(__name__, "core/candle_gate.py")
