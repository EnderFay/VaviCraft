import unittest
from io import BytesIO
from zipfile import ZipFile
from app.services.archive import project_archive


class ArchiveTests(unittest.TestCase):
    def test_paths_are_portable(self):
        with ZipFile(BytesIO(project_archive({'index.html':'ok', 'css\\main.css':'body{}'}))) as archive:
            self.assertEqual(set(archive.namelist()), {'index.html','css/main.css'})

    def test_unsafe_paths_are_rejected(self):
        for name in ('../x','/absolute','C:\\outside','\\\\server\\file','css/../../x','file:stream','bad\x00name','folder/'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                project_archive({'index.html':'ok',name:'bad'})

    def test_collisions_after_normalization_are_rejected(self):
        with self.assertRaises(ValueError):
            project_archive({'index.html':'ok','css\\main.css':'one','css/main.css':'two'})

    def test_missing_files_and_oversize_exports_are_rejected(self):
        for files in ({}, {'style.css':'x'}, {'index.html':42}, {'index.html':'x'*2_000_001}):
            with self.assertRaises(ValueError):
                project_archive(files)
