"""Export saved text files without reading arbitrary paths from the host."""
from io import BytesIO
from pathlib import PurePosixPath, PureWindowsPath
from zipfile import ZIP_DEFLATED, ZipFile
from app.services.images import asset_entries


def project_archive(files: dict[str, str], assets=None) -> bytes:
    if not isinstance(files, dict) or not files or 'index.html' not in files or len(files) > 50:
        raise ValueError('В сохранённой версии нет корректного набора файлов сайта.')
    entries = {}
    total_size = 0
    for name, content in files.items():
        if not isinstance(name, str) or not isinstance(content, str):
            raise ValueError('Некорректный формат сохранённых файлов.')
        normalized = name.replace('\\', '/')
        path = PurePosixPath(normalized)
        if (not normalized or '\x00' in normalized or normalized.endswith('/') or path.is_absolute()
                or PureWindowsPath(name).drive or '..' in path.parts or ':' in normalized
                or str(path) == '.' or str(path) in entries):
            raise ValueError('Сохранённая версия содержит недопустимые пути файлов.')
        data = content.encode('utf-8')
        total_size += len(data)
        if total_size > 2_000_000:
            raise ValueError('Сохранённая версия превышает допустимый размер архива.')
        entries[str(path)] = data
    entries.update(asset_entries(assets or {}, entries))
    stream = BytesIO()
    with ZipFile(stream, 'w', compression=ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return stream.getvalue()
