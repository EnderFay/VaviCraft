import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import docker
from app.services.docker_ops import DockerOrchestrator
from app.services.project_resources import deletion_paths, remove_project_files


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.project='test-project-owner'
        self.orchestrator=DockerOrchestrator()
        self.orchestrator.client=MagicMock()

    def containers(self,foreign=False):
        versions=[]; items={}; containers=[]
        for index in (1,2):
            folder=str(index)*32
            item=MagicMock()
            item.id=f'id{index}'; item.name=f'vavicraft_app_{folder}'; item.status='running'
            item.labels={'vavicraft.managed':'true'}
            if index==2:
                item.labels['vavicraft.project_id']='another-project' if foreign else self.project
            items[item.id]=items[item.name]=item
            versions.append({'disk_path':str(Path(folder).resolve()),'deployment':json.dumps({'container_id':item.id})})
            containers.append(item)
        def get(reference):
            if reference not in items:
                raise docker.errors.NotFound('missing')
            return items[reference]
        self.orchestrator.client.containers.get.side_effect=get
        return versions,containers

    def test_stop_covers_all_versions_and_deduplicates_ids_and_names(self):
        versions,containers=self.containers()
        self.orchestrator.stop_project(self.project,versions)
        for container in containers:
            container.stop.assert_called_once_with(timeout=10)
            container.remove.assert_not_called()

    def test_delete_checks_all_ownership_before_removing_anything(self):
        versions,containers=self.containers(foreign=True)
        with self.assertRaisesRegex(RuntimeError,'не принадлежит'):
            self.orchestrator.remove_project(self.project,versions)
        for container in containers:
            container.remove.assert_not_called()

    def test_delete_removes_only_the_recorded_managed_containers(self):
        versions,containers=self.containers()
        self.orchestrator.remove_project(self.project,versions)
        for container in containers:
            container.remove.assert_called_once_with(force=True)
        self.orchestrator.client.containers.list.assert_not_called()

    def test_empty_project_cleanup_needs_no_docker(self):
        self.orchestrator.client=None
        with patch('app.services.docker_ops.docker.DockerClient') as client:
            self.orchestrator.remove_project(self.project,[])
            client.assert_not_called()

    def test_unmanaged_container_cannot_be_started_as_project(self):
        item=MagicMock(); item.name='vavicraft_app_test'; item.labels={}
        self.orchestrator.client.containers.get.return_value=item
        with self.assertRaisesRegex(RuntimeError,'не принадлежит'):
            self.orchestrator.ensure_container('test','name',None,project_id=self.project)
        item.start.assert_not_called()

    def test_files_cleanup_is_scoped_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as temp, patch('app.services.project_resources.PROJECTS_ROOT',Path(temp)):
            first=Path(temp)/('a'*32); second=Path(temp)/('b'*32)
            first.mkdir(); second.mkdir(); (first/'index.html').write_text('first'); (second/'index.html').write_text('second')
            paths=deletion_paths([{'disk_path':str(first)},{'disk_path':str(first)}])
            self.assertEqual(paths,[first.resolve()])
            remove_project_files(paths)
            self.assertFalse(first.exists()); self.assertTrue(second.exists())

    def test_root_outside_and_nested_targets_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp, patch('app.services.project_resources.PROJECTS_ROOT',Path(temp)):
            for target in (Path(temp),Path(temp).parent,Path(temp)/'unexpected',Path(temp)/('a'*32)/'nested'):
                with self.subTest(target=target),self.assertRaises(RuntimeError):
                    deletion_paths([{'disk_path':str(target)}])
