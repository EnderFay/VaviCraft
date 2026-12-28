"""HTTP defaults for the studio and its API. Keep uploaded bodies bounded."""
from fastapi import HTTPException
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.services.site_import import MAX_ZIP_BYTES


def body_limit(path: str) -> int:
    if path == '/api/projects/import':
        return MAX_ZIP_BYTES
    if path.startswith('/api/auth/'):
        return 700_000 if path == '/api/auth/me' else 16_384
    if path.endswith('/source'):
        return 12_500_000  # 2 MB of source with JSON escaping
    if path.startswith('/api/projects/') and path.endswith('/discuss'):
        return 7_000_000  # up to 5 MB of images in base64 plus the question
    if path.endswith(('/images', '/structure')):
        return 7_000_000  # one 5 MB base64 upload plus metadata
    if path.endswith(('/elements/batch', '/elements/preview')):
        return 2_000_000
    return 256_000


class StudioPolicy:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        path = scope['path'].rstrip('/')
        api = path.startswith('/api/')

        async def send_response(message):
            if message['type'] == 'http.response.start':
                headers = MutableHeaders(scope=message)
                headers['X-Content-Type-Options'] = 'nosniff'
                headers['Referrer-Policy'] = 'no-referrer'
                headers['X-Frame-Options'] = 'DENY'
                headers['Content-Security-Policy'] = "frame-ancestors 'none'; object-src 'none'"
                headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
                if api:
                    headers['Cache-Control'] = 'no-store'
                    headers['Cross-Origin-Resource-Policy'] = 'same-origin'
            await send(message)

        if not api:
            return await self.app(scope, receive, send_response)

        request = Request(scope)
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            origin = request.headers.get('origin')
            if ((origin and origin != str(request.base_url).rstrip('/'))
                    or request.headers.get('x-vavicraft') != '1'):
                error = {'detail': 'Запрос отклонён. Откройте приложение на адресе сервера.'}
                return await JSONResponse(error, 403)(scope, receive, send_response)

        limit = body_limit(path)
        length = request.headers.get('content-length')
        detail = 'Запрос слишком большой. Уменьшите размер данных.'
        if length is not None:
            try:
                size = int(length)
                if size < 0:
                    raise ValueError
            except ValueError:
                return await JSONResponse({'detail': 'Некорректный размер запроса.'}, 400)(scope, receive, send_response)
            if size > limit:
                return await JSONResponse({'detail': detail}, 413)(scope, receive, send_response)

        async def bounded_receive():
            nonlocal limit
            message = await receive()
            if message['type'] == 'http.request':
                limit -= len(message.get('body', b''))
                if limit < 0:
                    raise HTTPException(413, detail)
            return message

        await self.app(scope, bounded_receive, send_response)
