"""Read a static site ZIP into the same version format used by the editor."""
import base64
from io import BytesIO
import stat
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

from app.services.images import MAX_ASSET_BYTES, MAX_IMAGE_BYTES, asset_entries, image_extension, portable_path

MAX_ZIP_BYTES = 25_000_000
TEXT_EXTENSIONS = {'.html', '.htm', '.css', '.js', '.mjs', '.json', '.txt', '.svg', '.webmanifest', '.xml', '.map'}


def import_site(content):
    if len(content) > MAX_ZIP_BYTES:
        raise ValueError('ZIP превышает 25 МБ.')
    try:
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > 300:
                raise ValueError('В ZIP слишком много записей (максимум 300 с папками).')
            files = {}
            for entry in entries:
                name = portable_path(entry.orig_filename.rstrip('/') if entry.is_dir() else entry.orig_filename)
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if mode not in (0, stat.S_IFREG, stat.S_IFDIR) or entry.flag_bits & 1:
                    raise ValueError('ZIP содержит ссылку, специальный или зашифрованный файл.')
                if entry.is_dir():
                    continue
                if entry.compress_type not in (ZIP_DEFLATED, ZIP_STORED):
                    raise ValueError('В ZIP используется неподдерживаемый метод сжатия.')
                key = name.casefold()
                if key in files:
                    raise ValueError('В ZIP есть повторяющиеся имена файлов.')
                files[key] = (name, entry)
            if 'index.html' not in {name for name, _ in files.values()}:
                roots = {name.split('/')[0] for name, _ in files.values()}
                if (len(roots) != 1 or any('/' not in name for name, _ in files.values())
                        or not any(name.count('/') == 1 and name.endswith('/index.html') for name, _ in files.values())):
                    raise ValueError('Нужен index.html в корне ZIP или в одной общей папке.')
                files = {key.split('/', 1)[1]: (name.split('/', 1)[1], entry) for key, (name, entry) in files.items()}
            if any(parent.as_posix() in files for key in files for parent in PurePosixPath(key).parents):
                raise ValueError('В ZIP файл и папка используют один путь.')
            sources, assets = {}, {}
            text_size = image_size = 0
            for name, entry in files.values():
                suffix = PurePosixPath(name).suffix.lower()
                if image_extension(name):
                    image_size += entry.file_size
                    if entry.file_size > MAX_IMAGE_BYTES or image_size > MAX_ASSET_BYTES or len(assets) >= 50:
                        raise ValueError('В ZIP превышен лимит изображений (до 50, 5 МБ на файл, 20 МБ всего).')
                    assets[name] = base64.b64encode(archive.read(entry)).decode('ascii')
                elif suffix in TEXT_EXTENSIONS:
                    text_size += entry.file_size
                    if text_size > 2_000_000 or len(sources) >= 50:
                        raise ValueError('В ZIP превышен лимит исходников (до 50 файлов и 2 МБ).')
                    try:
                        sources[name] = archive.read(entry).decode('utf-8-sig')
                    except UnicodeError as error:
                        raise ValueError(f'Файл «{name}» должен быть в UTF-8.') from error
                else:
                    raise ValueError(f'Формат файла «{name}» не поддерживается.')
            asset_entries(assets, sources)
            return sources, assets
    except (BadZipFile, NotImplementedError, RuntimeError, OSError) as error:
        raise ValueError('Не удалось прочитать ZIP. Проверьте архив и попробуйте снова.') from error
