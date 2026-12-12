"""Запуск системы «СпортПлан МУИВ» одной командой: python main.py

Скрипт применяет миграции к базе db.sqlite3 (если нужно) и запускает
встроенный веб-сервер Django на http://127.0.0.1:8000/."""
import os
import sys


def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'sportplan.settings')
    from django.core.management import execute_from_command_line
    # Миграции: создают недостающие таблицы, существующие данные не трогают
    execute_from_command_line([sys.argv[0], 'migrate', '--noinput'])
    port = sys.argv[1] if len(sys.argv) > 1 else '8000'
    execute_from_command_line([sys.argv[0], 'runserver', f'127.0.0.1:{port}'])


if __name__ == '__main__':
    main()
