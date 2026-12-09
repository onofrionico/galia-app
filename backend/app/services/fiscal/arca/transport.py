"""Transporte HTTP para los web services de ARCA.

El servidor de WSFEv1 de producción (servicios1.afip.gov.ar) negocia Diffie-Hellman de 1024 bits, que OpenSSL 3
rechaza con su nivel de seguridad por defecto (`DH_KEY_TOO_SMALL`). Para estas conexiones se baja el nivel a 1,
manteniendo la verificación del certificado y del nombre del servidor.
"""
import ssl

from requests import Session
from requests.adapters import HTTPAdapter

TIMEOUT = 10
OPERATION_TIMEOUT = 30
CIPHERS = 'DEFAULT@SECLEVEL=1'


def ssl_context():
    context = ssl.create_default_context()
    context.set_ciphers(CIPHERS)
    return context


class ArcaAdapter(HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        kwargs['ssl_context'] = ssl_context()
        return super().init_poolmanager(*args, **kwargs)

    def proxy_manager_for(self, *args, **kwargs):
        kwargs['ssl_context'] = ssl_context()
        return super().proxy_manager_for(*args, **kwargs)


def session():
    http = Session()
    http.mount('https://', ArcaAdapter())
    return http


def transport():
    from zeep.transports import Transport
    return Transport(session=session(), timeout=TIMEOUT, operation_timeout=OPERATION_TIMEOUT)
