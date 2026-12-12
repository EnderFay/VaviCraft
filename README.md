# VaviCraft

VaviCraft — локальный конструктор сайтов на HTML, CSS и JavaScript. Опишите идею в чате или выберите готовый шаблон, отредактируйте сайт и скачайте его в ZIP.

## Скриншоты

![Стартовый экран VaviCraft с чатом и четырьмя шаблонами](docs/studio-gallery.png)

<details>
<summary>Визуальный редактор</summary>

![Редактирование сайта на основе шаблона «Север»](docs/studio-editor.png)

</details>

<details>
<summary>Мобильный интерфейс</summary>

![Чат и галерея шаблонов на узком экране](docs/mobile-preview.png)

</details>

## Возможности

- Четыре шаблона без ИИ или генерация сайта через Ollama и GigaChat.
- Визуальный редактор, исходный код и поиск команд через `Ctrl + K`.
- Предпросмотр для компьютера, планшета и телефона (`Alt + 1/2/3`). Нажмите на ширину в пикселях, чтобы задать свою.
- Управление страницами и изображениями, библиотека блоков.
- Поиск по своим проектам, история версий, отмена и повтор правок.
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

   Откройте [VaviCraft](http://127.0.0.1:8000/app/), зарегистрируйтесь и выберите шаблон или введите в чате описание сайта. Для создания проекта из шаблона ключи и модели не нужны.
