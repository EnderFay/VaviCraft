import os
import time
import json
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen
import docker

class DockerOrchestrator:
    def __init__(self):
        self.client = None

    def _connect(self):
        try:
            if self.client is None:
                self.client = (docker.DockerClient(base_url='npipe:////./pipe/docker_engine')
                               if os.name == 'nt' and not os.environ.get('DOCKER_HOST') else docker.from_env())
            self.client.ping()
        except Exception as error:
            self.client = None
            raise RuntimeError('Docker недоступен. Запустите Docker Desktop.') from error

    @staticmethod
    def _verify_container(container, expected_names, project_id):
        labels = container.labels or {}
        if (labels.get('vavicraft.managed') != 'true' or container.name not in expected_names
                or labels.get('vavicraft.project_id',project_id) != project_id):
            raise RuntimeError('Контейнер не принадлежит этому проекту. Операция отменена.')

    def ensure_container(self, project_path: str, project_name: str, stored_deployment: str | None, project_id=None) -> dict:
        self._connect()
        expected = f'vavicraft_app_{Path(project_path).name}'
        info = json.loads(stored_deployment) if stored_deployment else {}
        references = [ref for ref in (info.get('container_id'),expected) if ref]
        for reference in references:
            try:
                container = self.client.containers.get(reference)
                if project_id:
                    self._verify_container(container,{expected},project_id)
                container.reload()
                if container.status != 'running':
                    if container.status == 'paused':
                        container.unpause()
                    else:
                        container.start()
                    container.reload()
                port = int(container.ports['80/tcp'][0]['HostPort'])
                return {**info,'container_id':container.id,'container_name':container.name,'port':port,'url':f'http://localhost:{port}'}
            except docker.errors.NotFound:
                continue
            except docker.errors.DockerException as error:
                raise RuntimeError('Не удалось запустить сохранённый контейнер.') from error
        return self.start_container(project_path,project_name,**({'project_id':project_id} if project_id else {}))

    def _project_containers(self, project_id, versions):
        self._connect()
        expected_names = {f"vavicraft_app_{Path(version['disk_path']).name}" for version in versions}
        references = set(expected_names)
        for version in versions:
            if version.get('deployment'):
                info = json.loads(version['deployment'])
                if info.get('container_id'):
                    references.add(info['container_id'])
        containers = {}
        try:
            for reference in references:
                try:
                    container = self.client.containers.get(reference)
                except docker.errors.NotFound:
                    continue
                self._verify_container(container,expected_names,project_id)
                containers[container.id] = container
        except docker.errors.DockerException as error:
            raise RuntimeError('Не удалось проверить контейнеры проекта.') from error
        return list(containers.values())

    def stop_project(self, project_id, versions):
        if not versions:
            return
        try:
            for container in self._project_containers(project_id,versions):
                container.reload()
                if container.status == 'paused':
                    container.unpause()
                if container.status not in ('exited','created','dead'):
                    container.stop(timeout=10)
        except docker.errors.DockerException as error:
            raise RuntimeError('Не удалось остановить все контейнеры проекта. Повторите операцию.') from error

    def remove_project(self, project_id, versions):
        if not versions:
            return
        try:
            for container in self._project_containers(project_id,versions):
                try:
                    container.remove(force=True)
                except docker.errors.NotFound:
                    pass
        except docker.errors.DockerException as error:
            raise RuntimeError('Не удалось удалить все контейнеры проекта. Данные проекта сохранены.') from error

    def start_container(self, project_path: str, project_name: str, project_id=None) -> dict:
        self._connect()
        container = None
        try:
            container = self.client.containers.run(
                image='nginx:alpine', name=f'vavicraft_app_{Path(project_path).name}',
                volumes={str(Path(project_path).resolve()): {'bind': '/usr/share/nginx/html', 'mode': 'ro'}},
                ports={'80/tcp': ('127.0.0.1', None)}, detach=True,
                security_opt=['no-new-privileges:true'], pids_limit=128,
                labels={'vavicraft.managed':'true', **({'vavicraft.project_id':project_id} if project_id else {})}, mem_limit='128m', nano_cpus=500_000_000)
            container.reload()
            port = int(container.ports['80/tcp'][0]['HostPort'])
            url = f'http://localhost:{port}'
            for attempt in range(20):
                try:
                    with urlopen(f'http://127.0.0.1:{port}', timeout=1) as response:
                        if response.status == 200:
                            return {'container_id': container.id, 'container_name': container.name, 'port': port, 'url': url}
                except (URLError, OSError):
                    pass
                time.sleep(.25)
            raise RuntimeError('Контейнер запущен, но сайт не отвечает. Проверьте логи Docker.')
        except Exception as error:
            if container is not None:
                try:
                    container.remove(force=True)
                except docker.errors.DockerException:
                    pass
            if isinstance(error, RuntimeError):
                raise
            raise RuntimeError('Не удалось запустить сайт. Проверьте Docker и наличие образа nginx:alpine.') from error
