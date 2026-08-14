import os
import json
from openai import OpenAI
from pydantic import BaseModel, Field
from typing import Dict
from app.config import settings

class GeneratedProject(BaseModel):
    project_name: str = Field(description="Название создаваемого веб-приложения")
    files: Dict[str, str] = Field(
        description="Словарь файлов. Ключ: имя файла, значение: полный код файла"
    )

class AIEngine:
    def __init__(self):
        # Подключаемся к бесплатному шлюзу Hugging Face
        self.client = OpenAI(
            api_key=settings.DEEPSEEK_API_KEY,
            base_url=settings.BASE_URL
        )
        
        # Системный промт с принудительной инструкцией выдачи JSON для открытых моделей
        self.system_prompt = (
            "Ты — ведущий Full-Stack разработчик в No-Code платформе VaviCraft.\n"
            "Твоя задача — создавать небольшие, рабочие веб-страницы по описанию.\n"
            "Генерируй только HTML, CSS, JS.\n"
            "Ты ОБЯЗАН отвечать строго в формате JSON по следующей схеме:\n"
            '{"project_name": "имя", "files": {"index.html": "код страницы"}}\n'
            "Не пиши никаких текстов, вступлений и пояснений. Только валидный JSON."
        )

    async def generate_code(self, user_prompt: str) -> GeneratedProject:
        """Отправляет запрос к Ollama и динамически адаптируется под формат ответа (JSON или прямой HTML)"""
        try:
            print(f"[AI Engine]: Отправляю запрос к ЛОКАЛЬНОЙ модели Ollama (phi3:mini)...")
            
            response = self.client.chat.completions.create(
                model="phi3:mini",
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": f"Создай приложение по описанию: {user_prompt}"}
                ],
                temperature=0.1
            )
            
            # Универсальное извлечение текста
            if isinstance(response, str):
                raw_json = response.strip()
            elif hasattr(response, 'choices') and response.choices:
                raw_json = response.choices[0].message.content.strip()
            else:
                try:
                    raw_json = response.message.content.strip()
                except:
                    raw_json = str(response).strip()
            
            print(f"[AI Engine Debug]: Текст ответа от ИИ успешно извлечен.")
            
            # АДАПТИВНЫЙ ХАК: Если модель проигнорировала JSON и выдала сразу чистый HTML код страницы
            raw_json_lowercase = raw_json.lower()
            if raw_json_lowercase.startswith("<!doctype") or "<html" in raw_json_lowercase:
                print("[AI Engine Adaptive]: Модель выдала прямой HTML вместо JSON. Упаковываю автоматически...")
                return GeneratedProject(
                    project_name="VaviCraft_Direct_HTML_App",
                    files={"index.html": raw_json} # Сами создаем правильную структуру проекта
                )

            # Если модель всё же попыталась выдать JSON в маркдаун-тегах, очищаем их
            if "```json" in raw_json:
                raw_json = raw_json.split("```json")[1].split("```")[0].strip()
            elif "```" in raw_json:
                raw_json = raw_json.split("```")[1].split("```")[0].strip()

            project_data = json.loads(raw_json)
            return GeneratedProject(**project_data)
            
        except Exception as e:
            print(f"[AI Engine Fallback]: Ошибка парсинга ({e}). Выдаю автономный шаблон...")
            
            mock_html = f"""<!DOCTYPE html>
<html lang="ru">
<head><meta charset="UTF-8"><title>VaviCraft App</title></head>
<body style="background:#0f172a;color:white;font-family:sans-serif;display:flex;justify-content:center;align-items:center;height:100vh;">
    <div style="text-align:center;background:#1e293b;padding:30px;border-radius:10px;">
        <h1 style="color:#38bdf8;">🚀 VaviCraft: Автономный режим</h1>
        <p><strong>Ваш промт:</strong> {user_prompt}</p>
    </div>
</body>
</html>"""
            return GeneratedProject(
                project_name="VaviCraft_Autonomous_App",
                files={"index.html": mock_html}
            )






    def save_project_to_disk(self, project: GeneratedProject, base_dir: str = "generated_projects") -> str:
        """Создает папки и файлы на диске вашего ПК"""
        safe_name = "".join([c if c.isalnum() else "_" for c in project.project_name]).lower()
        project_path = os.path.join(base_dir, safe_name)
        os.makedirs(project_path, exist_ok=True)
        
        for file_name, file_content in project.files.items():
            clean_file_name = os.path.basename(file_name)
            file_path = os.path.join(project_path, clean_file_name)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(file_content)
                
        print(f"[AI Engine]: Проект успешно записан на диск: {project_path}")
        return project_path
