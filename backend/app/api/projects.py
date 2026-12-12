import logging
import asyncio
from uuid import uuid4
import json
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, ValidationError, field_validator
from starlette.concurrency import run_in_threadpool
from app import storage, job_storage
from app.api.auth import current_user
from app.config import settings
from app.services.ai_engine import AIEngine, GeneratedProject
from app.services.docker_ops import DockerOrchestrator
from app.services.ollama import list_models
from app.services.gigachat import gigachat_service
from typing import Literal
from fastapi.responses import Response
from app.services.archive import project_archive
from app.services.project_resources import deletion_paths, remove_project_files
from app.services.design import apply_design, page_options, with_page_options, BLOCK
from app.services.visual_editor import inspect_page, list_pages, edit_element, validate_link
from app.services.images import asset_entries, decode_image, MIME_TYPES
import re
import posixpath
from app.services.version_tools import new_file, image_references, compare_versions, ensure_file_slot
from app.services.page_tools import BlockMove, MOVE_POSITIONS, structure, metadata, set_metadata, set_variants, config, insert_positions
from app.services.visual_editor import Document, patches, start_tag
from app.services.site_editor import outline, palette_settings, apply_palette
from app.services.site_check import check_site
from app.services.site_import import import_site, MAX_ZIP_BYTES
from app.services.page_tools import detach_components
from app.services.reusable_blocks import capture_block, component_sources, make_component, place_block, reject_direct_copy_edits, require_component_source, selected_node, sync_components
from app.services.site_urls import ORIGIN, page_base, relative_url
from urllib.parse import quote, urlsplit
from app.services.page_management import apply_shared, create_from_template, page_file, page_references, shared_regions

router = APIRouter(prefix='/api', tags=['Projects'])
ai_engine = AIEngine()
docker_orchestrator = DockerOrchestrator()
logger = logging.getLogger(__name__)

class GenerationRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    project_id: str | None = Field(default=None, max_length=32)
    model: str | None = Field(default=None, max_length=200)
    provider: Literal['ollama', 'gigachat'] | None = None
    background: bool = False

async def provider_models(provider):
    if provider == 'ollama':
        return await list_models()
    try:
        return await gigachat_service.list_models()
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error

@router.get('/models')
async def models(provider: Literal['ollama', 'gigachat'] = 'ollama', user: dict = Depends(current_user)):
    return await provider_models(provider)

@router.get('/projects')
def projects(user: dict = Depends(current_user)):
    return {'projects': storage.list_projects(user['id'])}

@router.get('/projects/{project_id}')
def project_detail(project_id: str, user: dict = Depends(current_user)):
    return storage.detail(project_id, user['id'])


# Only bundled, read-only examples are shown to guests. User projects stay private.
TEMPLATES = {
    'north': ('Север', 'Путешествия'),
    'forma': ('Форма', 'Портфолио'),
    'coffee': ('Полдень', 'Кофейня'),
    'takt': ('Такт', 'Приложение'),
}


def template_source(key):
    if key not in TEMPLATES:
        raise HTTPException(404, 'Шаблон не найден.')
    return (Path(__file__).resolve().parents[1] / 'templates' / f'{key}.html').read_text(encoding='utf-8')


@router.get('/templates')
def templates():
    return [{'id': key, 'name': name, 'category': category, 'html': template_source(key)}
            for key, (name, category) in TEMPLATES.items()]


class TemplateRequest(BaseModel):
    model_config = {'extra': 'forbid'}
    template: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=100)


@router.post('/projects/from-template', status_code=201)
def create_template_project(request: TemplateRequest, user: dict = Depends(current_user)):
    name = request.name.strip()
    if not name:
        raise HTTPException(422, 'Введите название проекта.')
    data = GeneratedProject(project_name=name, files={'index.html': template_source(request.template)})
    path = ai_engine.save_project_to_disk(data)
    return storage.save_import(user['id'], data, path, settings.AI_MODEL, template=TEMPLATES[request.template][0])


@router.post('/projects/import', status_code=201)
async def import_project(request: Request, name: str = Query(min_length=1, max_length=100), user: dict = Depends(current_user)):
    name = name.strip()
    if not name:
        raise HTTPException(422, 'Введите название проекта.')
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_ZIP_BYTES:
            raise HTTPException(413, 'ZIP превышает 25 МБ.')
        content.extend(chunk)
    try:
        files, assets = await run_in_threadpool(import_site, content)
        data = GeneratedProject(project_name=name, files=files, assets=assets)
        path = await run_in_threadpool(ai_engine.save_project_to_disk, data)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return await run_in_threadpool(storage.save_import, user['id'], data, path, settings.AI_MODEL)

@router.post('/projects/generate')
async def generate_project(request: GenerationRequest, response: Response, user: dict = Depends(current_user)):
    prompt=request.prompt.strip()
    if not prompt:
        raise HTTPException(400,'Промт не может быть пустым')
    existing=await run_in_threadpool(storage.detail,request.project_id,user['id']) if request.project_id else None
    provider=request.provider or (existing['provider'] if existing else 'ollama')
    previous_model=existing['model'] if existing and existing['provider']==provider else None
    model=request.model or previous_model or (settings.GIGACHAT_MODEL if provider=='gigachat' else settings.AI_MODEL)
    if not request.background:
        catalog=await provider_models(provider)
        if model not in catalog['models']:
            raise HTTPException(422,'Выбранная модель недоступна у этого провайдера. Обновите список моделей.')
    job_id=uuid4().hex
    project_id,_=await run_in_threadpool(storage.begin_generation,user['id'],request.project_id,prompt,model,provider,
                                       {'id':job_id,'background':request.background})
    if request.background:
        response.status_code=202
        return await run_in_threadpool(storage.detail,project_id,user['id'])
    # Backwards-compatible synchronous API; the browser always requests background mode.
    await execute_generation_job(job_id,catalog_validated=True)
    job=await run_in_threadpool(job_storage.get,job_id)
    if job['status']!='ready':
        raise HTTPException(job['error_code'] or 503,detail={'message':job['error'],'project_id':project_id})
    return await run_in_threadpool(storage.detail,project_id,user['id'])


