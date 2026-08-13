from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.projects import router as projects_router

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

# Подключаем наш промт-роутер
app.include_router(projects_router)

@app.get("/")
async def root():
    return {"status": "healthy", "message": "VaviCraft API работает!"}
