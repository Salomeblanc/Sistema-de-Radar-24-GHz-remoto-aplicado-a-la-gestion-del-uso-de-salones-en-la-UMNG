"""HMAC-SHA256 truncado: compatible Python 3 y MicroPython.
Formato del protocolo: corto para cargas de 32 bytes del NRF24L01.
La clave debe ser secreta. No sustituye control de acceso institucional.
"""
try:
    import uhashlib as _hash
except ImportError:
    import hashlib as _hash
try:
    import ubinascii as _bin
except ImportError:
    import binascii as _bin


def _sha(data):
    h = _hash.sha256(data)
    return h.digest()


def hmac_hex(clave, mensaje, nhex=12):
    clave = clave.encode() if isinstance(clave, str) else clave
    mensaje = mensaje.encode() if isinstance(mensaje, str) else mensaje
    if len(clave) > 64:
        clave = _sha(clave)
    clave += b'\x00' * (64 - len(clave))
    dentro = bytes((v ^ 0x36) for v in clave)
    fuera = bytes((v ^ 0x5c) for v in clave)
    return _bin.hexlify(_sha(fuera + _sha(dentro + mensaje))).decode()[:nhex].upper()


def autenticar_comando(clave, nonce, identificador, codigo):
    return hmac_hex(clave, 'NRF|{}|{}|{}'.format(nonce, identificador, codigo), 12)


def autenticar_liberacion(clave, salon, solicitud_id):
    return hmac_hex(clave, 'SQL|{}|{}|LIBERAR'.format(salon, solicitud_id), 24)


def clave_configurada(clave):
    return isinstance(clave, str) and len(clave) >= 32 and not clave.startswith('CAMBIAR')