async def execute_generation_job(job_id,catalog_validated=False):
    job=await run_in_threadpool(job_storage.get,job_id)
    project_id=job['project_id']; version_id=None
    async def record_usage(data):
        await run_in_threadpool(job_storage.usage,job_id,data)
    try:
        await run_in_threadpool(job_storage.stage,job_id,'validating')
        if not catalog_validated:
            catalog=await provider_models(job['provider'])
            if job['model'] not in catalog['models']:
                raise HTTPException(422,'Выбранная модель недоступна. Обновите список моделей и отправьте новый запрос.')
        await run_in_threadpool(job_storage.stage,job_id,'generating')
        project_data=await ai_engine.generate_code(job['prompt'],job['history'],model=job['model'],provider=job['provider'],on_usage=record_usage)
        project_data.assets=dict(job['assets'])
        await run_in_threadpool(job_storage.stage,job_id,'saving')
        disk_path=await run_in_threadpool(ai_engine.save_project_to_disk,project_data)
        version_id=await run_in_threadpool(storage.save_version,project_id,job['prompt'],project_data,disk_path,job['model'],job['provider'])
        await run_in_threadpool(job_storage.version,job_id,version_id)
        await run_in_threadpool(job_storage.stage,job_id,'deploying')
        deployment=await run_in_threadpool(docker_orchestrator.start_container,project_path=disk_path,project_name=project_data.project_name,project_id=project_id)
        message=('Демонстрационный сайт готов. Для генерации отключите DEMO_MODE и настройте провайдера.' if project_data.is_demo else
                 'Сайт готов! Посмотрите результат справа или напишите, что нужно изменить.')
        await run_in_threadpool(storage.complete,project_id,version_id,deployment,message,job_id)
    except asyncio.CancelledError:
        message='Сервер остановлен во время генерации. Запрос не повторялся автоматически; проверьте расход в кабинете провайдера.'
        await asyncio.shield(run_in_threadpool(storage.fail,project_id,message,job_id,503,True))
        raise
    except Exception as error:
        if isinstance(error,HTTPException):
            message,code=str(error.detail),error.status_code
        elif isinstance(error, ValidationError):
            message,code='Модель вернула некорректную структуру проекта.',422
        elif isinstance(error,ValueError):
            message,code=str(error),422
        elif isinstance(error,RuntimeError):
            message,code=str(error),503
        else:
            logger.exception('Project generation failed')
            message,code='Внутренняя ошибка сервиса. Повторите запрос.',500
        if version_id:
            message+=' Файлы сохранены в проекте. После запуска Docker нажмите «Запустить сайт».'
        await run_in_threadpool(storage.fail,project_id,message,job_id,code)


@router.get('/projects/{project_id}/files')
def files(project_id: str,version_id: int | None = Query(default=None,ge=1),user: dict = Depends(current_user)):
    return storage.project_files(project_id,user['id'],version_id)


@router.get('/projects/{project_id}/usage')
def usage_stats(project_id: str,user: dict = Depends(current_user)):
    return job_storage.stats(project_id,user['id'])


@router.get('/projects/{project_id}/download')
def download_project(project_id: str, version_id: int | None = Query(default=None, ge=1), user: dict = Depends(current_user)):
    try:
        with storage.connection() as db:
            project = storage.owned_project(db,project_id,user['id'])
            version = storage.selected_version(db,project,version_id)
            if not version:
                raise HTTPException(409,'В проекте пока нет сохранённой версии для скачивания.')
            saved = json.loads(version['files'])
        content = project_archive(saved['files'], saved.get('assets', {}))
    except (ValueError,KeyError,TypeError) as error:
        raise HTTPException(409, str(error)) from error
    # UUID projects are created internally; filter the download label as an extra guard.
    label = ''.join(char for char in project_id if char in '0123456789abcdef')[:8] or 'site'
    return Response(content, media_type='application/zip', headers={
        'Content-Disposition': f'attachment; filename="vavicraft-{label}.zip"',
        'X-Content-Type-Options': 'nosniff',
    })


@router.get('/projects/{project_id}/check')
def check_project(project_id: str, version_id: int | None = Query(default=None, ge=1), user: dict = Depends(current_user)):
    with storage.connection() as db:
        project = storage.owned_project(db, project_id, user['id'])
        version = storage.selected_version(db, project, version_id)
        if not version:
            raise HTTPException(409, 'Сначала создайте сайт.')
    saved = json.loads(version['files'])
    return check_site(saved['files'], saved.get('assets', {}))

class RenameRequest(BaseModel):
    name: str = Field(min_length=1,max_length=100)

    @field_validator('name')
    @classmethod
    def trim_name(cls,value):
        value=value.strip()
        if not value:
            raise ValueError('Введите название проекта.')
        return value


class DeleteRequest(BaseModel):
    confirm: Literal[True]


@router.patch('/projects/{project_id}')
def rename(project_id: str, request: RenameRequest, user: dict = Depends(current_user)):
    storage.rename_project(project_id,user['id'],request.name)
    return storage.detail(project_id,user['id'])


@router.get('/projects/{project_id}/versions')
def versions(project_id: str, user: dict = Depends(current_user)):
    return {'versions':storage.list_versions(project_id,user['id'])}


class VersionLabel(BaseModel):
    label: str = Field(max_length=80)


@router.patch('/projects/{project_id}/versions/{version_id}')
def set_version_label(project_id: str, version_id: int, request: VersionLabel, user: dict = Depends(current_user)):
    label = request.label.strip()
    storage.label_version(project_id,user['id'],version_id,label)
    return {'label':label}


def start_saved_version(project,version):
    if not (Path(version['disk_path'])/'index.html').is_file():
        # Reconstruct a missing cache from the immutable saved files, without AI.
        docker_orchestrator.remove_project(project['id'],[version])
        data=GeneratedProject.model_validate(json.loads(version['files']))
        path=ai_engine.save_project_to_disk(data)
        storage.relocate_version(project['id'],version['id'],path)
        version['disk_path'],version['deployment']=path,None
    return docker_orchestrator.ensure_container(version['disk_path'],project['name'],version['deployment'],project_id=project['id'])


def operation_failed(project_id,error):
    logger.error('Project operation failed', exc_info=(type(error),error,error.__traceback__))
    message=str(error) if isinstance(error,RuntimeError) else 'Не удалось выполнить операцию. Данные проекта сохранены; повторите попытку.'
    storage.fail(project_id,message)
    return HTTPException(503,message)


class DesignRequest(BaseModel):
    base_version_id: int = Field(ge=1)
    page: str = Field(default='index.html',max_length=300)
    background: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')
    font: Literal['system','arial','georgia','mono'] | None = None
    radius: int | None = Field(default=None,ge=0,le=32,strict=True)


def require_page(files,page):
    if page not in files or not page.lower().endswith(('.html','.htm')):
        raise HTTPException(404,'Страница не найдена в этой версии сайта.')


