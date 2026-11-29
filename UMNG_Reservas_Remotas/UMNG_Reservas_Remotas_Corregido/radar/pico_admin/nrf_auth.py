"""HMAC-SHA256 truncado, compatible con MicroPython y Python de escritorio."""
try:
    import uhashlib as hashlib
except ImportError:
    import hashlib
try:
    import ubinascii as binascii
except ImportError:
    import binascii


def sha256(d):
    return hashlib.sha256(d).digest()


def hmac_hex(clave, mensaje, nhex):
    clave = clave.encode() if isinstance(clave, str) else clave
    mensaje = mensaje.encode() if isinstance(mensaje, str) else mensaje
    if len(clave) > 64:
        clave = sha256(clave)
    clave += b'\x00' * (64 - len(clave))
    ki = bytes((a ^ 0x36) for a in clave)
    ko = bytes((a ^ 0x5c) for a in clave)
    return binascii.hexlify(sha256(ko + sha256(ki + mensaje))).decode().upper()[:nhex]


def autenticar_comando(clave, nonce, ident, codigo):
    return hmac_hex(clave, 'NRF|{}|{}|{}'.format(nonce, ident, codigo), 12)


def autenticar_liberacion(clave, salon, solicitud_id):
    return hmac_hex(clave, 'SQL|{}|{}|LIBERAR'.format(salon, solicitud_id), 24)
