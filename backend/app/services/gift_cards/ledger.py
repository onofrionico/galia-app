"""Libro de saldo de las gift cards: `gift_card_movements` es la única fuente de verdad del saldo.

Ninguna función hace commit: las llaman los servicios de gift cards y del POS dentro de su transacción."""
from decimal import Decimal

from sqlalchemy import func

from app.extensions import db
from app.models.gift_cards import GiftCard, GiftCardMovement
from app.services.pos.common import now

ZERO = Decimal('0')
PREFIX = 'GIFT'


def balance(card_id):
    total = db.session.query(func.coalesce(func.sum(GiftCardMovement.amount), 0)).filter(
        GiftCardMovement.gift_card_id == card_id).scalar()
    return Decimal(str(total or 0))


def balances(card_ids):
    """{card_id: saldo} en una sola consulta (las tarjetas sin movimientos no aparecen: saldo 0)."""
    if not card_ids:
        return {}
    rows = (db.session.query(GiftCardMovement.gift_card_id, func.sum(GiftCardMovement.amount))
            .filter(GiftCardMovement.gift_card_id.in_(card_ids)).group_by(GiftCardMovement.gift_card_id).all())
    return {card_id: Decimal(str(total or 0)) for card_id, total in rows}


def lock_card(card_id):
    """Bloquea la fila de la tarjeta (Postgres) para que dos cobros simultáneos no gasten el mismo saldo."""
    return (db.session.query(GiftCard).filter(GiftCard.id == card_id).with_for_update()
            .populate_existing().first())


def status(card, card_balance, today):
    """'voided' > 'inactive' (sin habilitar) > 'expired' > 'depleted' (sin saldo) > 'active'."""
    if card.voided_at is not None:
        return 'voided'
    if card.activated_at is None:
        return 'inactive'
    if card.expires_at is not None and card.expires_at < today:
        return 'expired'
    if card_balance <= 0:
        return 'depleted'
    return 'active'


def _unreversed_redeem(payment_id):
    reversed_ids = db.session.query(GiftCardMovement.reversal_of_id).filter(
        GiftCardMovement.reversal_of_id.isnot(None))
    return (GiftCardMovement.query.filter_by(kind='redeem', pos_payment_id=payment_id)
            .filter(~GiftCardMovement.id.in_(reversed_ids)).order_by(GiftCardMovement.id).first())


def reverse_for_payment(payment, user):
    """Si `payment` consumió saldo de una gift card, se lo devuelve a la tarjeta. Devuelve la reversión o None."""
    if payment.id is None:
        return None
    movement = _unreversed_redeem(payment.id)
    if movement is None:
        return None
    lock_card(movement.gift_card_id)
    reversal = GiftCardMovement(gift_card_id=movement.gift_card_id, kind='redeem_reversal', amount=-movement.amount,
                                pos_payment_id=payment.id, pos_sale_id=movement.pos_sale_id,
                                reversal_of_id=movement.id, user_id=user.id, created_at=now())
    db.session.add(reversal)
    db.session.flush()
    return reversal