@router.get('/projects/{project_id}/editor')
def editor_page(project_id: str,page: str='index.html',mode: Literal['test','edit']='test',version_id: int | None = Query(default=None,ge=1),user: dict = Depends(current_user)):
    with storage.connection() as db:
        project=storage.owned_project(db,project_id,user['id'])
        version=storage.selected_version(db,project,version_id)
        if not version:
            raise HTTPException(409,'В проекте пока нет сохранённого сайта.')
        files=json.loads(version['files'])['files']
        require_page(files,page)
        design=json.loads(version['design']) if version['design'] else {}
        result = {'version_id':version['id'],'page':page,'pages':list_pages(files),'html':inspect_page(files[page],mode=='edit'),'design':page_options(design,page),'metadata':metadata(files[page])}
        if mode=='edit':
            result['outline'] = outline(files[page])
            document = Document(files[page])
            for item in result['outline']:
                node = document.nodes[item['id']]
                try:
                    require_component_source(document, node, skip_self=True)
                except ValueError:
                    continue
                item['insert_positions'] = insert_positions(document, node)
                if dict(node['attrs']).get('data-vavicraft-instance') and 'inside' in item['insert_positions']:
                    item['insert_positions'].remove('inside')
        return result


class ElementOffset(BaseModel):
    model_config={'extra':'forbid'}
    x: int = Field(ge=-300,le=300,strict=True)
    y: int = Field(ge=-300,le=300,strict=True)


class ElementStyles(BaseModel):
    model_config={'extra':'forbid'}
    background: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')
    color: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')
    font: Literal['system','arial','georgia','mono'] | None = None
    radius: int | None = Field(default=None,ge=0,le=200,strict=True)
    font_size: int | None = Field(default=None,ge=8,le=200,strict=True)
    font_weight: Literal['normal','bold'] | None = None
    font_style: Literal['normal','italic'] | None = None
    text_decoration: Literal['none','underline'] | None = None
    text_align: Literal['left','center','right','justify'] | None = None
    line_height: float | None = Field(default=None,ge=0.5,le=4)
    padding_x: int | None = Field(default=None,ge=0,le=200,strict=True)
    padding_y: int | None = Field(default=None,ge=0,le=200,strict=True)
    border_width: int | None = Field(default=None,ge=0,le=30,strict=True)
    border_style: Literal['none','solid','dashed','dotted','double'] | None = None
    border_color: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')
    margin_x: int | None = Field(default=None,ge=0,le=300,strict=True)
    margin_y: int | None = Field(default=None,ge=0,le=300,strict=True)
    offset: ElementOffset | None = None
    width_percent: int | None = Field(default=None,ge=0,le=100,strict=True)
    min_height: int | None = Field(default=None,ge=0,le=1600,strict=True)
    gap: int | None = Field(default=None,ge=0,le=200,strict=True)
    layout: Literal['block','row','column','grid'] | None = None
    shadow: Literal['none','soft','strong'] | None = None
    opacity: int | None = Field(default=None,ge=0,le=100,strict=True)
    object_fit: Literal['fill','contain','cover','none','scale-down'] | None = None


class ElementVariant(BaseModel):
    model_config={'extra':'forbid'}
    font_size: int | None = Field(default=None,ge=8,le=200,strict=True)
    padding_x: int | None = Field(default=None,ge=0,le=200,strict=True)
    padding_y: int | None = Field(default=None,ge=0,le=200,strict=True)
    hidden: bool | None = None
    color: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')
    background: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')
    border_color: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')


class ElementEdit(BaseModel):
    node_id: int = Field(ge=0,strict=True)
    styles: ElementStyles = Field(default_factory=ElementStyles)
    text: str | None = Field(default=None,max_length=4000)
    image_path: str | None = Field(default=None,max_length=300)
    alt: str | None = Field(default=None,max_length=500)
    link: str | None = Field(default=None,max_length=2000)
    mobile: ElementVariant | None = None
    hover: ElementVariant | None = None
    focus: ElementVariant | None = None

    @field_validator('link')
    @classmethod
    def valid_link(cls,value):
        return validate_link(value)


class ElementRequest(ElementEdit):
    base_version_id: int = Field(ge=1)
    page: str = Field(max_length=300)


class ElementBatch(BaseModel):
    base_version_id: int = Field(ge=1)
    page: str = Field(max_length=300)
    edits: list[ElementEdit] = Field(min_length=1, max_length=40)


class SourceRequest(BaseModel):
    base_version_id: int = Field(ge=1)
    files: dict[str,str] = Field(min_length=1,max_length=50)


def saved_images(project_id, user_id, version_id):
    with storage.connection() as db:
        project=storage.owned_project(db,project_id,user_id)
        version=storage.selected_version(db,project,version_id)
        if not version:
            raise HTTPException(409,'Сначала создайте сайт.')
        return version['id'],json.loads(version['files']).get('assets',{})


@router.get('/projects/{project_id}/images')
def images(project_id: str,version_id: int | None = Query(default=None,ge=1),user: dict = Depends(current_user)):
    selected,assets=saved_images(project_id,user['id'],version_id)
    entries=asset_entries(assets)
    files=storage.project_files(project_id,user['id'],selected)['files']
    return {'version_id':selected,'images':[{'path':name,'size':len(raw),'references':image_references(files,name)} for name,raw in entries.items()]}


@router.get('/projects/{project_id}/image')
def image(project_id: str,path: str,version_id: int = Query(ge=1),user: dict = Depends(current_user)):
    _,assets=saved_images(project_id,user['id'],version_id)
    if path not in assets:
        raise HTTPException(404,'Изображение не найдено.')
    raw,extension=decode_image(assets[path])
    return Response(raw,media_type=MIME_TYPES[extension],headers={'X-Content-Type-Options':'nosniff'})


class ImagePayload(BaseModel):
    name: str = Field(min_length=1,max_length=250)
    content: str = Field(min_length=1,max_length=6_666_668)


class ImageRequest(ImagePayload):
    base_version_id: int = Field(ge=1)


def store_image(data, upload):
    _, extension = decode_image(upload.content)
    stem = re.sub(r'[^a-zA-Z0-9_-]+','-',Path(upload.name.replace('\\','/')).stem).strip('-')[:60] or 'image'
    name = f'images/{stem}-{uuid4().hex[:12]}.{extension}'
    data.assets[name] = upload.content
    asset_entries(data.assets, data.files)
    return name


@router.post('/projects/{project_id}/images')
async def upload_image(project_id: str,request: ImageRequest,user: dict = Depends(current_user)):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data=GeneratedProject.model_validate(json.loads(version['files']))
        name=store_image(data, request)
        design=json.loads(version['design']) if version['design'] else {}
    except ValueError as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise HTTPException(422,str(error)) from error
    updated=await save_manual_version(project,version,data,design,f'Загружено изображение {name} без AI и расхода токенов.',user['id'])
    return {'project':updated,'path':name}


