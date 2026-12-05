"""Rate limit por IP, en memoria y sin dependencias.

Es por proceso (cada worker de gunicorn cuenta aparte): alcanza para frenar un abuso casual que sature
los workers que también sirven el POS, o un ataque de fuerza bruta al login. Para algo más estricto,
ponerlo en Cloudflare/Render.
"""
import threading
import time
from collections import deque
from functools import wraps

from flask import current_app, jsonify, request

_lock = threading.Lock()
_hits = {}
_MAX_KEYS = 10000


def client_ip():
    # Detrás del proxy de Render la IP real es la primera de X-Forwarded-For.
    forwarded = request.headers.get('X-Forwarded-For', '')
    return (forwarded.split(',')[0].strip() or request.remote_addr or 'unknown')


def enabled():
    flag = current_app.config.get('RATE_LIMIT_ENABLED')
    return (not current_app.config.get('TESTING')) if flag is None else bool(flag)


def reset():
    with _lock:
        _hits.clear()


def _window(scope, per_seconds, now):
    """Cola de hits vigentes de (scope, IP). Llamar con _lock tomado."""
    if len(_hits) > _MAX_KEYS:
        for k in [k for k, q in _hits.items() if not q or now - q[-1] > per_seconds]:
            del _hits[k]
    q = _hits.setdefault((scope, client_ip()), deque())
    while q and now - q[0] > per_seconds:
        q.popleft()
    return q


def retry_after(scope, limit, per_seconds):
    """Segundos a esperar si la IP ya llegó a `limit` hits en la ventana; None si todavía puede."""
    now = time.monotonic()
    with _lock:
        q = _window(scope, per_seconds, now)
        if len(q) >= limit:
            return max(1, int(per_seconds - (now - q[0])))
    return None


def register_hit(scope, per_seconds):
    now = time.monotonic()
    with _lock:
        _window(scope, per_seconds, now).append(now)


def too_many_requests(retry, message='Demasiados pedidos, probá de nuevo en un momento'):
    resp = jsonify({'error': message})
    resp.status_code = 429
    resp.headers['Retry-After'] = str(retry)
    return resp


def rate_limit(limit, per_seconds=60, scope=None):
    """Máximo `limit` pedidos cada `per_seconds` por IP (y por `scope`, por defecto el endpoint)."""
    def decorator(f):
        name = scope or f.__name__

        @wraps(f)
        def wrapper(*args, **kwargs):
            if not enabled():
                return f(*args, **kwargs)
            now = time.monotonic()
            with _lock:
                q = _window(name, per_seconds, now)
                if len(q) >= limit:
                    return too_many_requests(max(1, int(per_seconds - (now - q[0]))))
                q.append(now)
            return f(*args, **kwargs)
        return wrapper
    return decorator
