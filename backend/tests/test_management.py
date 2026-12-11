import json
import shutil
import unittest
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
from unittest.mock import patch

import test_accounts
from app import storage
from app.services.ai_engine import GeneratedProject


class ManagementTests(unittest.TestCase):
    setUp = test_accounts.AccountTests.setUp
    register = test_accounts.AccountTests.register
    generate = test_accounts.AccountTests.generate

    def setup_project(self):
        self.register()
        self.stop = patch('app.api.projects.docker_orchestrator.stop_project').start()
        self.remove = patch('app.api.projects.docker_orchestrator.remove_project').start()
        self.engine.return_value = GeneratedProject(project_name='First',files={'index.html':'<html>first</html>'})
        first = self.generate()
        self.engine.return_value = GeneratedProject(project_name='Second',files={'index.html':'<html>second</html>'})
        second = self.generate(project_id=first['id'],model='second:model')
        return first,second

    def saved_paths(self,project):
        with storage.connection() as db:
            return [Path(row['disk_path']) for row in db.execute('SELECT disk_path FROM versions WHERE project_id=?',(project['id'],))]

    def test_rename_survives_generation_and_restore(self):
        first,project = self.setup_project()
        response=self.client.patch('/api/projects/'+project['id'],json={'name':'  Моё портфолио  '})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['name'],'Моё портфолио')
        result=self.generate(project_id=project['id'])
        self.assertEqual(result['name'],'Моё портфолио')
        result=self.client.post(f"/api/projects/{project['id']}/versions/{first['version']['id']}/restore")
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['name'],'Моё портфолио')
        self.assertEqual(self.client.patch('/api/projects/'+project['id'],json={'name':'   '}).status_code,422)
        self.assertEqual(self.engine.await_count,3)

    def test_stop_and_start_keep_files_history_and_current_version(self):
        _,project=self.setup_project()
        response=self.client.post('/api/projects/'+project['id']+'/stop')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['status'],'stopped')
        self.assertEqual(len(self.stop.call_args.args[1]),2)
        self.assertTrue(all(path.exists() for path in self.saved_paths(project)))
        detail=self.client.get('/api/projects/'+project['id']).json()
        self.assertEqual(detail['status'],'stopped')
        self.assertEqual(detail['messages'],project['messages'])
        self.restart.assert_not_called()
        response=self.client.post('/api/projects/'+project['id']+'/deploy')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['status'],'ready')
        self.assertEqual(response.json()['version']['id'],project['version']['id'])
        self.assertEqual(self.restart.call_args.kwargs['project_id'],project['id'])
        self.assertEqual(self.engine.await_count,2)

    def test_preview_does_not_activate_old_version(self):
        first,project=self.setup_project()
        response=self.client.post(f"/api/projects/{project['id']}/versions/{first['version']['id']}/preview")
        self.assertEqual(response.status_code,200,response.text)
        self.assertIn('url',response.json()['deployment'])
        current=self.client.get('/api/projects/'+project['id']).json()
        self.assertEqual(current['version']['id'],project['version']['id'])
        self.assertEqual(current['model'],'second:model')
        self.assertEqual(current['messages'],project['messages'])
        self.assertEqual(self.engine.await_count,2)

    def test_restore_changes_export_and_next_generation_context(self):
        first,project=self.setup_project()
        response=self.client.post(f"/api/projects/{project['id']}/versions/{first['version']['id']}/restore")
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['version']['id'],first['version']['id'])
        rows=self.client.get('/api/projects/'+project['id']+'/versions').json()['versions']
        self.assertEqual([row['number'] for row in rows],[2,1])
        self.assertFalse(rows[0]['is_active']); self.assertTrue(rows[1]['is_active'])
        with ZipFile(BytesIO(self.client.get('/api/projects/'+project['id']+'/download').content)) as archive:
            self.assertEqual(archive.read('index.html').decode(),'<html>first</html>')
        response=self.client.post('/api/projects/generate',json={'prompt':'Edit the restored version','project_id':project['id']})
        self.assertEqual(response.status_code,200,response.text)
        context=self.engine.call_args.args[1]
        self.assertEqual(json.loads(context[1]['content'])['files']['index.html'],'<html>first</html>')
        self.assertEqual(self.engine.call_args.kwargs['model'],'phi3:mini')
        self.assertEqual(len(self.client.get('/api/projects/'+project['id']+'/versions').json()['versions']),3)

    def test_download_specific_version_does_not_switch_active(self):
        first,project=self.setup_project()
        response=self.client.get(f"/api/projects/{project['id']}/download?version_id={first['version']['id']}")
        with ZipFile(BytesIO(response.content)) as archive:
            self.assertEqual(archive.read('index.html').decode(),'<html>first</html>')
        self.assertEqual(self.client.get('/api/projects/'+project['id']).json()['version']['id'],project['version']['id'])

    def test_restore_stopped_project_does_not_restart_containers(self):
        first,project=self.setup_project()
        self.client.post('/api/projects/'+project['id']+'/stop')
        response=self.client.post(f"/api/projects/{project['id']}/versions/{first['version']['id']}/restore")
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()['status'],'stopped')
        self.assertEqual(response.json()['version']['id'],first['version']['id'])
        self.restart.assert_not_called()

    def test_delete_requires_confirmation_and_keeps_other_projects(self):
        _,project=self.setup_project()
        other=self.generate()
        paths=self.saved_paths(project); other_paths=self.saved_paths(other)
        url='/api/projects/'+project['id']
        self.assertEqual(self.client.request('DELETE',url,json={'confirm':False}).status_code,422)
        self.assertEqual(self.client.request('DELETE',url,json={}).status_code,422)
        self.remove.assert_not_called()
        response=self.client.request('DELETE',url,json={'confirm':True})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.client.get(url).status_code,404)
        self.assertTrue(all(not path.exists() for path in paths))
        self.assertTrue(all(path.exists() for path in other_paths))
        self.assertEqual(self.client.get('/api/projects/'+other['id']).status_code,200)
        with storage.connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM messages WHERE project_id=?',(project['id'],)).fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM versions WHERE project_id=?',(project['id'],)).fetchone()[0],0)
        self.assertEqual(self.client.get('/api/auth/me').status_code,200)

    def test_delete_failure_keeps_recoverable_records_and_files(self):
        _,project=self.setup_project()
        self.remove.side_effect=RuntimeError('Docker offline')
        url='/api/projects/'+project['id']
        response=self.client.request('DELETE',url,json={'confirm':True})
        self.assertEqual(response.status_code,503)
        self.assertEqual(len(self.saved_paths(project)),2)
        self.assertTrue(all(path.exists() for path in self.saved_paths(project)))
        self.assertEqual(self.client.get(url).json()['status'],'failed')
        self.remove.side_effect=None
        self.assertEqual(self.client.request('DELETE',url,json={'confirm':True}).status_code,200)

    def test_delete_rejects_paths_outside_generated_root_before_touching_docker(self):
        _,project=self.setup_project()
        outside=Path(self.temp.name)/'outside'; outside.mkdir(); marker=outside/'keep.txt'; marker.write_text('keep')
        with storage.connection() as db:
            db.execute('UPDATE versions SET disk_path=? WHERE project_id=?',(str(outside),project['id']))
        response=self.client.request('DELETE','/api/projects/'+project['id'],json={'confirm':True})
        self.assertEqual(response.status_code,503)
        self.assertEqual(marker.read_text(),'keep')
        self.remove.assert_not_called()

    def test_operations_are_blocked_during_generation_start_and_delete(self):
        first,project=self.setup_project()
        base='/api/projects/'+project['id']
        for status in ('generating','starting','deleting'):
            with storage.connection() as db:
                db.execute('UPDATE projects SET status=? WHERE id=?',(status,project['id']))
            cases=[('PATCH',base,{'name':'New'}),('POST',base+'/stop',None),('POST',base+'/deploy',None),
                   ('DELETE',base,{'confirm':True}),('POST',base+f"/versions/{first['version']['id']}/restore",None)]
            for method,url,body in cases:
                with self.subTest(status=status,method=method,url=url):
                    self.assertEqual(self.client.request(method,url,**({'json':body} if body else {})).status_code,409)
        self.remove.assert_not_called(); self.stop.assert_not_called(); self.restart.assert_not_called()

    def test_foreign_project_and_foreign_version_operations_are_denied(self):
        first,project=self.setup_project(); other=self.generate()
        base='/api/projects/'+project['id']
        for action in ('preview','restore'):
            self.assertEqual(self.client.post(base+f"/versions/{other['version']['id']}/{action}").status_code,404)
        self.assertEqual(self.client.get(base+f"/download?version_id={other['version']['id']}").status_code,404)
        self.client.post('/api/auth/logout'); self.register('second@example.com')
        cases=[('PATCH',base,{'name':'Stolen'}),('DELETE',base,{'confirm':True}),('POST',base+'/stop',None),
               ('POST',base+'/deploy',None),('GET',base+'/versions',None),('POST',base+f"/versions/{first['version']['id']}/restore",None),
               ('POST',base+f"/versions/{first['version']['id']}/preview",None)]
        for method,url,body in cases:
            self.assertEqual(self.client.request(method,url,**({'json':body} if body else {})).status_code,404)
        self.remove.assert_not_called(); self.stop.assert_not_called(); self.restart.assert_not_called()

    def test_failed_restore_does_not_change_current_version(self):
        first,project=self.setup_project()
        self.restart.side_effect=RuntimeError('Docker offline')
        response=self.client.post(f"/api/projects/{project['id']}/versions/{first['version']['id']}/restore")
        self.assertEqual(response.status_code,503)
        current=self.client.get('/api/projects/'+project['id']).json()
        self.assertEqual(current['version']['id'],project['version']['id'])
        self.assertEqual(len(self.saved_paths(project)),2)

    def test_missing_directory_is_recreated_from_saved_files_without_ai(self):
        first,project=self.setup_project()
        path=self.saved_paths(project)[-1]
        self.assertTrue(path.resolve().is_relative_to(self.project_root.resolve()))
        shutil.rmtree(path)
        response=self.client.post('/api/projects/'+project['id']+'/deploy')
        self.assertEqual(response.status_code,200,response.text)
        paths=self.saved_paths(project)
        self.assertTrue(all(item.exists() for item in paths))
        self.assertNotIn(path,paths)
        self.assertEqual(self.engine.await_count,2)

    def test_additive_migration_restores_legacy_version_selection(self):
        _,project=self.setup_project()
        with storage.connection() as db:
            db.execute('ALTER TABLE projects DROP COLUMN active_version_id')
            db.execute('ALTER TABLE projects DROP COLUMN name_custom')
        storage.initialize(); storage.initialize()
        self.assertEqual(self.client.get('/api/projects/'+project['id']).json()['version']['id'],project['version']['id'])
        self.assertEqual(len(self.client.get('/api/projects/'+project['id']+'/versions').json()['versions']),2)
