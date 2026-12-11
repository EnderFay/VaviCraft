"""Local version comparisons and safe creation of static source files."""
import difflib
import html
import re
from pathlib import PurePosixPath
from urllib.parse import unquote
from app.services.images import portable_path


def new_file(name, files, assets):
    if (not re.fullmatch(r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.(?:html?|css|js)', name)
            or any(re.fullmatch(r'(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?',part,re.I) for part in name.split('/'))):
        raise ValueError('Укажите относительный путь HTML, CSS или JS: латинские буквы, цифры, дефис, подчёркивание и папки через /.')
    ensure_file_slot(name, files, assets)
    if name.lower().endswith(('.html','.htm')):
        title=html.escape(PurePosixPath(name).stem)
        return f'<!doctype html>\n<html lang="ru">\n<head>\n  <meta charset="UTF-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1">\n  <title>{title}</title>\n</head>\n<body>\n  <h1>{title}</h1>\n</body>\n</html>\n'
    return '/* Стили страницы */\n' if name.endswith('.css') else '// JavaScript страницы\n'


def ensure_file_slot(name, files, assets):
    portable_path(name)
    lower=name.casefold()
    for existing in [*files,*assets]:
        path=str(PurePosixPath(existing.replace('\\','/'))).casefold()
        if lower==path or lower.startswith(path+'/') or path.startswith(lower+'/'):
            raise ValueError('Такой файл или конфликтующий путь уже существует.')
    if len(files)>=50:
        raise ValueError('В проекте допускается до 50 текстовых файлов.')


def image_references(files, path):
    # Conservative warning also catches inline CSS, srcset and literal JS URLs.
    basename=PurePosixPath(path).name
    return [name for name,content in files.items() if basename in unquote(html.unescape(content))]


def compare_versions(before, after):
    changes=[]
    for name in sorted(before['files'].keys() | after['files'].keys()):
        old=before['files'].get(name);new=after['files'].get(name)
        if old==new:continue
        # Bound work on minified, large files; no code is executed by comparison.
        if len((old or '').encode())+len((new or '').encode())>200_000:
            diff='Файл слишком велик для построчного сравнения. Откройте исходники соответствующей версии.'
        else:
            lines=difflib.unified_diff((old or '').splitlines(),(new or '').splitlines(),fromfile='до/'+name,tofile='после/'+name,n=3,lineterm='')
            diff='\n'.join(lines)
            if len(diff)>60_000:diff=diff[:60_000]+'\n… Сравнение сокращено.'
        changes.append({'path':name,'kind':'added' if old is None else 'deleted' if new is None else 'modified','diff':diff})
    assets=[];old_assets=before.get('assets',{});new_assets=after.get('assets',{})
    for name in sorted(old_assets.keys() | new_assets.keys()):
        if old_assets.get(name)!=new_assets.get(name):
            assets.append({'path':name,'kind':'added' if name not in old_assets else 'deleted' if name not in new_assets else 'modified'})
    return {'files':changes,'images':assets}
