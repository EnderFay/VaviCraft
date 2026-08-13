import os
import docker
from typing import Dict

class DockerOrchestrator:
    def __init__(self):
        import os
        try:
            # Временно убираем путь к конфигурациям Docker, чтобы он не читал config.json
            old_config_dir = os.environ.get('DOCKER_CONFIG')
            if 'DOCKER_CONFIG' in os.environ:
                del os.environ['DOCKER_CONFIG']
            
            # Подключаемся к Docker напрямую через стандартные системные каналы Windows
            # В Windows Docker Desktop всегда слушает именованный канал npipe:////./pipe/docker_engine
            self.client = docker.DockerClient(base_url='npipe:////./pipe/docker_engine')
            
            # Возвращаем переменную окружения на место, чтобы не ломать другие программы
            if old_config_dir:
                os.environ['DOCKER_CONFIG'] = old_config_dir
                
            print("[Docker]: Успешно подключено к Docker Engine напрямую через Pipe")
        except Exception as e:
            print(f"[Docker Error]: Не удалось подключиться к Docker Desktop: {e}")
            print("[Docker Error]: Убедитесь, что программа Docker Desktop запущена!")
            self.client = None


    def start_container(self, project_path: str, project_name: str) -> Dict[str, any]:
        """
        Берет папку с сайтом и запускает её внутри контейнера Nginx.
        Возвращает ID контейнера и порт, на котором запустился сайт.
        """
        if not self.client:
            raise RuntimeError("Docker-клиент не инициализирован. Запустите Docker Desktop!")

        # Превращаем относительный путь (generated_projects/...) в абсолютный (D:\Programming\...)
        # Docker требует только полные пути для монтирования папок
        absolute_project_path = os.path.abspath(project_path)
        
        # Генерируем уникальное и безопасное имя для контейнера Docker
        container_name = f"vavicraft_app_{project_name.lower()}_{os.path.basename(project_path)}"

        try:
            # Если контейнер с таким именем уже существует (например, от прошлых тестов), удаляем его
            try:
                old_container = self.client.containers.get(container_name)
                print(f"[Docker]: Перезапускаем контейнер {container_name}...")
                old_container.remove(force=True)
            except docker.errors.NotFound:
                pass

            print(f"[Docker]: Запускаем контейнер для папки: {absolute_project_path}")

            # Запускаем официальный, легкий образ Nginx (веб-сервер)
            # Мы прокидываем папку пользователя ВНУТРЬ контейнера Nginx (в папку /usr/share/nginx/html)
            # Флаг ports={'80/tcp': None} заставляет Docker автоматически выбрать любой СВОБОДНЫЙ порт на вашем ПК
            container = self.client.containers.run(
                image="nginx:alpine",
                name=container_name,
                volumes={
                    absolute_project_path: {
                        'bind': '/usr/share/nginx/html',
                        'mode': 'ro' # Read-Only (только для чтения, для безопасности)
                    }
                },
                ports={'80/tcp': None}, 
                detach=True # Запуск в фоновом режиме
            )

            # Обновляем данные контейнера, чтобы узнать, какой случайный порт ему выделила система
            container.reload()
            
            # Извлекаем порт, который привязался к порту 80 внутри контейнера
            assigned_port = container.ports['80/tcp'][0]['HostPort']
            
            print(f"[Docker]: Контейнер успешно запущен! ID: {container.short_id}. Порт: {assigned_port}")
            
            return {
                "container_id": container.id,
                "container_name": container_name,
                "port": int(assigned_port),
                "url": f"http://localhost:{assigned_port}"
            }

        except Exception as e:
            print(f"[Docker Error]: Ошибка при запуске контейнера: {e}")
            raise RuntimeError(f"Не удалось запустить сайт в Docker: {e}")
