"""Versioned raster assets. Base64 is storage/transport only, never AI context."""
import base64
import binascii
import re
from pathlib import PurePosixPath

MAX_IMAGE_BYTES = 5_000_000
MAX_ASSET_BYTES = 20_000_000
MAX_IMAGES = 50
MIME_TYPES = {'png': 'image/png', 'jpg': 'image/jpeg', 'gif': 'image/gif', 'webp': 'image/webp'}


def portable_path(name):
    parts = name.split('/')
    if (len(name) > 240 or any(
        not part or part in ('.', '..') or part[-1:] in (' ', '.') or part.startswith('.')
        or re.search(r'[\x00-\x1f\x7f<>:"\\|?*#%]', part)
        or re.match(r'^(con|conin\$|conout\$|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(?:\.|$)', part, re.I)
        for part in parts
    )):
        raise ValueError('Архив или проект содержит недопустимый путь файла.')
    return name


def source_entries(files):
    """Use one portable file layout for saved versions and their ZIP exports."""
    if not isinstance(files, dict) or 'index.html' not in files or len(files) > 50:
        raise ValueError('Нужен index.html и не более 50 исходных файлов.')
    entries = {}
    occupied = set()
    total = 0
    for name, content in files.items():
        if not isinstance(name, str) or not isinstance(content, str):
            raise ValueError('Некорректный формат исходных файлов.')
        normalized = portable_path(name.replace('\\', '/'))
        key = normalized.casefold()
        if any(key == other or key.startswith(other + '/') or other.startswith(key + '/') for other in occupied):
            raise ValueError('Имена файлов или папок совпадают.')
        data = content.encode('utf-8')
        total += len(data)
        if total > 2_000_000:
            raise ValueError('Размер исходников превышает 2 МБ.')
        occupied.add(key)
        entries[normalized] = data
    return entries


def image_extension(name):
    suffix = PurePosixPath(name).suffix.lower().lstrip('.')
    if suffix == 'jpeg':
        return 'jpg'
    return suffix if suffix in MIME_TYPES else None


def decode_image(encoded):
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
        raise ValueError('Изображение превышает 5 МБ.')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError('Не удалось прочитать изображение.') from error
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError('Изображение пустое или превышает 5 МБ.')
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        extension = 'png'
    elif raw.startswith(b'\xff\xd8\xff'):
        extension = 'jpg'
    elif raw.startswith((b'GIF87a', b'GIF89a')):
        extension = 'gif'
    elif raw.startswith(b'RIFF') and raw[8:12] == b'WEBP':
        extension = 'webp'
    else:
        raise ValueError('Поддерживаются только PNG, JPEG, GIF и WebP.')
    return raw, extension


def asset_entries(assets, files=()):
    if len(assets) > MAX_IMAGES:
        raise ValueError('В проекте допускается до 50 изображений.')
    occupied = {str(PurePosixPath(name.replace('\\', '/'))).casefold() for name in files}
    result = {}
    for name, encoded in assets.items():
        path = PurePosixPath(portable_path(name).casefold())
        if path.as_posix() in occupied or any(parent.as_posix() in occupied for parent in path.parents) or any(
            existing.startswith(path.as_posix() + '/') for existing in occupied
        ):
            raise ValueError('Недопустимый путь изображения или совпадение с исходным файлом.')
        raw, extension = decode_image(encoded)
        if image_extension(name) != extension:
            raise ValueError('Формат изображения не соответствует расширению.')
        result[name] = raw
        occupied.add(path.as_posix())
    if sum(map(len, result.values())) > MAX_ASSET_BYTES:
        raise ValueError('Общий размер изображений превышает 20 МБ.')
    return result


def model_context(saved):
    data = dict(saved)
    assets = data.pop('assets', {})
    if assets:
        data['available_images'] = list(assets)
    return data
