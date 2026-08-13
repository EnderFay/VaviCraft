import os
import asyncio
from pydantic import BaseModel, Field
from typing import Dict

# Строгая схема ответа, которую ожидает наша платформа
class GeneratedProject(BaseModel):
    project_name: str = Field(description="Название создаваемого веб-приложения")
    files: Dict[str, str] = Field(
        description="Словарь файлов. Ключ: имя файла, значение: код файла"
    )

class AIEngine:
    def __init__(self):
        print("[AI Engine]: Запущен в режиме локального тестирования (MOCK MODE)")

    async def generate_code(self, user_prompt: str) -> GeneratedProject:
        """Имитирует работу ИИ и бесплатно возвращает структуру сайта"""
        print(f"[AI Engine MOCK]: Получен промт: '{user_prompt}'. Думаю...")
        
        # Имитируем двухсекундную задержку сети
        await asyncio.sleep(2)
        
        # Шаблон генерируемого сайта
        mock_html = """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>VaviCraft App</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
            color: white;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            height: 100vh;
            margin: 0;
        }
        .card {
            background: rgba(255, 255, 255, 0.1);
            padding: 30px;
            border-radius: 15px;
            backdrop-filter: blur(10px);
            box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.3);
            text-align: center;
            border: 1px solid rgba(255, 255, 255, 0.2);
        }
        button {
            background: #ff4757;
            color: white;
            border: none;
            padding: 12px 24px;
            font-size: 16px;
            border-radius: 25px;
            cursor: pointer;
            transition: 0.3s;
        }
        button:hover {
            background: #ff6b81;
            transform: scale(1.05);
        }
    </style>
</head>
<body>
    <div class="card">
        <h1>🚀 Сгенерировано в VaviCraft</h1>
        <p>Ваша идея успешно превратилась в изолированное приложение!</p>
        <p><strong>Ваш промт:</strong> <span id="prompt-text"></span></p>
        <button onclick="celebrate()">Нажми меня</button>
    </div>
    <script>
        document.getElementById('prompt-text').innerText = "MOCK_PROMPT_PLACEHOLDER";
        function celebrate() {
            alert('Поздравляем! Веб-сервер Docker полностью автономен и работает!');
        }
    </script>
</body>
</html>
"""
        # Динамически вставляем промт пользователя в HTML-страницу
        final_html = mock_html.replace("MOCK_PROMPT_PLACEHOLDER", user_prompt)

        return GeneratedProject(
            project_name="VaviCraft_Generated_App",
            files={"index.html": final_html}
        )

    def save_project_to_disk(self, project: GeneratedProject, base_dir: str = "generated_projects") -> str:
        """Физически создает папки и файлы на диске вашего ПК"""
        # Превращаем имя проекта в безопасное имя папки
        safe_name = "".join([c if c.isalnum() else "_" for c in project.project_name]).lower()
        project_path = os.path.join(base_dir, safe_name)
        os.makedirs(project_path, exist_ok=True)
        
        # Раскладываем файлы из словаря на диск
        for file_name, file_content in project.files.items():
            clean_file_name = os.path.basename(file_name)
            file_path = os.path.join(project_path, clean_file_name)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(file_content)
                
        print(f"[AI Engine]: Проект сохранен на диск: {project_path}")
        return project_path
