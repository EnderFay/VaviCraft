"""Delete only validated generated-project directories."""
import shutil
from pathlib import Path

PROJECTS_ROOT = Path(__file__).resolve().parents[2] / 'generated_projects'


def deletion_paths(versions):
    root = PROJECTS_ROOT.resolve()
    result = set()
    for version in versions:
        original = Path(version['disk_path']).absolute()
        path = original.resolve()
        reparse = original.exists() and bool(getattr(original.lstat(),'st_file_attributes',0) & 0x400)
        if (path.parent != root or original.is_symlink() or reparse or len(path.name) != 32
                or any(char not in '0123456789abcdef' for char in path.name)):
            raise RuntimeError('Не удалось безопасно определить каталоги проекта. Данные не удалены.')
        result.add(path)
    return sorted(result)


def remove_project_files(paths):
    # Recheck resolved absolute targets immediately before each recursive removal.
    for path in paths:
        checked = deletion_paths([{'disk_path':str(path)}])[0]
        if checked.exists():
            shutil.rmtree(checked)
