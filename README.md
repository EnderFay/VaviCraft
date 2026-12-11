# VaviCraft

VaviCraft создаёт статические сайты на HTML, CSS и JavaScript по текстовому описанию. Опишите идею в чате, откройте результат в предпросмотре и доработайте его в редакторе.

## Скриншоты

![Чат, предпросмотр сайта и редактор кода VaviCraft](docs/workspace-redesign.png)

<details>
<summary>Мобильный интерфейс</summary>

![Предпросмотр сайта и панель инструментов на узком экране](docs/mobile-preview.png)

</details>

## Возможности

- Генерация и доработка сайтов через Ollama или GigaChat.
- Предпросмотр для компьютера и телефона, визуальное редактирование и работа с исходным кодом.
- Управление страницами и изображениями, библиотека блоков.
- Аккаунты, сохранённые проекты, история версий, отмена и повтор правок.
- Импорт и экспорт сайтов в ZIP.

## Запуск на Windows

Понадобятся Python 3.11 или новее, PowerShell и Docker Desktop в режиме Linux containers.

1. Запустите Docker Desktop. Откройте корень репозитория в PowerShell и выполните команды.

   ```powershell
   docker pull nginx:alpine
   cd backend
   if (!(Test-Path .\venv\Scripts\python.exe)) { python -m venv venv }
   .\venv\Scripts\python.exe -m pip install -r requirements.txt
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   cd ..
   ```

2. Выберите режим в `backend/.env`.

   - **Демо.** Установите `DEMO_MODE=true`, чтобы попробовать редактор без подключения ИИ.
   - **Ollama.** Оставьте `DEMO_MODE=false`, запустите Ollama и скачайте модель командой `ollama pull phi3:mini`. Можно выбрать другую установленную модель в интерфейсе.
   - **GigaChat.** Оставьте `DEMO_MODE=false` и укажите ключ авторизации в `GIGACHAT_CREDENTIALS`. Затем выберите GigaChat в интерфейсе.

3. Запустите приложение из корня репозитория.

   ```powershell
   .\Start-VaviCraft.ps1
   ```

   Откройте [VaviCraft](http://127.0.0.1:8000/app/), зарегистрируйтесь и введите в чате описание сайта.