@router.post('/projects/{project_id}/source')
async def source_change(project_id: str,request: SourceRequest,user: dict = Depends(current_user)):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data=GeneratedProject.model_validate(json.loads(version['files']))
        if any(name not in data.files for name in request.files):
            raise HTTPException(422,'Можно редактировать только существующие файлы этой версии.')
        updated={**data.files,**request.files}
        if sum(len(value.encode('utf-8')) for value in updated.values())>2_000_000:
            raise HTTPException(422,'Размер файлов проекта превышает 2 МБ.')
        if updated==data.files:
            await run_in_threadpool(storage.finish_operation,project_id,project['status'])
            return await run_in_threadpool(storage.detail,project_id,user['id'])
        reject_direct_copy_edits(data.files,updated)
        design=json.loads(version['design']) if version['design'] else {}
        for name,content in request.files.items():
            if name.lower().endswith(('.html','.htm')) and BLOCK.findall(content)!=BLOCK.findall(data.files[name]):
                design=with_page_options(design,name,{})
        data.files=updated
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    return await save_manual_version(project,version,data,design,'Исходный код сайта сохранён вручную без AI и расхода токенов.',user['id'])


async def save_manual_version(project,version,data,design,message,user_id,visual=False,history_links=None):
    version_id=None
    if history_links is None:
        try:
            data.files = await run_in_threadpool(sync_components,data.files)
            if sum(len(value.encode('utf-8')) for value in data.files.values()) > 2_000_000:
                raise ValueError('Размер исходников превышает 2 МБ.')
        except ValueError as error:
            await run_in_threadpool(storage.finish_operation,project['id'],project['status'])
            raise HTTPException(422,str(error)) from error
    try:
        data.project_name=project['name']; data.is_demo=bool(version['is_demo'])
        path=await run_in_threadpool(ai_engine.save_project_to_disk,data)
        undo, redo = history_links if history_links is not None else (version['id'] if visual else None, None)
        version_id=await run_in_threadpool(storage.save_version,project['id'],message,data,path,version['model'],version['provider'],design,undo,redo)
        stopped=project['status']=='stopped'
        deployment=None if stopped else await run_in_threadpool(docker_orchestrator.start_container,project_path=path,project_name=data.project_name,project_id=project['id'])
        saved={'id':version_id,'model':version['model'],'provider':version['provider'],'files':data.model_dump_json()}
        await run_in_threadpool(storage.finish_operation,project['id'],'stopped' if stopped else 'ready',saved,deployment,True,message)
        return await run_in_threadpool(storage.detail,project['id'],user_id)
    except Exception as error:
        if version_id:
            error=RuntimeError('Правки сохранены. Не удалось запустить сайт: включите Docker и нажмите «Запустить сайт».')
        raise await run_in_threadpool(operation_failed,project['id'],error) from error


def apply_element_batch(files, assets, design, page, edits, preview=False):
    require_page(files, page)
    source = inspect_page(files[page], True) if preview else files[page]
    doc = Document(source)
    preview_nodes = {dict(node['attrs']).get('data-vavicraft-node'):node for node in doc.nodes} if preview else {}
    marker = 'data-vavicraft-edit-' + uuid4().hex
    node_ids = {edit.node_id for edit in edits}
    if len(node_ids) != len(edits):
        raise ValueError('Один элемент встречается в черновике дважды.')
    changes = []
    for node_id in node_ids:
        node = preview_nodes.get(str(node_id)) if preview else doc.nodes[node_id] if node_id < len(doc.nodes) else None
        if node is None:
            raise ValueError('Элемент не найден. Выберите его заново.')
        require_component_source(doc,node)
        changes.append((node['start'], node['start_end'], start_tag(node, [*node['attrs'], (marker, str(node_id))])))
    source = patches(source, changes)
    # Parent styles are applied before specific overrides on their children.
    for edit in sorted(edits, key=lambda item: item.node_id):
        node_id = next((node['id'] for node in Document(source).nodes if (marker, str(edit.node_id)) in node['attrs']), None)
        if node_id is None:
            raise ValueError('Разметка элемента изменилась. Выберите его заново.')
        relative = None
        if edit.image_path is not None:
            if edit.image_path not in assets:
                raise HTTPException(422,'Выберите изображение из галереи этой версии.')
            relative = posixpath.relpath(edit.image_path, posixpath.dirname(page) or '.')
        source = edit_element(source, node_id, edit.styles.model_dump(exclude_none=True), edit.text, relative, edit.link, edit.alt)
        node = Document(source).nodes[node_id]
        variants = {}
        for mode in ('mobile','hover','focus'):
            value = getattr(edit, mode)
            variants[mode] = value.model_dump(exclude_none=True) if value is not None else (config(node, mode) or None)
        if any(getattr(edit, mode) is not None for mode in variants) or 'data-vavicraft-style' in dict(node['attrs']):
            source = set_variants(source, node_id, variants)
    source = re.sub(r' '+marker+r'="\d+"', '', source)
    result = {**files, page: source}
    previous = page_options(design, page)
    if 'radius' in previous:
        options = {key:value for key,value in previous.items() if key != 'radius'}
        result = apply_design(result, options, page)
        design = with_page_options(design, page, options)
    return result, design


@router.post('/projects/{project_id}/elements/preview')
def preview_elements(project_id: str, request: ElementBatch, user: dict = Depends(current_user)):
    with storage.connection() as db:
        project = storage.owned_project(db, project_id, user['id'])
        version = storage.selected_version(db, project)
    if not version or version['id'] != request.base_version_id:
        raise HTTPException(409, 'Версия сайта изменилась. Обновите редактор.')
    data = json.loads(version['files'])
    design = json.loads(version['design']) if version['design'] else {}
    try:
        result, _ = apply_element_batch(data['files'], data.get('assets', {}), design, request.page, request.edits, preview=True)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return {'html':result[request.page]}


@router.post('/projects/{project_id}/elements')
async def element_change(project_id: str, request: ElementRequest, user: dict = Depends(current_user)):
    return await save_elements(project_id, request.base_version_id, request.page, [request], user)


@router.post('/projects/{project_id}/elements/batch')
async def element_batch(project_id: str, request: ElementBatch, user: dict = Depends(current_user)):
    return await save_elements(project_id, request.base_version_id, request.page, request.edits, user)


