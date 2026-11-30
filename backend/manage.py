#!/usr/bin/env python
"""Django 관리 명령. 예: python manage.py runserver 127.0.0.1:8000"""
import os
import sys


def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'needle_api.settings')
    from django.core.management import execute_from_command_line
    execute_from_command_line(sys.argv)


if __name__ == '__main__':
    main()
