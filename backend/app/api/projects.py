from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services.ai_engine import AIEngine
from app.services.docker_ops import DockerOrchestrator # Импортируем новый сервис

router = APIRouter(prefix="/api/projects", tags=["Projects"])
ai_engine = AIEngine()
docker_orchestrator = DockerOrchestrator() # Инициализируем его

class GenerationRequest(BaseModel):
    prompt: str

@router.post("/generate")
async def generate_project(request: GenerationRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="Промт не может быть пустым")
    
    try:
        # 1. Генерируем код (через бесплатный Mock-движок)
        project_data = await ai_engine.generate_code(request.prompt)
        
        # 2. Сохраняем результат в папку на жесткий диск компьютера
        disk_path = ai_engine.save_project_to_disk(project_data)
        
        # 3. МАГИЯ DOCKER: Автоматически запускаем эту папку как изолированный сайт!
        container_info = docker_orchestrator.start_container(
            project_path=disk_path,
            project_name=project_data.project_name
        )
        
        # Возвращаем пользователю полную информацию, включая готовую ссылку на его личный сайт
        return {
            "status": "success",
            "project_name": project_data.project_name,
            "saved_at": disk_path,
            "files_created": list(project_data.files.keys()),
            "deployment": container_info # Данные о запущенном контейнере и ссылка
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