async def save_elements(project_id, base_version_id, page, edits, user):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,base_version_id)
    try:
        data = GeneratedProject.model_validate(json.loads(version['files']))
        design = json.loads(version['design']) if version['design'] else {}
        data.files, design = await run_in_threadpool(apply_element_batch, data.files, data.assets, design, page, edits)
        if sum(len(value.encode('utf-8')) for value in data.files.values()) > 2_000_000:
            raise ValueError('Размер исходников превышает 2 МБ.')
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    return await save_manual_version(project,version,data,design,f'Сохранены правки страницы {page} без AI и расхода токенов.',user['id'],visual=True)


@router.post('/projects/{project_id}/design')
async def quick_design(project_id: str, request: DesignRequest, user: dict = Depends(current_user)):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        options=request.model_dump(exclude={'base_version_id','page'},exclude_none=True)
        if options.get('background'):
            options['background']=options['background'].lower()
        data=GeneratedProject.model_validate(json.loads(version['files']))
        require_page(data.files,request.page)
        old_design=json.loads(version['design']) if version['design'] is not None else {}
        updated=apply_design(data.files,options,request.page)
        if updated==data.files:
            await run_in_threadpool(storage.finish_operation,project_id,project['status'])
            return await run_in_threadpool(storage.detail,project_id,user['id'])
        data.files=updated
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    message=f'Дизайн страницы {request.page} сохранён без нейросети и расхода API-токенов.'
    return await save_manual_version(project,version,data,with_page_options(old_design,request.page,options),message,user['id'],visual=True)


class VersionRequest(BaseModel):
    base_version_id: int = Field(ge=1)


@router.get('/projects/{project_id}/pages')
def project_pages(project_id: str, version_id: int = Query(ge=1), user: dict = Depends(current_user)):
    files = storage.project_files(project_id, user['id'], version_id)['files']
    return {'pages': [{**page, 'regions': list(shared_regions(files[page['path']]))} for page in list_pages(files)]}


@router.get('/projects/{project_id}/pages/references')
def incoming_page_links(project_id: str, page: str, version_id: int = Query(ge=1), user: dict = Depends(current_user)):
    files = storage.project_files(project_id, user['id'], version_id)['files']
    require_page(files, page)
    references, _ = page_references(files, page)
    return {'references': references}


class PageRequest(VersionRequest):
    action: Literal['create', 'rename', 'duplicate', 'delete']
    page: str = Field(default='index.html', max_length=300)
    name: str = Field(default='', max_length=200)
    confirm: bool = False
    template: Literal['blank','about','services','contacts'] = 'blank'
    shared_source: str | None = Field(default=None,max_length=300)


@router.post('/projects/{project_id}/pages')
async def manage_page(project_id: str, request: PageRequest, user: dict = Depends(current_user)):
    if request.action in ('rename', 'delete') and request.page == 'index.html':
        raise HTTPException(422, 'Главную index.html нельзя переименовать или удалить.')
    if request.action == 'delete' and not request.confirm:
        raise HTTPException(422, 'Подтвердите удаление страницы.')
    project, _, version = await run_in_threadpool(storage.begin_operation, project_id, user['id'], 'styling', None, True, request.base_version_id)
    page, action, count = request.page, request.action, 0
    try:
        data = GeneratedProject.model_validate(json.loads(version['files']))
        design = json.loads(version['design']) if version['design'] else {}
        design_pages = design.get('_pages', {}).copy()
        if action == 'create':
            page = request.name
            data.files[page] = create_from_template(page, data.files, data.assets, request.template)
            if request.shared_source:
                require_page(data.files, request.shared_source)
                regions = list(shared_regions(data.files[request.shared_source]))
                if not regions or request.shared_source == page:
                    raise ValueError('На исходной странице нет общей шапки или подвала.')
                data.files = apply_shared(data.files, request.shared_source, [page], regions)
        else:
            require_page(data.files, page)
            if action == 'delete':
                del data.files[page]
                design_pages.pop(page, None)
                page = 'index.html'
            else:
                destination = page_file(data.files, data.assets, page, request.name, action)
                if destination == page:
                    raise ValueError('Введите новое имя страницы.')
                options = page_options(design, page)
                if action == 'rename':
                    refs, updated = page_references(data.files, page, destination)
                    count = sum(item['count'] for item in refs)
                    data.files.update(updated)
                    data.files[destination] = data.files.pop(page)
                    design_pages.pop(page, None)
                else:
                    data.files[destination] = detach_components(data.files[page])
                if options:
                    design_pages[destination] = options
                page = destination
        if design_pages:
            design['_pages'] = design_pages
        else:
            design.pop('_pages', None)
        if sum(len(value.encode('utf-8')) for value in data.files.values()) > 2_000_000:
            raise ValueError('Размер исходников превышает 2 МБ.')
    except (ValueError, HTTPException) as error:
        await run_in_threadpool(storage.finish_operation, project_id, project['status'])
        raise error if isinstance(error, HTTPException) else HTTPException(422, str(error))
    message = {
        'create': f'Создана страница {page}.',
        'duplicate': f'Скопирована страница {request.page} → {page}.',
        'rename': f'Переименована страница {request.page} → {page}. Обновлено входящих ссылок: {count}.',
        'delete': f'Удалена страница {request.page}.',
    }[action]
    updated = await save_manual_version(project, version, data, design, message, user['id'], visual=True)
    return {'project': updated, 'page': page, 'updated_links': count}


class SharedRequest(VersionRequest):
    source: str = Field(max_length=300)
    pages: list[str] = Field(min_length=1, max_length=50)
    regions: set[Literal['header', 'footer']] = Field(min_length=1, max_length=2)


@router.post('/projects/{project_id}/shared-regions')
async def share_regions(project_id: str, request: SharedRequest, user: dict = Depends(current_user)):
    project, _, version = await run_in_threadpool(storage.begin_operation, project_id, user['id'], 'styling', None, True, request.base_version_id)
    try:
        data = GeneratedProject.model_validate(json.loads(version['files']))
        pages = list(dict.fromkeys(page for page in request.pages if page != request.source))
        if not pages:
            raise ValueError('Выберите хотя бы одну целевую страницу.')
        for page in [request.source, *pages]:
            require_page(data.files, page)
        updated = apply_shared(data.files, request.source, pages, sorted(request.regions))
        if updated == data.files:
            await run_in_threadpool(storage.finish_operation, project_id, project['status'])
            return await run_in_threadpool(storage.detail, project_id, user['id'])
        data.files = updated
        if sum(len(value.encode('utf-8')) for value in updated.values()) > 2_000_000:
            raise ValueError('Размер исходников превышает 2 МБ.')
    except (ValueError, HTTPException) as error:
        await run_in_threadpool(storage.finish_operation, project_id, project['status'])
        raise error if isinstance(error, HTTPException) else HTTPException(422, str(error))
    design = json.loads(version['design']) if version['design'] else {}
    return await save_manual_version(project, version, data, design, f'Общие блоки обновлены на выбранных страницах из {request.source}.', user['id'], visual=True)


