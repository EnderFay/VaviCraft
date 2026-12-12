import re
import time
from collections import defaultdict, deque
from threading import Lock
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from app import storage
from app.config import settings
from app.services.images import decode_image, MIME_TYPES

router = APIRouter(prefix='/api/auth', tags=['Account'])
COOKIE_NAME = 'vavicraft_session'
attempts = defaultdict(deque)
attempts_lock = Lock()

class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=256)

    @field_validator('email')
    @classmethod
    def valid_email(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
            raise ValueError('Введите корректный email.')
        return value

class Registration(Credentials):
    name: str = Field(min_length=1, max_length=60)

    @field_validator('name')
    @classmethod
    def valid_name(cls, value):
        if not value.strip():
            raise ValueError('Введите имя.')
        return value.strip()


class ProfileUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    avatar: str | None = Field(default=None, max_length=666_668)

    @field_validator('name')
    @classmethod
    def valid_name(cls, value):
        return Registration.valid_name(value)


def current_user(request: Request):
    return storage.session_user(request.cookies.get(COOKIE_NAME))

def limit_attempts(request):
    ip = request.client.host if request.client else 'local'
    with attempts_lock:
        now = time.monotonic()
        for key in list(attempts):
            if not attempts[key] or attempts[key][-1] <= now - 60:
                del attempts[key]
        queue = attempts[ip]
        while queue and queue[0] <= now - 60:
            queue.popleft()
        if len(queue) >= 15:
            raise HTTPException(429, 'Слишком много попыток. Подождите минуту.',
                                headers={'Retry-After': str(int(queue[0] + 60 - now) + 1)})
        queue.append(now)

def login_session(response, user, request):
    storage.revoke_session(request.cookies.get(COOKIE_NAME))
    token = storage.create_session(user['id'])
    response.set_cookie(COOKIE_NAME, token, max_age=storage.SESSION_SECONDS, httponly=True,
                        secure=settings.COOKIE_SECURE or request.url.scheme == 'https', samesite='strict', path='/api')
    return {'user': user}

@router.post('/register', status_code=201)
def register(data: Registration, request: Request, response: Response):
    limit_attempts(request)
    return login_session(response, storage.register(data.name, data.email, data.password), request)

@router.post('/login')
def login(data: Credentials, request: Request, response: Response):
    limit_attempts(request)
    return login_session(response, storage.authenticate(data.email, data.password), request)

@router.get('/me')
def me(user: dict = Depends(current_user)):
    return {'user': user}


@router.patch('/me')
def update_profile(data: ProfileUpdate, user: dict = Depends(current_user)):
    if data.avatar is not None:
        try:
            raw, _ = decode_image(data.avatar)
            if len(raw) > 500_000:
                raise ValueError('Фото профиля должно быть до 500 КБ.')
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    return {'user': storage.update_profile(user['id'], data.name, data.avatar, 'avatar' in data.model_fields_set)}


@router.get('/avatar')
def avatar(user: dict = Depends(current_user)):
    encoded = storage.profile_avatar(user['id'])
    if not encoded:
        raise HTTPException(404, 'Фото профиля не загружено.')
    raw, extension = decode_image(encoded)
    return Response(raw, media_type=MIME_TYPES[extension],
                    headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


@router.post('/logout')
def logout(request: Request, response: Response):
    storage.revoke_session(request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path='/api')
    return {'status': 'success'}
