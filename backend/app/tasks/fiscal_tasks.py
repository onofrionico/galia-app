"""Sincroniza con ARCA los comprobantes de todas las razones sociales y avisa si alguna se acerca al tope.

Uso (cron de Render): cd backend && python -m app.tasks.fiscal_tasks
"""
import logging

from app.services.fiscal import arca_sync, billing
from app.services.fiscal import settings as fiscal_settings

logger = logging.getLogger(__name__)
SECONDS_PER_EMITTER = 600


def sync_all(seconds=SECONDS_PER_EMITTER):
    results = []
    for emitter in fiscal_settings.list_emitters():
        if not emitter.is_active or not emitter.cuit:
            continue
        result = arca_sync.sync_emitter(emitter, seconds=seconds)
        billing.notify_limits(emitter)
        results.append(result)
    return results


if __name__ == '__main__':
    import os

    from app import create_app

    logging.basicConfig(level=logging.INFO)
    app = create_app(os.getenv('FLASK_ENV', 'production'))
    with app.app_context():
        for item in sync_all():
            logger.info('ARCA %s', item)
