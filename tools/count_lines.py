"""Подсчет логических строк собственного кода проекта (py, html, css, js).

Не учитываются: пустые строки, комментарии, строки документации,
миграции, сторонние библиотеки (static/vendor), загруженные файлы."""
import os
import sys

SKIP = ('.git', 'migrations', 'vendor', 'media', '__pycache__', 'staticfiles', 'venv')


def count_file(path, ext):
    n, in_doc, in_comment = 0, False, False
    for line in open(path, encoding='utf-8'):
        s = line.strip()
        if not s:
            continue
        if ext == '.py':
            if s.startswith('#'):
                continue
            if in_doc:
                in_doc = '"""' not in s
                continue
            if s.startswith('"""'):
                in_doc = s.count('"""') == 1
                continue
        elif ext in ('.css', '.js'):
            if in_comment:
                in_comment = '*/' not in s
                continue
            if s.startswith('/*'):
                in_comment = '*/' not in s
                continue
            if s.startswith('//'):
                continue
        elif s.startswith('{% comment'):
            continue
        n += 1
    return n


def main(root='.'):
    totals = {}
    for folder, dirs, files in os.walk(root):
        if any(part in folder for part in SKIP):
            continue
        for name in files:
            ext = os.path.splitext(name)[1]
            if ext in ('.py', '.html', '.css', '.js'):
                totals[ext] = totals.get(ext, 0) + count_file(os.path.join(folder, name), ext)
    for ext, n in sorted(totals.items()):
        print(f'{ext:6} {n}')
    print(f'Всего  {sum(totals.values())}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '.')
