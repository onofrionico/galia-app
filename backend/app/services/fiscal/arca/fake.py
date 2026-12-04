"""ARCA de mentira para tests y para el preview local (FISCAL_FAKE_ARCA=1 con SQLite). Nunca en producción."""
import threading
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.services.fiscal.arca import ArcaUnavailable
from app.services.fiscal.arca.wsfe import CaeResult


class FakeArca:
    issued = {}  # (cuit, pos, type) -> {number: {'cae', 'cae_due', 'total', 'doc_type', 'doc_number'}}
    mode = 'approve'  # approve | reject | timeout | timeout_after_issue
    _lock = threading.Lock()

    queries = 0  # consultas de comprobante (FECompConsultar) desde el último reset

    def __init__(self, cuit=None):
        self.cuit = cuit  # cada razón social numera por su lado

    @classmethod
    def add(cls, cuit, pos, voucher_type, day, total, doc_type=99, doc_number='0'):
        """Comprobante que emitió otro sistema con el mismo CUIT (MercadoPago, un posnet...). Devuelve su número."""
        with cls._lock:
            book = cls.issued.setdefault((cuit, pos, voucher_type), {})
            number = max(book or [0]) + 1
            book[number] = {'cae': f'8{pos:04d}{voucher_type:02d}{number:07d}', 'cae_due': day + timedelta(days=10),
                            'total': Decimal(str(total)).quantize(Decimal('0.01')), 'doc_type': doc_type,
                            'doc_number': str(doc_number), 'date': day}
            return number

    def points_of_sale(self):
        with self._lock:
            numbers = sorted({pos for (cuit, pos, _t) in self.issued if cuit == self.cuit})
        return [{'number': n, 'type': 'CAE - RECE', 'blocked': False, 'closed_on': None} for n in numbers]

    @classmethod
    def reset(cls, mode='approve'):
        with cls._lock:
            cls.issued = {}
            cls.mode = mode
            cls.queries = 0

    def dummy(self):
        return {'AppServer': 'OK', 'DbServer': 'OK', 'AuthServer': 'OK'}

    def last_authorized(self, pos, voucher_type):
        with self._lock:
            return max(self.issued.get((self.cuit, pos, voucher_type), {}) or [0])

    def request_cae(self, pos, voucher_type, detail):
        mode = type(self).mode
        if mode == 'timeout':
            raise ArcaUnavailable('timeout (simulado)')
        if mode == 'reject':
            return CaeResult('R', None, None, [{'code': 10015, 'msg': 'Documento del receptor inválido'}], [])
        number = detail['CbteDesde']
        with self._lock:
            book = type(self).issued.setdefault((self.cuit, pos, voucher_type), {})
            if number != max(book or [0]) + 1:
                return CaeResult('R', None, None, [{'code': 10016, 'msg': 'Número no correlativo'}], [])
            cae = f'7{pos:04d}{voucher_type:02d}{number:07d}'
            book[number] = {'cae': cae, 'cae_due': date.today() + timedelta(days=10),
                            'total': Decimal(str(detail['ImpTotal'])).quantize(Decimal('0.01')),
                            'doc_type': detail['DocTipo'], 'doc_number': str(detail['DocNro']),
                            'date': (datetime.strptime(detail['CbteFch'], '%Y%m%d').date()
                                     if detail.get('CbteFch') else date.today())}
        if mode == 'timeout_after_issue':
            raise ArcaUnavailable('timeout después de autorizar (simulado)')
        return CaeResult('A', cae, book[number]['cae_due'], [], [])

    def query(self, voucher_type, pos, number):
        with self._lock:
            type(self).queries += 1
            found = self.issued.get((self.cuit, pos, voucher_type), {}).get(number)
            return dict(found) if found else None
