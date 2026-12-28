import mimetypes
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from app.http_policy import StudioPolicy
from contextlib import asynccontextmanager
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from app import storage
from app.api.auth import router as auth_router
from app.api.submissions import router as submissions_router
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

app.add_middleware(StudioPolicy)


@app.exception_handler(RequestValidationError)
async def validation_error(request, error):
    # The editor needs the field path and error code, never passwords or file contents.
    issues = [{'type': issue['type'], 'loc': issue['loc']} for issue in error.errors()[:20]]
    return JSONResponse({'detail': issues}, status_code=422)

# Подключаем наш промт-роутер
app.include_router(projects_router)
app.include_router(auth_router)
app.include_router(submissions_router)
# Windows may register .js as text/plain. Serve scripts with an explicit web MIME type.
mimetypes.add_type('text/javascript', '.js')
mimetypes.add_type('text/css', '.css')
mimetypes.add_type('image/webp', '.webp')
app.mount('/app', StaticFiles(directory=Path(__file__).resolve().parents[2] / 'frontend', html=True), name='frontend')

@app.get("/")
async def root():
    return RedirectResponse('/app/')

@app.get('/health')
async def health():
    return {"status": "healthy", "service":"vavicraft", "message": "VaviCraft API работает!"}
