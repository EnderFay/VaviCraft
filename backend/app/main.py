from fastapi import FastAPI
from contextlib import asynccontextmanager
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from app import storage
from app.api.auth import router as auth_router
from app.api.projects import router as projects_router, execute_generation_job
from app.services.jobs import GenerationWorker
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(storage.initialize)
    worker=GenerationWorker(execute_generation_job)
    worker.start()
    try:
        yield
    finally:
        await worker.stop()

app = FastAPI(
    title="VaviCraft API",
    description="Бэкенд-платформа для генерации приложений",
    version="0.3.0", lifespan=lifespan
)

@app.middleware('http')
async def protect_api(request, call_next):
    if request.url.path.startswith('/api/') and request.method not in ('GET', 'HEAD', 'OPTIONS'):
        origin = request.headers.get('origin')
        if (origin and origin != str(request.base_url).rstrip('/')) or request.headers.get('x-vavicraft') != '1':
            return JSONResponse({'detail': 'Запрос отклонён. Откройте приложение на адресе сервера.'}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    return response

# Подключаем наш промт-роутер
app.include_router(projects_router)
app.include_router(auth_router)
app.mount('/app', StaticFiles(directory=Path(__file__).resolve().parents[2] / 'frontend', html=True), name='frontend')

@app.get("/")
async def root():
    return RedirectResponse('/app/')

@app.get('/health')
async def health():
    return {"status": "healthy", "service":"vavicraft", "message": "VaviCraft API работает!"}
