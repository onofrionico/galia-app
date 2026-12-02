"""Rate limit por IP, en memoria y sin dependencias.

Es por proceso (cada worker de gunicorn cuenta aparte): alcanza para frenar un abuso casual que sature
los workers que también sirven el POS, o un ataque de fuerza bruta al login. Para algo más estricto,
ponerlo en Cloudflare/Render.
"""
import logging
import threading
import time
from collections import deque
from functools import wraps

from flask import current_app, jsonify, request

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_hits = {}
_windows = {}
_MAX_KEYS = 10000
# Render está detrás de Cloudflare, que pisa estos headers con la IP que ve: el cliente no los puede inventar.
DEFAULT_IP_HEADERS = ('CF-Connecting-IP', 'True-Client-IP')
_source_logged = set()


def _ip_headers():
    configured = current_app.config.get('CLIENT_IP_HEADERS')
    if configured is None:
        return DEFAULT_IP_HEADERS
    if isinstance(configured, str):
        configured = configured.split(',')
    return tuple(h.strip() for h in configured if h and h.strip())


def _log_source(source):
    # Una vez por proceso: deja en los logs de Render de dónde sale la IP, para verificarlo en producción.
    if source not in _source_logged:
        _source_logged.add(source)
        logger.warning('Rate limit: IP del cliente tomada de %s', source)


def client_ip():
    """IP real del cliente.

    Nunca el primer valor de X-Forwarded-For: el proxy de Render no lo limpia y el cliente lo puede mandar
    a mano para esquivar el límite. Primero los headers que pone Cloudflare; si no hay, el último valor de
    X-Forwarded-For (lo agregó el proxy) y, sin proxy, la IP de la conexión.
    """
    for header in _ip_headers():
        value = request.headers.get(header, '').strip()
        if value:
            _log_source(header)
            return value
    forwarded = [part.strip() for part in request.headers.get('X-Forwarded-For', '').split(',') if part.strip()]
    if forwarded:
        _log_source('X-Forwarded-For (último)')
        return forwarded[-1]
    return request.remote_addr or 'unknown'


def enabled():
    flag = current_app.config.get('RATE_LIMIT_ENABLED')
    return (not current_app.config.get('TESTING')) if flag is None else bool(flag)


def reset():
    with _lock:
        _hits.clear()
        _windows.clear()


def _window(scope, per_seconds, now):
    """Cola de hits vigentes de (scope, IP). Llamar con _lock tomado."""
    if len(_hits) > _MAX_KEYS:
        _prune(now)
    key = (scope, client_ip())
    _windows[key] = per_seconds
    q = _hits.setdefault(key, deque())
    while q and now - q[0] > per_seconds:
        q.popleft()
    return q


def _prune(now):
    """Saca las claves vencidas (cada una con su propia ventana) y, si sigue lleno, las más viejas."""
    for k in [k for k, q in _hits.items() if not q or now - q[-1] > _windows.get(k, 0)]:
        _hits.pop(k, None)
        _windows.pop(k, None)
    if len(_hits) > _MAX_KEYS:
        oldest = sorted(_hits, key=lambda k: _hits[k][-1] if _hits[k] else 0)[:len(_hits) - _MAX_KEYS // 2]
        for k in oldest:
            _hits.pop(k, None)
            _windows.pop(k, None)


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
