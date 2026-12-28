"""Test submissions for the local studio preview."""
import csv
from datetime import datetime, timezone
from io import StringIO
import json
import time

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app import storage
from app.api.auth import current_user
from app.services.visual_editor import Document

router = APIRouter(prefix='/api/projects/{project_id}/submissions', tags=['Submissions'])
MAX_SUBMISSIONS = 500
SUBMISSION_INTERVAL = 3


class Submission(BaseModel):
    model_config = {'extra': 'forbid', 'str_strip_whitespace': True, 'strict': True}
    version_id: int = Field(ge=1)
    page: str = Field(min_length=1, max_length=240)
    node_id: int = Field(ge=0)
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(max_length=254, pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
    message: str = Field(default='', max_length=1000)


@router.post('', status_code=201)
def submit(project_id: str, submission: Submission, user: dict = Depends(current_user)):
    with storage.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        project = storage.owned_project(db, project_id, user['id'])
        storage.require_idle(project)
        version = storage.selected_version(db, project)
        if not version or version['id'] != submission.version_id:
            raise HTTPException(409, 'Версия сайта изменилась. Откройте актуальный предпросмотр.')
        source = json.loads(version['files'])['files'].get(submission.page)
        nodes = Document(source).nodes if source is not None and submission.page.lower().endswith(('.html', '.htm')) else []
        if submission.node_id >= len(nodes):
            raise HTTPException(404, 'Форма не найдена в сохранённой странице.')
        node = nodes[submission.node_id]
        if node['tag'] != 'form' or dict(node['attrs']).get('data-vavicraft-form') != 'contact':
            raise HTTPException(404, 'Форма не найдена в сохранённой странице.')
        count, last = db.execute('SELECT COUNT(*), MAX(created_at) FROM form_submissions WHERE project_id=?',
                                 (project_id,)).fetchone()
        now = time.time()
        if last is not None and now - last < SUBMISSION_INTERVAL:
            raise HTTPException(429, 'Повторите отправку через несколько секунд.')
        if count >= MAX_SUBMISSIONS:
            raise HTTPException(409, 'Достигнут лимит тестовых заявок для проекта.')
        row = db.execute('''INSERT INTO form_submissions(project_id,page,name,email,message,created_at)
                            VALUES(?,?,?,?,?,?)''', (project_id, submission.page, submission.name,
                            submission.email, submission.message, now))
        return {'id': row.lastrowid}


def project_submissions(project_id, user_id):
    with storage.connection() as db:
        storage.owned_project(db, project_id, user_id)
        rows = db.execute('''SELECT id,page,name,email,message,created_at FROM form_submissions
                             WHERE project_id=? ORDER BY id DESC''', (project_id,)).fetchall()
    return [dict(row) for row in rows]


@router.get('')
def list_submissions(project_id: str, user: dict = Depends(current_user)):
    return {'submissions': project_submissions(project_id, user['id'])}


def csv_cell(value):
    # Spreadsheet programs may interpret submitted text as a formula.
    return "'" + value if value.startswith(('\t', '\r', '\n')) or value.lstrip().startswith(('=', '+', '-', '@')) else value


@router.get('/csv')
def export_submissions(project_id: str, user: dict = Depends(current_user)):
    output = StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(['date_utc', 'page', 'name', 'email', 'message'])
    for row in project_submissions(project_id, user['id']):
        date = datetime.fromtimestamp(row['created_at'], timezone.utc).isoformat(timespec='seconds')
        writer.writerow([date, *(csv_cell(row[key]) for key in ('page', 'name', 'email', 'message'))])
    return Response(output.getvalue().encode('utf-8-sig'), media_type='text/csv',
                    headers={'Content-Disposition': 'attachment; filename="submissions.csv"'})