class PaletteRequest(VersionRequest):
    pages: list[str] = Field(min_length=1,max_length=50)
    background: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')
    text: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')
    accent: str | None = Field(default=None,pattern=r'^#[0-9a-fA-F]{6}$')
    font: Literal['system','arial','georgia','mono'] | None = None


@router.get('/projects/{project_id}/palette')
def project_palette(project_id: str, version_id: int = Query(ge=1), user: dict = Depends(current_user)):
    files = storage.project_files(project_id,user['id'],version_id)['files']
    return {'pages': [{**page,'palette':palette_settings(files[page['path']])} for page in list_pages(files)]}


@router.post('/projects/{project_id}/palette')
async def change_palette(project_id: str, request: PaletteRequest, user: dict = Depends(current_user)):
    project,_,version = await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data = GeneratedProject.model_validate(json.loads(version['files']))
        options = request.model_dump(exclude={'base_version_id','pages'},exclude_none=True)
        files = data.files.copy()
        for page in dict.fromkeys(request.pages):
            require_page(files,page)
            files[page] = apply_palette(files[page], options)
        if files == data.files:
            await run_in_threadpool(storage.finish_operation,project_id,project['status'])
            return await run_in_threadpool(storage.detail,project_id,user['id'])
        data.files = files
        if sum(len(value.encode('utf-8')) for value in files.values())>2_000_000:
            raise ValueError('Размер исходников превышает 2 МБ.')
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    design = json.loads(version['design']) if version['design'] else {}
    return await save_manual_version(project,version,data,design,'Обновлена палитра выбранных страниц без AI.',user['id'],visual=True)


class StructureRequest(VersionRequest):
    page: str = Field(max_length=300)
    node_id: int | None = Field(default=None,ge=0,strict=True)
    action: Literal['insert','duplicate','up','down','delete','move']
    kind: Literal['text','button','image','section','header','cards','gallery','pricing','contacts','footer'] = 'text'
    confirm: bool = False
    image_path: str | None = Field(default=None,max_length=300)
    target_id: int | None = Field(default=None,ge=0,strict=True)
    position: Literal['before','after','inside'] = 'before'
    placement: Literal['before','after','inside','page'] | None = None
    text: str | None = Field(default=None,max_length=4000)
    text_tag: Literal['p','h2','h3','blockquote'] = 'p'
    alt: str | None = Field(default=None,max_length=500)
    upload: ImagePayload | None = None


@router.get('/projects/{project_id}/move-targets')
def move_targets(project_id: str, page: str, node_id: int = Query(ge=0),
                 version_id: int = Query(ge=1), user: dict = Depends(current_user)):
    with storage.connection() as db:
        project = storage.owned_project(db, project_id, user['id'])
        version = storage.selected_version(db, project, version_id)
        files = json.loads(version['files'])['files']
    require_page(files, page)
    doc = Document(files[page])
    try:
        move = BlockMove(doc, selected_node(doc, node_id))
    except ValueError:
        return {}
    targets = {}
    for target in doc.nodes:
        positions = []
        for position in MOVE_POSITIONS:
            offset = move.destination(target, position)
            if offset is not None and move.changes_order(offset):
                positions.append(position)
        if positions:
            targets[target['id']] = positions
    return targets


@router.post('/projects/{project_id}/structure')
async def change_structure(project_id: str,request: StructureRequest,user: dict = Depends(current_user)):
    if request.action=='delete' and not request.confirm:
        raise HTTPException(422,'Подтвердите удаление элемента.')
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data=GeneratedProject.model_validate(json.loads(version['files']));require_page(data.files,request.page)
        source = data.files[request.page]
        if not (request.action == 'insert' and request.placement == 'page'):
            if request.node_id is None:
                raise ValueError('Выберите элемент.')
            doc = Document(source)
            require_component_source(doc, selected_node(doc, request.node_id), skip_self=request.placement != 'inside')
        relative=None
        if request.kind=='image' and request.action=='insert':
            path = store_image(data, request.upload) if request.upload else request.image_path
            if path not in data.assets:
                raise ValueError('Выберите изображение из этой версии.')
            relative=posixpath.relpath(path,posixpath.dirname(request.page) or '.')
        updated = structure(source,request.node_id,request.action,request.kind,relative,request.target_id,request.position,
                            placement=request.placement,text=request.text,text_tag=request.text_tag,alt=request.alt)
        if updated == source:
            await run_in_threadpool(storage.finish_operation,project_id,project['status'])
            return await run_in_threadpool(storage.detail,project_id,user['id'])
        data.files[request.page] = updated
        if sum(len(value.encode('utf-8')) for value in data.files.values())>2_000_000:
            raise ValueError('Размер исходников превышает 2 МБ.')
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    return await save_manual_version(project,version,data,json.loads(version['design']) if version['design'] else {},'Изменена структура страницы без AI.',user['id'],visual=True)


@router.get('/projects/{project_id}/blocks')
def list_blocks(project_id: str, version_id: int = Query(ge=1), user: dict = Depends(current_user)):
    with storage.connection() as db:
        project = storage.owned_project(db,project_id,user['id'])
        version = storage.selected_version(db,project,version_id)
        blocks = [dict(row) for row in db.execute('SELECT id,label FROM block_library WHERE project_id=? ORDER BY rowid DESC',(project_id,))]
    try:
        sources, _ = component_sources(json.loads(version['files'])['files'])
    except ValueError as error:
        raise HTTPException(422,str(error)) from error
    components = [
        {'id':item['id'],'label':item['label'],'page':item['page'],'node_id':item['node']['id']}
        for item in sources.values()
    ]
    return {'blocks':blocks,'components':components}


class CaptureBlockRequest(VersionRequest):
    page: str = Field(max_length=300)
    node_id: int = Field(ge=0,strict=True)
    label: str = Field(min_length=1,max_length=80)
    linked: bool = False


class PlaceBlockRequest(VersionRequest):
    page: str = Field(max_length=300)
    node_id: int = Field(ge=0,strict=True)
    block_id: str = Field(pattern=r'^[0-9a-f]{32}$')
    linked: bool = False
    replace: bool = False


