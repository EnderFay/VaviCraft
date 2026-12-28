"""Durable generation queue, progress and provider-reported token counts."""
import json
import time
from fastapi import HTTPException
from app import storage
from app.services.images import model_context


def initialize(db):
    db.executescript('''
        CREATE TABLE IF NOT EXISTS generation_jobs (
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            user_id TEXT NOT NULL REFERENCES users(id), prompt TEXT NOT NULL,
            model TEXT NOT NULL, provider TEXT NOT NULL, status TEXT NOT NULL,
            stage TEXT NOT NULL, created_at REAL NOT NULL, started_at REAL,
            finished_at REAL, error TEXT, error_code INTEGER,
            context_version_id INTEGER, version_id INTEGER,
            input_tokens INTEGER, output_tokens INTEGER, total_tokens INTEGER,
            usage_state TEXT NOT NULL DEFAULT 'not_sent', actual_model TEXT);
        CREATE INDEX IF NOT EXISTS jobs_queue ON generation_jobs(status,created_at,id);
        CREATE INDEX IF NOT EXISTS jobs_project ON generation_jobs(project_id,created_at);
    ''')
    columns = {row['name'] for row in db.execute('PRAGMA table_info(generation_jobs)')}
    if 'memory' not in columns:
        db.execute("ALTER TABLE generation_jobs ADD COLUMN memory TEXT NOT NULL DEFAULT '{}'")
    if 'kind' not in columns:
        db.execute("ALTER TABLE generation_jobs ADD COLUMN kind TEXT NOT NULL DEFAULT 'site'")
    if 'diagnostic' not in columns:
        db.execute('ALTER TABLE generation_jobs ADD COLUMN diagnostic TEXT')
    if 'account_tokens_charged' not in columns:
        db.execute('ALTER TABLE generation_jobs ADD COLUMN account_tokens_charged INTEGER NOT NULL DEFAULT 0')
    message='Сервер остановился во время генерации. Запрос не повторялся автоматически; расход проверьте в кабинете провайдера.'
    db.execute("UPDATE generation_jobs SET status='interrupted',stage='interrupted',finished_at=?,error=?,error_code=503,diagnostic='interrupted' WHERE status='running'",(time.time(),message))


