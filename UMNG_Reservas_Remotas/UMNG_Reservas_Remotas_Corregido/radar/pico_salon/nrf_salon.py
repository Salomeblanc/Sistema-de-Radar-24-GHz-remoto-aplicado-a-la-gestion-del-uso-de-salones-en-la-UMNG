"""Servidor de radio del Salon 101; receptor continuo y respuestas bidireccionales.

No sustituye la logica RFID/MQTT. Se integra llamando paso() en cada ciclo
principal y pasando dos callbacks: estado() y accion(codigo, identificador).
"""
import os
import time
try:
    import ubinascii as binascii
except ImportError:
    import binascii
from config_admin_nrf import CLAVE_ADMIN_NRF
from nrf_auth import autenticar_comando
from nrf_link import crear_radio, transmitir_y_escuchar


class ControlNRFSalon:
    def __init__(self, estado, accion):
        self.radio = crear_radio()
        self.estado = estado
        self.accion = accion
        self.nonce = binascii.hexlify(os.urandom(4)).decode().upper()
        self.repetidos = []
        self.rx = 0
        self.tx = 0
        self.tx_fallos = 0
        print('[NRF SALON] LISTO canal', self.radio.leer_config()['canal'],
              'tasa', self.radio.leer_config()['vel'])

    def respuesta_estado(self, ident):
        d = self.estado()
        p = str(d.get('personas', '?'))
        if p not in ('0', '1', '2', '3'):
            p = '?'
        m = '1' if d.get('mqtt') else '0'
        modo = str(d.get('modo', 'A'))[:1]
        evento = str(d.get('evento', 'I'))[:1]
        aviso = str(d.get('aviso', '?'))[:1]
        return ('R{}:{}:{}:{}:{}:{}:{}'.format(ident, p, m, modo,
                                                evento, aviso, self.nonce)).encode()

    def procesar(self, data):
        mensaje = data.rstrip(b'\x00').decode('ascii', 'ignore')
        if mensaje.startswith('S') and len(mensaje) == 9:
            ident = mensaje[1:]
            if all(c in '0123456789ABCDEF' for c in ident):
                return self.respuesta_estado(ident)
        if mensaje.startswith('C'):
            partes = mensaje[1:].split(':')
            if len(partes) == 3:
                ident, codigo, firma = partes
                if len(ident) == 8 and len(codigo) == 1 and codigo in 'PROEL' and len(firma) == 12:
                    esperado = autenticar_comando(CLAVE_ADMIN_NRF, self.nonce,
                                                   ident, codigo)
                    if firma == esperado:
                        if ident in self.repetidos:
                            resultado = 'DUP'
                        else:
                            self.repetidos.append(ident)
                            if len(self.repetidos) > 128:
                                self.repetidos.pop(0)
                            resultado = self.accion(codigo, ident)
                        return ('A{}:{}:{}'.format(ident, codigo, resultado)).encode()
                    return ('A{}:{}:ERR'.format(ident, codigo)).encode()
        return b'ERR'

    def paso(self):
        """Atiende una solicitud por iteracion; no espera bloqueado si no hay paquetes."""
        if not self.radio.available():
            return
        try:
            msg = self.radio.recv()
            self.rx += 1
            respuesta = self.procesar(msg)
            # El emisor cambia a RX despues del ACK hardware; esperar >=5ms.
            time.sleep_ms(18)
            if transmitir_y_escuchar(self.radio, respuesta):
                self.tx += 1
            else:
                self.tx_fallos += 1
                if self.tx_fallos % 10 == 1:
                    print('[NRF SALON] ACK respuesta perdido:', self.tx_fallos)
        except Exception as exc:
            print('[NRF SALON] Error:', repr(exc))
            try:
                self.radio.start_rx()
            except Exception:
                pass
