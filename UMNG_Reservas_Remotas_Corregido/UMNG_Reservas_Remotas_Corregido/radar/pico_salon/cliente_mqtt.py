# cliente_mqtt.py - Cliente MQTT 3.1.1 minimo para MicroPython (Pico W / Pico 2W)
# Basado en la API de umqtt.simple (la libreria del video de Core Electronics),
# con dos cambios para el proyecto:
#   - timeout en la conexion: si el PC con Mosquitto esta apagado, la Pico
#     no se queda bloqueada y la pagina web sigue funcionando.
#   - funciona tambien en Python de PC (sirve para probarlo con Mosquitto).
# Se llama distinto a umqtt.simple para que no lo tape la version que trae
# el firmware.
import socket
import struct
import errno


class MQTTException(Exception):
    pass


def _b(valor):
    if valor is None:
        return None
    if isinstance(valor, str):
        return valor.encode('utf-8')
    return bytes(valor)


def _largo(n):
    # Codificacion "remaining length" de MQTT (1 a 4 bytes)
    salida = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            byte |= 0x80
        salida.append(byte)
        if not n:
            return bytes(salida)


class MQTTClient:

    def __init__(self, client_id, server, port=1883, user=None, password=None,
                 keepalive=60, timeout=4):
        self.client_id = _b(client_id)
        self.server = server
        self.port = port
        self.user = _b(user)
        self.pswd = _b(password)
        self.keepalive = keepalive
        self.timeout = timeout
        self.sock = None
        self.pid = 0
        self.cb = None
        self.lw_topic = None
        self.lw_msg = None
        self.lw_qos = 0
        self.lw_retain = False

    # ---------- utilidades de socket ----------
    def _enviar(self, datos):
        self.sock.sendall(datos)

    def _leer(self, n):
        datos = b''
        while len(datos) < n:
            parte = self.sock.recv(n - len(datos))
            if not parte:
                raise OSError(-1, 'Conexion MQTT cerrada')
            datos += parte
        return datos

    def _leer_largo(self):
        n = 0
        desplazamiento = 0
        while True:
            b = self._leer(1)[0]
            n |= (b & 0x7F) << desplazamiento
            if not b & 0x80:
                return n
            desplazamiento += 7

    @staticmethod
    def _cadena(s):
        return struct.pack('!H', len(s)) + s

    def _nuevo_pid(self):
        self.pid = self.pid + 1 if self.pid < 65535 else 1
        return self.pid

    # ---------- API publica (igual a umqtt.simple) ----------
    def set_callback(self, funcion):
        self.cb = funcion

    def set_last_will(self, topic, msg, retain=False, qos=0):
        self.lw_topic = _b(topic)
        self.lw_msg = _b(msg)
        self.lw_retain = retain
        self.lw_qos = qos

    def connect(self, clean_session=True):
        direccion = socket.getaddrinfo(self.server, self.port)[0][-1]
        self.sock = socket.socket()
        self.sock.settimeout(self.timeout)
        try:
            self.sock.connect(direccion)
            banderas = 0x02 if clean_session else 0x00
            cuerpo = self._cadena(self.client_id)
            if self.lw_topic:
                banderas |= 0x04 | (self.lw_qos & 0x03) << 3
                if self.lw_retain:
                    banderas |= 0x20
                cuerpo += self._cadena(self.lw_topic) + self._cadena(self.lw_msg)
            if self.user is not None:
                banderas |= 0x80
                cuerpo += self._cadena(self.user)
                if self.pswd is not None:
                    banderas |= 0x40
                    cuerpo += self._cadena(self.pswd)
            variable = b'\x00\x04MQTT\x04' + bytes([banderas]) + struct.pack('!H', self.keepalive)
            paquete = variable + cuerpo
            self._enviar(b'\x10' + _largo(len(paquete)) + paquete)
            resp = self._leer(4)
            if resp[0] != 0x20 or resp[1] != 0x02:
                raise MQTTException('Respuesta CONNACK invalida')
            if resp[3] != 0:
                # 4 = usuario/clave incorrectos, 5 = no autorizado
                raise MQTTException('Broker rechazo la conexion, codigo {}'.format(resp[3]))
            return resp[2] & 1
        except Exception:
            self.sock.close()
            self.sock = None
            raise

    def disconnect(self):
        if self.sock is None:
            return
        try:
            self._enviar(b'\xe0\x00')
        except OSError:
            pass
        self.sock.close()
        self.sock = None

    def ping(self):
        self._enviar(b'\xc0\x00')

    def publish(self, topic, msg, retain=False, qos=0):
        topic = _b(topic)
        msg = _b(msg)
        if qos not in (0, 1):
            raise MQTTException('Solo QoS 0 y 1')
        cabecera = 0x30 | (qos << 1) | (1 if retain else 0)
        variable = self._cadena(topic)
        pid = 0
        if qos:
            pid = self._nuevo_pid()
            variable += struct.pack('!H', pid)
        paquete = variable + msg
        self._enviar(bytes([cabecera]) + _largo(len(paquete)) + paquete)
        if qos:
            while True:
                op = self.wait_msg()
                if op == 0x40 and struct.unpack('!H', self._ultimo)[0] == pid:
                    return

    def subscribe(self, topic, qos=0):
        pid = self._nuevo_pid()
        paquete = struct.pack('!H', pid) + self._cadena(_b(topic)) + bytes([qos])
        self._enviar(b'\x82' + _largo(len(paquete)) + paquete)
        while True:
            op = self.wait_msg()
            if op == 0x90 and struct.unpack('!H', self._ultimo[:2])[0] == pid:
                if self._ultimo[2] == 0x80:
                    raise MQTTException('Suscripcion rechazada: ' + str(topic))
                return

    def wait_msg(self):
        # Bloquea hasta recibir un paquete (con el timeout del socket)
        return self._procesar(self._leer(1)[0])

    def check_msg(self):
        # No bloquea: si no hay nada pendiente devuelve None
        self.sock.setblocking(False)
        try:
            primero = self.sock.recv(1)
        except OSError as exc:
            if exc.args and exc.args[0] in (errno.EAGAIN, errno.ETIMEDOUT):
                return None
            raise
        finally:
            self.sock.settimeout(self.timeout)
        if not primero:
            raise OSError(-1, 'Conexion MQTT cerrada')
        return self._procesar(primero[0])

    def _procesar(self, op):
        tipo = op & 0xF0
        largo = self._leer_largo()
        if tipo != 0x30:
            # PINGRESP, SUBACK, PUBACK...: se guarda el cuerpo y se devuelve el tipo
            self._ultimo = self._leer(largo) if largo else b''
            return tipo
        # PUBLISH recibido
        largo_topic = struct.unpack('!H', self._leer(2))[0]
        topic = self._leer(largo_topic)
        largo -= largo_topic + 2
        pid = None
        if op & 0x06:
            pid = self._leer(2)
            largo -= 2
        mensaje = self._leer(largo) if largo else b''
        if pid is not None and op & 0x06 == 0x02:
            self._enviar(b'\x40\x02' + pid)  # PUBACK
        if self.cb:
            self.cb(topic, mensaje)
        return tipo
