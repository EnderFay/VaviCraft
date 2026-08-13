from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(
    title="VaviCraft API",
    description="Бэкенд-платформа для генерации приложений",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class GenerationRequest(BaseModel):
    prompt: str

@app.get("/")
async def root():
    return {"status": "healthy", "message": "VaviCraft API работает!"}

@app.post("/api/projects/generate")
async def generate_project(request: GenerationRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="Промт не может быть пустым")
    return {
        "status": "processing",
        "message": "Задача на генерацию успешно создана",
        "user_prompt": request.prompt
    }
