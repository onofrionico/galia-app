"""Cuándo se puede canjear un premio: días de la semana, franja horaria y período de fechas.

Todo se evalúa en la hora de Argentina, con el día del calendario (no el día comercial de la caja). Un premio sin
nada cargado se canjea siempre. Fuera de su ventana el premio no se puede canjear; si ya terminó su período, ni
la caja ni la carta lo muestran.
"""
from datetime import date, time

from app.services.loyalty.errors import LoyaltyError
from app.utils.timezone_utils import get_current_time_argentina

DAY_NAMES = {1: 'lun', 2: 'mar', 3: 'mié', 4: 'jue', 5: 'vie', 6: 'sáb', 7: 'dom'}


def now_local():
    """Ahora en Argentina, sin zona (para comparar con las fechas y horas del premio)."""
    return get_current_time_argentina().replace(tzinfo=None)


def has_ended(reward, today):
    return reward.ends_on is not None and today > reward.ends_on


def is_available(reward, at):
    today = at.date()
    if reward.starts_on is not None and today < reward.starts_on:
        return False
    if has_ended(reward, today):
        return False
    days = reward.weekdays
    if days and at.isoweekday() not in days:
        return False
    if reward.available_from is not None and reward.available_until is not None:
        if not reward.available_from <= at.time() < reward.available_until:
            return False
    return True


def _date(d):
    return f'{d.day}/{d.month}/{d.year}'


def _hour(t):
    return f'{t.hour}' if t.minute == 0 else f'{t.hour}:{t.minute:02d}'


def _days_label(days):
    if not days or len(days) == 7:
        return None
    if len(days) >= 3 and days == list(range(days[0], days[-1] + 1)):
        return f'{DAY_NAMES[days[0]]} a {DAY_NAMES[days[-1]]}'
    names = [DAY_NAMES[d] for d in days]
    return names[0] if len(names) == 1 else f'{", ".join(names[:-1])} y {names[-1]}'


def label(reward, today=None):
    """Texto como "lun a jue · de 13 a 16 h · hasta 1/3/2027". None si el premio se canjea siempre."""
    parts = []
    days = _days_label(reward.weekdays)
    if days:
        parts.append(days)
    if reward.available_from is not None and reward.available_until is not None:
        parts.append(f'de {_hour(reward.available_from)} a {_hour(reward.available_until)} h')
    if reward.starts_on is not None and (today is None or reward.starts_on > today):
        parts.append(f'desde {_date(reward.starts_on)}')
    if reward.ends_on is not None:
        parts.append(f'hasta {_date(reward.ends_on)}')
    return ' · '.join(parts) or None


def require_available(reward, at):
    if is_available(reward, at):
        return
    if has_ended(reward, at.date()):
        raise LoyaltyError(f'El premio {reward.name} terminó el {_date(reward.ends_on)}')
    raise LoyaltyError(f'{reward.name} se canjea solo {label(reward, at.date())}')


# --- Validación de lo que carga el admin -------------------------------------------------------------------------

def _parse_weekdays(value):
    if value is None:
        return None
    if not isinstance(value, list):
        raise LoyaltyError('Los días tienen que ser una lista')
    try:
        days = sorted({int(d) for d in value if not isinstance(d, bool)})
    except (TypeError, ValueError):
        raise LoyaltyError('Los días tienen que ser números del 1 (lunes) al 7 (domingo)')
    if any(d < 1 or d > 7 for d in days):
        raise LoyaltyError('Los días tienen que ser números del 1 (lunes) al 7 (domingo)')
    if not days or len(days) == 7:
        return None  # todos los días
    return ','.join(str(d) for d in days)


def _parse_time(value, label_):
    if value in (None, ''):
        return None
    try:
        return time.fromisoformat(str(value)).replace(second=0, microsecond=0)
    except ValueError:
        raise LoyaltyError(f'{label_} tiene que ser una hora (HH:MM)')


def _parse_date(value, label_):
    if value in (None, ''):
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise LoyaltyError(f'{label_} tiene que ser una fecha (AAAA-MM-DD)')


def parse_fields(data, reward=None):
    """Campos de horario que vienen en `data`, validados junto con los que el premio ya tiene."""
    fields = {}
    if 'weekdays' in data:
        fields['available_weekdays'] = _parse_weekdays(data.get('weekdays'))
    if 'available_from' in data:
        fields['available_from'] = _parse_time(data.get('available_from'), 'El horario de inicio')
    if 'available_until' in data:
        fields['available_until'] = _parse_time(data.get('available_until'), 'El horario de fin')
    if 'starts_on' in data:
        fields['starts_on'] = _parse_date(data.get('starts_on'), 'La fecha de inicio')
    if 'ends_on' in data:
        fields['ends_on'] = _parse_date(data.get('ends_on'), 'La fecha de fin')

    def final(name):
        return fields[name] if name in fields else (getattr(reward, name) if reward is not None else None)

    start, end = final('available_from'), final('available_until')
    if (start is None) != (end is None):
        raise LoyaltyError('Cargá el horario de inicio y el de fin, o ninguno de los dos')
    if start is not None and start >= end:
        raise LoyaltyError('El horario de fin tiene que ser después del de inicio')
    first, last = final('starts_on'), final('ends_on')
    if first is not None and last is not None and last < first:
        raise LoyaltyError('La fecha de fin no puede ser anterior a la de inicio')
    return fields


def to_dict(reward, at=None):
    at = at or now_local()
    return {
        'weekdays': reward.weekdays,
        'available_from': reward.available_from.strftime('%H:%M') if reward.available_from else None,
        'available_until': reward.available_until.strftime('%H:%M') if reward.available_until else None,
        'starts_on': reward.starts_on.isoformat() if reward.starts_on else None,
        'ends_on': reward.ends_on.isoformat() if reward.ends_on else None,
        'schedule': label(reward, at.date()),
        'available_now': is_available(reward, at),
        'ended': has_ended(reward, at.date()),
    }


def visible_rewards(rewards, at):
    """Premios activos que todavía no terminaron su período (los que se muestran en la caja y la carta)."""
    return [r for r in rewards if not has_ended(r, at.date())]

