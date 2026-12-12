"""Export saved text files without reading arbitrary paths from the host."""
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile
from app.services.images import asset_entries, source_entries


def project_archive(files: dict[str, str], assets=None) -> bytes:
    entries = source_entries(files)
    entries.update(asset_entries(assets or {}, entries))
    stream = BytesIO()
    with ZipFile(stream, 'w', compression=ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return stream.getvalue()