@router.post('/projects/{project_id}/blocks')
async def save_block(project_id: str, request: CaptureBlockRequest, user: dict = Depends(current_user)):
    label = request.label.strip()
    if not label:
        raise HTTPException(422,'Введите название блока.')
    if not request.linked:
        files = await run_in_threadpool(storage.project_files,project_id,user['id'],request.base_version_id)
        require_page(files['files'],request.page)
        try:
            _, _, markup, base = capture_block(request.page,files['files'][request.page],request.node_id)
        except ValueError as error:
            raise HTTPException(422,str(error)) from error
        block = await run_in_threadpool(storage.save_library_block,project_id,user['id'],request.base_version_id,label,detach_components(markup),base)
        return {'block':block}

    project,_,version = await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data = GeneratedProject.model_validate_json(version['files'])
        require_page(data.files,request.page)
        data.files[request.page] = make_component(request.page,data.files[request.page],request.node_id,label)
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    design = json.loads(version['design']) if version['design'] else {}
    updated = await save_manual_version(project,version,data,design,f'Создан связанный компонент «{label}».',user['id'],visual=True)
    return {'project':updated}


@router.post('/projects/{project_id}/blocks/place')
async def insert_saved_block(project_id: str, request: PlaceBlockRequest, user: dict = Depends(current_user)):
    project,_,version = await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data = GeneratedProject.model_validate_json(version['files'])
        require_page(data.files,request.page)
        if request.linked:
            sources, _ = component_sources(data.files)
            block = sources.get(request.block_id)
        else:
            with storage.connection() as db:
                block = db.execute('SELECT markup,base FROM block_library WHERE project_id=? AND id=?',(project_id,request.block_id)).fetchone()
        if not block:
            raise HTTPException(404,'Блок не найден.')
        component = request.block_id if request.linked else None
        data.files[request.page] = place_block(request.page,data.files[request.page],request.node_id,block,component,request.replace)
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    design = json.loads(version['design']) if version['design'] else {}
    return await save_manual_version(project,version,data,design,'Блок вставлен из библиотеки.',user['id'],visual=True)


class CheckFixRequest(VersionRequest):
    page: str = Field(max_length=300)
    node_id: int = Field(ge=0,strict=True)
    kind: Literal['alt','link']
    value: str = Field(max_length=300)


@router.post('/projects/{project_id}/check/fix')
async def fix_check_issue(project_id: str, request: CheckFixRequest, user: dict = Depends(current_user)):
    project,_,version = await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data = GeneratedProject.model_validate_json(version['files'])
        require_page(data.files,request.page)
        source = data.files[request.page]
        doc = Document(source)
        node = selected_node(doc,request.node_id)
        require_component_source(doc,node)
        if request.kind == 'alt' and node['tag']=='img':
            name,value = 'alt',request.value
        elif request.kind == 'link' and node['tag'] in ('a','area','button'):
            require_page(data.files,request.value)
            base = page_base(request.page,doc)
            if not base.startswith(ORIGIN+'/'):
                raise ValueError('Страница использует внешний <base>. Измените ссылку в исходном HTML.')
            name = 'data-vavicraft-href' if node['tag']=='button' else 'href'
            value = relative_url(urlsplit(ORIGIN+'/'+quote(request.value)),base)
        else:
            raise ValueError('Это замечание нельзя исправить через отчёт.')
        attrs = [(key,text) for key,text in node['attrs'] if key!=name]+[(name,value)]
        data.files[request.page] = patches(source,[(node['start'],node['start_end'],start_tag(node,attrs))])
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    design = json.loads(version['design']) if version['design'] else {}
    return await save_manual_version(project,version,data,design,'Исправлено замечание из отчёта.',user['id'],visual=True)


@router.get('/projects/{project_id}/element-options')
def element_options(project_id: str,page: str,node_id: int = Query(ge=0),version_id: int = Query(ge=1),user: dict = Depends(current_user)):
    files=storage.project_files(project_id,user['id'],version_id)['files'];require_page(files,page);doc=Document(files[page])
    if node_id>=len(doc.nodes):raise HTTPException(404,'Элемент не найден.')
    node=doc.nodes[node_id]
    try:return {mode:config(node,mode) for mode in ('mobile','hover','focus')}
    except ValueError as error:raise HTTPException(422,str(error)) from error


class MetadataRequest(VersionRequest):
    page: str = Field(max_length=300)
    title: str | None = Field(default=None,max_length=200)
    description: str | None = Field(default=None,max_length=500)
    favicon: str | None = Field(default=None,max_length=300)


@router.post('/projects/{project_id}/metadata')
async def change_metadata(project_id: str,request: MetadataRequest,user: dict = Depends(current_user)):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data=GeneratedProject.model_validate(json.loads(version['files']));require_page(data.files,request.page)
        values=request.model_dump(exclude={'base_version_id','page'},exclude_none=True)
        if request.favicon:
            if request.favicon not in data.assets:raise HTTPException(422,'Выберите favicon из изображений проекта.')
            values['favicon']=posixpath.relpath(request.favicon,posixpath.dirname(request.page) or '.')
        data.files[request.page]=set_metadata(data.files[request.page],values)
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    return await save_manual_version(project,version,data,json.loads(version['design']) if version['design'] else {},'Обновлены заголовок, описание или favicon страницы без AI.',user['id'],visual=True)


class CreateFileRequest(VersionRequest):
    name: str = Field(min_length=1,max_length=200)


@router.post('/projects/{project_id}/files')
async def create_file(project_id: str,request: CreateFileRequest,user: dict = Depends(current_user)):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data=GeneratedProject.model_validate(json.loads(version['files']))
        data.files[request.name]=new_file(request.name,data.files,data.assets)
        if sum(len(value.encode('utf-8')) for value in data.files.values())>2_000_000:
            raise ValueError('Размер исходников превышает 2 МБ.')
    except ValueError as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise HTTPException(422,str(error)) from error
    return await save_manual_version(project,version,data,json.loads(version['design']) if version['design'] else {},f'Создан файл {request.name} без AI.',user['id'])


class RemoveImageRequest(VersionRequest):
    path: str = Field(min_length=1,max_length=300)
    confirm_used: bool = False


@router.delete('/projects/{project_id}/images')
async def remove_image(project_id: str,request: RemoveImageRequest,user: dict = Depends(current_user)):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        data=GeneratedProject.model_validate(json.loads(version['files']))
        if request.path not in data.assets:
            raise HTTPException(404,'Изображение не найдено.')
        references=image_references(data.files,request.path)
        if references and not request.confirm_used:
            raise HTTPException(409,{'message':'Изображение используется. Подтвердите удаление: ссылки на него перестанут работать.','references':references})
        del data.assets[request.path]
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    return await save_manual_version(project,version,data,json.loads(version['design']) if version['design'] else {},f'Удалено изображение {request.path} без AI. Оно осталось в предыдущих версиях.',user['id'])