def create(db,job_id,project_id,user_id,prompt,model,provider,previous,background,kind='site',memory=None):
    if not background and db.execute("SELECT 1 FROM generation_jobs WHERE status='running' LIMIT 1").fetchone():
        raise HTTPException(409,'Уже выполняется генерация. Отправьте задание в фоновую очередь.')
    now=time.time()
    db.execute('''INSERT INTO generation_jobs(id,project_id,user_id,prompt,model,provider,status,stage,created_at,started_at,context_version_id,kind,memory)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
               (job_id,project_id,user_id,prompt,model,provider,'queued' if background else 'running',
                'queued' if background else 'validating',now,None if background else now,previous['id'] if previous else None,kind,json.dumps(memory or {},ensure_ascii=False)))


def get(job_id):
    with storage.connection() as db:
        row=db.execute('SELECT * FROM generation_jobs WHERE id=?',(job_id,)).fetchone()
        if not row:
            raise RuntimeError('Задание не найдено.')
        job=dict(row)
        job['memory']=json.loads(job['memory'])
        previous=db.execute('SELECT prompt,files,design FROM versions WHERE id=? AND project_id=?',(job['context_version_id'],job['project_id'])).fetchone()
        saved=json.loads(previous['files']) if previous else {}
        job['assets']=saved.get('assets', {})
        job['context_design']=json.loads(previous['design']) if previous and previous['design'] else {}
        job['history']=[{'role':'user','content':previous['prompt']},{'role':'assistant','content':json.dumps(model_context(saved),ensure_ascii=False)}] if previous else []
        return job


def latest(db,project_id):
    row=db.execute("SELECT * FROM generation_jobs WHERE project_id=? AND kind='site' ORDER BY created_at DESC,id DESC LIMIT 1",(project_id,)).fetchone()
    if not row:
        return None
    job=dict(row)
    job.pop('user_id'); job.pop('context_version_id'); job.pop('memory')
    if job['status']=='queued':
        job['queue_position']=db.execute("SELECT count(*) FROM generation_jobs WHERE status='queued' AND (created_at<? OR (created_at=? AND id<=?))",(job['created_at'],job['created_at'],job['id'])).fetchone()[0]
    return job


def claim_next():
    with storage.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute("SELECT 1 FROM generation_jobs WHERE status='running' LIMIT 1").fetchone():
            return None
        row=db.execute("SELECT id FROM generation_jobs WHERE status='queued' ORDER BY created_at,id LIMIT 1").fetchone()
        if not row:
            return None
        db.execute("UPDATE generation_jobs SET status='running',stage='validating',started_at=? WHERE id=?",(time.time(),row['id']))
        return row['id']


def release_claim(job_id):
    with storage.connection() as db:
        db.execute("UPDATE generation_jobs SET status='queued',stage='queued',started_at=NULL WHERE id=? AND status='running' AND stage='validating' AND usage_state='not_sent'",(job_id,))


def stage(job_id,value):
    with storage.connection() as db:
        db.execute('UPDATE generation_jobs SET stage=? WHERE id=? AND status=\'running\'',(value,job_id))
        if value=='generating':
            db.execute("UPDATE generation_jobs SET usage_state='unknown' WHERE id=? AND usage_state='not_sent'",(job_id,))


def usage(job_id,data):
    with storage.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        previous = db.execute('SELECT user_id,account_tokens_charged,usage_state FROM generation_jobs WHERE id=?', (job_id,)).fetchone()
        if previous is None:
            return
        if previous['usage_state'] == 'reported' and data['state'] != 'reported':
            return
        total = data.get('total_tokens')
        charged = total if data['state'] == 'reported' and total is not None else previous['account_tokens_charged']
        db.execute('''UPDATE generation_jobs SET input_tokens=?,output_tokens=?,total_tokens=?,usage_state=?,actual_model=?,account_tokens_charged=? WHERE id=?''',
                   (data.get('input_tokens'),data.get('output_tokens'),total,data['state'],data.get('actual_model'),charged,job_id))
        difference = charged - previous['account_tokens_charged']
        if difference:
            db.execute('UPDATE users SET tokens_used=tokens_used+? WHERE id=?', (difference,previous['user_id']))


def version(job_id,version_id):
    with storage.connection() as db:
        db.execute('UPDATE generation_jobs SET version_id=? WHERE id=?',(version_id,job_id))


def finish(db,job_id,status,error=None,error_code=None,diagnostic=None):
    db.execute('UPDATE generation_jobs SET status=?,stage=?,finished_at=?,error=?,error_code=?,diagnostic=? WHERE id=?',
               (status,status,time.time(),error,error_code,diagnostic,job_id))


def stats(project_id,user_id):
    with storage.connection() as db:
        storage.owned_project(db,project_id,user_id)
        summary=dict(db.execute('''SELECT count(*) AS requests,coalesce(sum(input_tokens),0) AS input_tokens,
            coalesce(sum(output_tokens),0) AS output_tokens,coalesce(sum(total_tokens),0) AS total_tokens,
            sum(CASE WHEN usage_state='unknown' THEN 1 ELSE 0 END) AS unknown_requests
            FROM generation_jobs WHERE project_id=?''',(project_id,)).fetchone())
        summary['unknown_requests']=summary['unknown_requests'] or 0
        rows=[dict(row) for row in db.execute('''SELECT id,prompt,model,actual_model,provider,kind,status,created_at,finished_at,
            input_tokens,output_tokens,total_tokens,usage_state FROM generation_jobs WHERE project_id=? ORDER BY created_at DESC,id DESC LIMIT 100''',(project_id,))]
        groups=[dict(row) for row in db.execute('''SELECT provider,model,count(*) AS requests,coalesce(sum(total_tokens),0) AS total_tokens
            FROM generation_jobs WHERE project_id=? GROUP BY provider,model''',(project_id,))]
        legacy=db.execute('''SELECT count(*) FROM versions v WHERE project_id=? AND design IS NULL AND NOT EXISTS
            (SELECT 1 FROM generation_jobs j WHERE j.version_id=v.id)''',(project_id,)).fetchone()[0]
        return {'summary':summary,'requests':rows,'by_model':groups,'legacy_versions':legacy}
