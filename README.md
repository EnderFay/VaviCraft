# VaviCraft 

**VaviCraft** — это No-Code ИИ-платформа на Python для автоматической генерации, контейнеризации и мгновенного деплоя Full-Stack веб-приложений по обычному текстовому описанию

Проект вдохновлен архитектурой современных ИИ-оркестраторов (Yandex Vibecraft, Bolt.new) и построен на базе коммерчески востребованного и масштабируемого стека технологий.

## Технологический стек

- **Backend:** Python 3.11+, FastAPI (асинхронное API), Pydantic v2 (валидация данных), Pydantic-settings
- **AI Core:** OpenAI SDK / LiteLLM (интеграция с DeepSeek-Coder / GPT-4o через структурированный JSON Mode)
- **Infrastructure & DevOps:** Docker SDK для Python (динамическое управление контейнерами сайтов), Traefik (динамический Reverse Proxy и маршрутизация субдоменов), PostgreSQL + SQLAlchemy ORM (хранение метаданных и логов)
- **Frontend:** Next.js (React + TypeScript) — *в процессе разработки*

## Архитектура системы

Проект спроектирован с учетом микросервисного подхода и изоляции компонентов:
1. **API Server (FastAPI):** Принимает текстовые промты от пользователей, управляет бизнес-логикой и хранит метаданные в PostgreSQL.
2. **AI Engine:** Изолированный модуль, отвечающий за Prompt Engineering и взаимодействие с LLM. Требует от модели строгий структурированный ответ со спецификацией файлов проекта.
3. **Container Orchestrator:** Python-модуль на базе Docker SDK, который на лету собирает изолированные веб-серверы для сгенерированного кода пользователей.
4. **Traffic Router (Traefik):** Автоматически подхватывает новые Docker-контейнеры и проксирует их на динамические субдомены вида `site-id.vavicraft.local`.

## Как запустить локально (Разработка бэкенда)

### 1. Клонирование репозитория
```bash
git clone https://github.com
cd VaviCraft/backend
```

### 2. Настройка виртуального окружения
```bash
python -m venv venv
# Для Windows (PowerShell):
.\venv\Scripts\activate
# Для Linux/macOS:
source venv/bin/activate
```

### 3. Установка зависимостей
```bash
pip install -r requirements.txt
```

### 4. Настройка переменных окружения
Создайте файл `.env` в папке `backend/` на основе шаблона:
```bash
cp .env.example .env
```
Заполните ваш `DEEPSEEK_API_KEY` в файле `.env`.

### 5. Запуск сервера разработки
```bash
uvicorn app.main:app --reload
```
После запуска интерактивная документация API (Swagger) будет доступна по адресу: http://127.0.0
