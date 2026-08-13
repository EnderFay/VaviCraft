from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services.ai_engine import AIEngine

router = APIRouter(prefix="/api/projects", tags=["Projects"])
ai_engine = AIEngine()

class GenerationRequest(BaseModel):
    prompt: str

@router.post("/generate")
async def generate_project(request: GenerationRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="Промт не может быть пустым")
    
    try:
        # 1. Генерируем код (через Mock-движок)
        project_data = await ai_engine.generate_code(request.prompt)
        
        # 2. Сохраняем результат в папку на ПК
        disk_path = ai_engine.save_project_to_disk(project_data)
        
        return {
            "status": "success",
            "project_name": project_data.project_name,
            "saved_at": disk_path,
            "files_created": list(project_data.files.keys())
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
