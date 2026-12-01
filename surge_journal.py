"""Прокладка (01.12, рефакторинг): тело в bot/surge_journal.py. Запуск и импорт по старому имени работают как прежде."""
import project_paths
project_paths.shim(__name__, "bot/surge_journal.py")
