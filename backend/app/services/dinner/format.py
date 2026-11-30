"""Formatos de la marca Galia: precios con signo y sin punto de miles ($62500), fechas en castellano."""
from decimal import Decimal

DAYS = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')
MONTHS = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
          'noviembre', 'diciembre')


def money(value):
    amount = Decimal(value or 0)
    text = f'{amount:.2f}'.rstrip('0').rstrip('.') if amount % 1 else f'{amount:.0f}'
    return f'${text}'


def long_date(day):
    return f'{DAYS[day.weekday()]} {day.day} de {MONTHS[day.month - 1]}'
