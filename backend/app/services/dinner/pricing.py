"""Total y seña de una reserva. El backend es la única fuente: el navegador solo muestra una estimación."""
from decimal import ROUND_CEILING, Decimal


def totals(event, guests):
    """(total, seña) para `guests` (dicts con `pairing`). La seña se redondea hacia arriba a peso entero."""
    pairings = sum(1 for guest in guests if guest.get('pairing'))
    total = Decimal(len(guests)) * Decimal(event.menu_price) + Decimal(pairings) * Decimal(event.pairing_price)
    deposit = (total * Decimal(event.deposit_percent) / Decimal(100)).quantize(Decimal('1'), rounding=ROUND_CEILING)
    return total.quantize(Decimal('0.01')), deposit.quantize(Decimal('0.01'))