@router.post('/projects/{project_id}/undo-visual')
async def undo_visual(project_id: str,request: VersionRequest,user: dict = Depends(current_user)):
    return await step_visual_history(project_id, request, user, redo=False)


@router.post('/projects/{project_id}/redo-visual')
async def redo_visual(project_id: str,request: VersionRequest,user: dict = Depends(current_user)):
    return await step_visual_history(project_id, request, user, redo=True)


async def step_visual_history(project_id, request, user, redo):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'styling',None,True,request.base_version_id)
    try:
        field = 'redo_version_id' if redo else 'undo_version_id'
        if not version[field]:
            raise HTTPException(409,'Нет визуальной правки для этого действия.')
        with storage.connection() as db:
            target=storage.selected_version(db,project,version[field])
        data=GeneratedProject.model_validate(json.loads(target['files']))
        design=json.loads(target['design']) if target['design'] else {}
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation,project_id,project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    links = (version['id'], target['redo_version_id']) if redo else (target['undo_version_id'], version['id'])
    message = 'Повторена визуальная правка.' if redo else 'Отменена визуальная правка.'
    return await save_manual_version(project,version,data,design,message,user['id'],history_links=links)


@router.get('/projects/{project_id}/compare')
def compare(project_id: str,from_version: int = Query(ge=1),to_version: int = Query(ge=1),user: dict = Depends(current_user)):
    with storage.connection() as db:
        project=storage.owned_project(db,project_id,user['id'])
        before=storage.selected_version(db,project,from_version)
        after=storage.selected_version(db,project,to_version)
    return {'from_version':from_version,'to_version':to_version,**compare_versions(json.loads(before['files']),json.loads(after['files']))}


class RestoreFileRequest(VersionRequest):
    source_version_id: int = Field(ge=1)
    path: str = Field(min_length=1,max_length=300)


@router.post('/projects/{project_id}/restore-file')
async def restore_file(project_id: str, request: RestoreFileRequest, user: dict = Depends(current_user)):
    project, _, version = await run_in_threadpool(storage.begin_operation, project_id, user['id'], 'styling', None, True, request.base_version_id)
    try:
        with storage.connection() as db:
            previous = storage.selected_version(db, project, request.source_version_id)
        old_files = json.loads(previous['files'])['files']
        if request.path not in old_files:
            raise HTTPException(404, 'В выбранной версии нет этого файла.')
        data = GeneratedProject.model_validate(json.loads(version['files']))
        if request.path not in data.files:
            ensure_file_slot(request.path, data.files, data.assets)
        design = json.loads(version['design']) if version['design'] else {}
        if request.path.lower().endswith(('.html','.htm')):
            historical_design = json.loads(previous['design']) if previous['design'] else {}
            design = with_page_options(design, request.path, page_options(historical_design, request.path))
        new_content = old_files[request.path]
        if data.files.get(request.path) == new_content and design == (json.loads(version['design']) if version['design'] else {}):
            await run_in_threadpool(storage.finish_operation, project_id, project['status'])
            return await run_in_threadpool(storage.detail, project_id, user['id'])
        data.files[request.path] = new_content
        if sum(len(content.encode('utf-8')) for content in data.files.values()) > 2_000_000:
            raise ValueError('Размер исходников превышает 2 МБ.')
    except (ValueError,HTTPException) as error:
        await run_in_threadpool(storage.finish_operation, project_id, project['status'])
        raise error if isinstance(error,HTTPException) else HTTPException(422,str(error))
    return await save_manual_version(project,version,data,design,f'Восстановлен файл {request.path}.',user['id'],visual=True)


@router.post('/projects/{project_id}/deploy')
async def deploy(project_id: str, user: dict = Depends(current_user)):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'starting',None,True)
    try:
        deployment=await run_in_threadpool(start_saved_version,project,version)
        await run_in_threadpool(storage.complete,project_id,version['id'],deployment)
        return await run_in_threadpool(storage.detail,project_id,user['id'])
    except Exception as error:
        raise await run_in_threadpool(operation_failed,project_id,error) from error


@router.post('/projects/{project_id}/stop')
async def stop(project_id: str, user: dict = Depends(current_user)):
    _,saved,_=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'stopping',None,True)
    try:
        await run_in_threadpool(docker_orchestrator.stop_project,project_id,saved)
        await run_in_threadpool(storage.finish_operation,project_id,'stopped')
        return await run_in_threadpool(storage.detail,project_id,user['id'])
    except Exception as error:
        raise await run_in_threadpool(operation_failed,project_id,error) from error


@router.delete('/projects/{project_id}')
async def delete(project_id: str, request: DeleteRequest, user: dict = Depends(current_user)):
    _,saved,_=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'deleting')
    try:
        paths=await run_in_threadpool(deletion_paths,saved)
        await run_in_threadpool(docker_orchestrator.remove_project,project_id,saved)
        await run_in_threadpool(remove_project_files,paths)
        await run_in_threadpool(storage.delete_project_records,project_id,user['id'])
        return {'status':'deleted','project_id':project_id}
    except Exception as error:
        raise await run_in_threadpool(operation_failed,project_id,error) from error


@router.post('/projects/{project_id}/versions/{version_id}/preview')
async def preview_version(project_id: str, version_id: int, user: dict = Depends(current_user)):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'previewing',version_id,True)
    try:
        deployment=await run_in_threadpool(start_saved_version,project,version)
        await run_in_threadpool(storage.finish_operation,project_id,'ready',version,deployment)
        return {'version_id':version_id,'deployment':deployment}
    except Exception as error:
        raise await run_in_threadpool(operation_failed,project_id,error) from error


@router.post('/projects/{project_id}/versions/{version_id}/restore')
async def restore_version(project_id: str, version_id: int, user: dict = Depends(current_user)):
    project,_,version=await run_in_threadpool(storage.begin_operation,project_id,user['id'],'restoring',version_id,True)
    try:
        stopped=project['status']=='stopped'
        deployment=None if stopped else await run_in_threadpool(start_saved_version,project,version)
        await run_in_threadpool(storage.finish_operation,project_id,'stopped' if stopped else 'ready',version,deployment,True,'Выбрана сохранённая версия сайта. Следующие изменения будут основаны на ней.')
        return await run_in_threadpool(storage.detail,project_id,user['id'])
    except Exception as error:
        raise await run_in_threadpool(operation_failed,project_id,error) from error
