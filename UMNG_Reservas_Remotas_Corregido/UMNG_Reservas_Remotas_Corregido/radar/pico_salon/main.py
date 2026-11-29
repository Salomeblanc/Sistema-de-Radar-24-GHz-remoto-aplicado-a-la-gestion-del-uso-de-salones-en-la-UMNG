# UMNG - Pico 2 W, MQTT, lector RC522 y radar RD03D (MicroPython).
# La reserva y la autorizacion horaria se deciden SOLO en el PC.
# La Pico NO guarda estudiantes.json ni permite acceso sin respuesta vigente.
# El UID es una identificacion de demostracion; no usar como control de puerta real.
from machine import Pin, SPI, SoftI2C
import network
import time
import json
from nrf_salon import ControlNRFSalon
from nrf_auth import autenticar_liberacion
from config_admin_nrf import CLAVE_ADMIN_NRF
from cliente_mqtt import MQTTClient
from config_pico import (MODO_RED, WIFI_SSID, WIFI_CLAVE, AP_SSID, AP_CLAVE, AP_CANAL,
                         MQTT_BROKER, MQTT_PUERTO, MQTT_USUARIO, MQTT_CLAVE,
                         SALON, USAR_RADAR, RADAR_MAX_DISTANCIA_M)

BASE = 'umng/salones/' + SALON
MQTT_REINTENTO_MS = 15000
MQTT_KEEPALIVE = 60
RADAR_CADA_MS = 1000
OCUPACION_CADA_MS = 10000
RESPUESTA_MAX_MS = 6500

class RC522:
    """Lector RC522 SPI, implementacion para UID de 4 bytes."""
    def __init__(self, spi, cs, rst):
        self.spi, self.cs, self.rst = spi, cs, rst
        self.cs.value(1)
        self.rst.value(0)
        time.sleep_ms(50)
        self.rst.value(1)
        time.sleep_ms(50)
        self.write(0x01, 0x0F)
        time.sleep_ms(50)
        for reg, val in ((0x2A, 0x8D), (0x2B, 0x3E), (0x2C, 0),
                         (0x2D, 30), (0x15, 0x40), (0x11, 0x3D)):
            self.write(reg, val)
        self.antenna_on()

    def write(self, reg, val):
        self.cs.value(0)
        self.spi.write(bytes([(reg << 1) & 0x7E, val]))
        self.cs.value(1)

    def read(self, reg):
        recibido = bytearray(2)
        self.cs.value(0)
        self.spi.write_readinto(bytes([((reg << 1) & 0x7E) | 0x80, 0]), recibido)
        self.cs.value(1)
        return recibido[1]

    def set_bits(self, reg, mask):
        self.write(reg, self.read(reg) | mask)

    def clear_bits(self, reg, mask):
        self.write(reg, self.read(reg) & (~mask & 0xFF))

    def antenna_on(self):
        if not (self.read(0x14) & 0x03):
            self.set_bits(0x14, 0x03)

    def transceive(self, datos, bits_finales=0):
        self.write(0x02, 0xF7)
        self.write(0x04, 0x7F)
        self.set_bits(0x0A, 0x80)
        self.write(0x01, 0x00)
        for byte in datos:
            self.write(0x09, byte)
        self.write(0x0D, bits_finales)
        self.write(0x01, 0x0C)
        self.set_bits(0x0D, 0x80)
        irq = 0
        for _ in range(2000):
            irq = self.read(0x04)
            if irq & 0x31:
                break
        self.clear_bits(0x0D, 0x80)
        if not (irq & 0x30):
            return None
        if self.read(0x06) & 0x1B:
            return None
        cantidad = self.read(0x0A)
        return [self.read(0x09) for _ in range(cantidad)]

    def crc(self, datos):
        self.write(0x05, 0x7F)
        self.set_bits(0x0A, 0x80)
        self.write(0x01, 0)
        for byte in datos:
            self.write(0x09, byte)
        self.write(0x01, 0x03)
        for _ in range(255):
            if self.read(0x05) & 0x04:
                break
        return [self.read(0x22), self.read(0x21)]

    def request(self):
        respuesta = self.transceive([0x52], 7)
        return respuesta if respuesta and len(respuesta) == 2 else None

    def anticoll(self):
        self.clear_bits(0x0E, 0x80)
        respuesta = self.transceive([0x93, 0x20])
        if respuesta and len(respuesta) == 5:
            if respuesta[0] ^ respuesta[1] ^ respuesta[2] ^ respuesta[3] == respuesta[4]:
                return respuesta
        return None

    def select(self, uid5):
        datos = [0x93, 0x70] + uid5
        datos += self.crc(datos)
        respuesta = self.transceive(datos)
        return respuesta[0] if respuesta and len(respuesta) == 3 else None

    def halt(self):
        datos = [0x50, 0x00]
        datos += self.crc(datos)
        self.transceive(datos)

# ---------- Perifericos ----------
spi = SPI(0, baudrate=1000000, polarity=0, phase=0,
          sck=Pin(18), mosi=Pin(19), miso=Pin(16))
lector = RC522(spi, Pin(17, Pin.OUT), Pin(20, Pin.OUT))
if lector.read(0x37) in (0, 0xff):
    raise RuntimeError('RC522 no responde: revisar 3V3 y SPI0')

oled = None
try:
    from ssd1306 import SSD1306_I2C
    i2c = SoftI2C(sda=Pin(14), scl=Pin(15), freq=50000)
    if 0x3C in i2c.scan():
        oled = SSD1306_I2C(128, 64, i2c, addr=0x3C)
except Exception as exc:
    print('OLED opcional no disponible:', exc)

radar = None
if USAR_RADAR:
    try:
        from rd03d import RD03D
        radar = RD03D(uart_id=1, tx_pin=4, rx_pin=5, multi_mode=True)
    except Exception as exc:
        print('Radar no disponible:', exc)

ultimo_evento = 'Listo'
radar_datos = None
radar_ultimo_ms = time.ticks_ms()
reporte_ultimo_ms = time.ticks_ms()
mqtt = None
mqtt_ok = False
mqtt_intento_ms = time.ticks_ms() - MQTT_REINTENTO_MS
mqtt_ping_ms = time.ticks_ms()
pendiente = None
secuencia = 0
ultimo_uid = None
sin_tarjeta = 0
modo_admin = 'A'  # A activo, P pausa, O espera logica sin MQTT
radio_admin = None
ultimo_evento_radio = 'I'
aviso_reserva = '?'
ultimo_radar_valido_ms = None
solicitud_admin_pendiente = None
solicitud_admin_desde = None
apagar_mqtt_pendiente = False


def pantalla():
    if oled is None:
        return
    try:
        oled.fill(0)
        oled.text('UMNG SALON ' + SALON, 0, 0)
        oled.hline(0, 11, 128, 1)
        oled.text('MQTT: ' + ('OK' if mqtt_ok else 'SIN RED'), 0, 17)
        oled.text('Obj: ' + (str(radar_datos['personas']) if radar_datos and modo_admin == 'A' else '--') + ' M:' + modo_admin, 0, 29)
        oled.text(('ESPERANDO...' if pendiente else 'ACERQUE CARNE'), 0, 41)
        oled.text(ultimo_evento[:20], 0, 54)
        oled.show()
    except OSError as exc:
        # Si falla la OLED no se detienen RFID ni MQTT.
        print('Error OLED:', exc)


def evento(nombre, detalle='', id_estudiante=''):
    global ultimo_evento, ultimo_evento_radio
    ultimo_evento = nombre
    ultimo_evento_radio = ('P' if nombre == 'ACCESO PERMITIDO' else
                           'D' if nombre == 'ACCESO DENEGADO' else
                           'V' if nombre == 'VERIFICANDO' else 'I')
    print('[RFID]', nombre, detalle)
    pantalla()
    publicar('eventos', {'salon': SALON,
        'tipo': nombre.lower().replace(' ', '_'),
        'detalle': detalle, 'id': id_estudiante, 'estado': 'consulta_remota'})


def publicar(sufijo, datos, retain=False):
    if mqtt is None or not mqtt_ok:
        return False
    if not isinstance(datos, (str, bytes)):
        datos = json.dumps(datos)
    try:
        mqtt.publish(BASE + '/' + sufijo, datos, retain=retain)
        return True
    except Exception as exc:
        print('Error MQTT publicar:', exc)
        desconectar()
        return False


def al_mensaje(topic, mensaje):
    global pendiente, solicitud_admin_pendiente, solicitud_admin_desde
    global ultimo_evento_radio, aviso_reserva
    nombre_topic = topic.decode('utf-8')
    try:
        dato = json.loads(mensaje)
    except (ValueError, TypeError):
        return
    if nombre_topic == BASE + '/admin/respuesta':
        if solicitud_admin_pendiente is not None and dato.get('solicitud_id') == solicitud_admin_pendiente:
            ultimo_evento_radio = 'L' if dato.get('ok') is True else 'X'
            print('[ADMIN-PC]', dato.get('motivo'), 'reserva:', dato.get('reserva_id'))
            solicitud_admin_pendiente = None
            solicitud_admin_desde = None
            pantalla()
        return
    if nombre_topic == BASE + '/reserva/estado':
        aviso_reserva = {'reservado':'R','liberado':'L','cancelado':'C'}.get(dato.get('estado'),'?')
        return
    if nombre_topic != BASE + '/acceso/respuesta' or modo_admin != 'A':
        return
    if pendiente is None or dato.get('solicitud_id') != pendiente['id']:
        return
    if time.ticks_diff(time.ticks_ms(), pendiente['desde']) > RESPUESTA_MAX_MS:
        pendiente = None
        evento('ACCESO DENEGADO', 'respuesta fuera de tiempo')
        return
    pendiente = None
    if dato.get('permitido') is True:
        evento('ACCESO PERMITIDO', 'reserva y horario vigentes', dato.get('id', ''))
    else:
        evento('ACCESO DENEGADO', str(dato.get('motivo', 'sin_reserva'))[:80], dato.get('id', ''))


def desconectar():
    global mqtt, mqtt_ok
    mqtt_ok = False
    if mqtt is not None:
        try:
            mqtt.disconnect()
        except Exception:
            try:
                mqtt.sock.close()
            except Exception:
                pass
    mqtt = None
    pantalla()


def conectar_mqtt():
    global mqtt, mqtt_ok, mqtt_intento_ms, mqtt_ping_ms
    mqtt_intento_ms = time.ticks_ms()
    try:
        nuevo = MQTTClient('pico-rfid-' + SALON, MQTT_BROKER,
            port=MQTT_PUERTO, user=MQTT_USUARIO, password=MQTT_CLAVE,
            keepalive=MQTT_KEEPALIVE, timeout=3)
        nuevo.set_last_will(BASE + '/conexion', 'offline', retain=True)
        nuevo.set_callback(al_mensaje)
        nuevo.connect()
        nuevo.subscribe(BASE + '/acceso/respuesta')
        nuevo.subscribe(BASE + '/admin/respuesta')
        nuevo.subscribe(BASE + '/reserva/estado')
        mqtt = nuevo
        mqtt_ok = True
        mqtt_ping_ms = time.ticks_ms()
        publicar('conexion', 'online', retain=True)
        print('MQTT conectado a', MQTT_BROKER)
        pantalla()
    except Exception as exc:
        print('MQTT no disponible:', exc)
        desconectar()


def revisar_mqtt():
    global mqtt_ping_ms
    ahora = time.ticks_ms()
    if not mqtt_ok:
        if time.ticks_diff(ahora, mqtt_intento_ms) >= MQTT_REINTENTO_MS:
            conectar_mqtt()
        return
    try:
        mqtt.check_msg()
        if time.ticks_diff(ahora, mqtt_ping_ms) >= MQTT_KEEPALIVE * 500:
            mqtt.ping()
            mqtt_ping_ms = ahora
    except Exception as exc:
        print('MQTT desconectado:', exc)
        desconectar()


def revisar_radar():
    global radar_datos, radar_ultimo_ms, reporte_ultimo_ms, ultimo_radar_valido_ms
    if radar is None:
        return
    ahora = time.ticks_ms()
    if time.ticks_diff(ahora, radar_ultimo_ms) < RADAR_CADA_MS:
        return
    radar_ultimo_ms = ahora
    if not radar.update():
        # Una lectura fallida no significa 0 personas.
        radar_datos = None
        return
    distancias = []
    for numero in range(1, 4):
        t = radar.get_target(numero)
        if t is not None and (t.x != 0 or t.y != 0):
            metros = t.distance / 1000
            if 0.2 <= metros <= RADAR_MAX_DISTANCIA_M:
                distancias.append(round(metros, 2))
    nuevo = {'salon': SALON, 'personas': len(distancias),
             'distancias_m': distancias, 'valido': True, 'estado': 'radar'}
    cambio = radar_datos is None or radar_datos['personas'] != nuevo['personas']
    radar_datos = nuevo
    ultimo_radar_valido_ms = ahora
    if cambio or time.ticks_diff(ahora, reporte_ultimo_ms) >= OCUPACION_CADA_MS:
        reporte_ultimo_ms = ahora
        publicar('ocupacion', nuevo)
        if cambio:
            pantalla()


def leer_rfid():
    global ultimo_uid, sin_tarjeta, pendiente, secuencia
    if not lector.request():
        sin_tarjeta += 1
        if sin_tarjeta >= 4:
            ultimo_uid = None
        return
    uid5 = lector.anticoll()
    if not uid5:
        return
    sak = lector.select(uid5)
    if sak is None:
        lector.halt()
        return
    if uid5[0] == 0x88 or (sak & 0x04):
        uid = 'UID_NO_SOPORTADO'
        if ultimo_uid != uid:
            evento('UID NO SOPORTADO', 'lector de 4 bytes')
    else:
        uid = ':'.join('%02X' % x for x in uid5[:4])
        if uid != ultimo_uid:
            if pendiente is not None:
                evento('ACCESO DENEGADO', 'solicitud anterior pendiente')
            elif not mqtt_ok:
                evento('SIN AUTORIZACION', 'servidor MQTT desconectado')
            else:
                secuencia = (secuencia + 1) % 1000000
                solicitud_id = '{}-{}-{}'.format(SALON, time.ticks_ms(), secuencia)
                pendiente = {'id': solicitud_id, 'desde': time.ticks_ms()}
                if not publicar('acceso/solicitud', {'solicitud_id': solicitud_id,
                         'salon': SALON, 'uid': uid}):
                    pendiente = None
                    evento('SIN AUTORIZACION', 'fallo de envio MQTT')
                else:
                    evento('VERIFICANDO', 'esperando validacion central')
    ultimo_uid = uid
    sin_tarjeta = 0
    lector.halt()


# ---------- NRF24L01: estado y acciones administrativas ----------
def estado_administrativo():
    # Objeto detectado no implica persona identificada.
    ahora = time.ticks_ms()
    if (modo_admin != 'A' or radar_datos is None or ultimo_radar_valido_ms is None or
            time.ticks_diff(ahora, ultimo_radar_valido_ms) > 3000):
        p = '?'
    else:
        p = radar_datos.get('personas', '?')
    return {'personas': p, 'mqtt': mqtt_ok, 'modo': modo_admin,
            'evento': ultimo_evento_radio, 'aviso': aviso_reserva}


def invalidar_presencia():
    global radar_datos, ultimo_radar_valido_ms, pendiente, ultimo_uid
    radar_datos = None
    ultimo_radar_valido_ms = None
    pendiente = None
    ultimo_uid = None
    publicar('ocupacion', {'salon': SALON, 'personas': None,
             'distancias_m': [], 'valido': False, 'estado': 'mantenimiento'})


def ejecutar_admin_nrf(codigo, ident):
    global modo_admin, mqtt_intento_ms, solicitud_admin_pendiente
    global solicitud_admin_desde, ultimo_evento_radio, apagar_mqtt_pendiente
    if codigo == 'P':
        invalidar_presencia()
        modo_admin = 'P'
        pantalla()
        return 'OK'
    if codigo == 'R':
        modo_admin = 'A'
        invalidar_presencia()
        pantalla()
        return 'OK'
    if codigo == 'O':
        invalidar_presencia()
        modo_admin = 'O'
        apagar_mqtt_pendiente = True  # desconectar DESPUES de responder NRF
        pantalla()
        return 'OK'
    if codigo == 'E':
        modo_admin = 'A'
        mqtt_intento_ms = time.ticks_ms() - MQTT_REINTENTO_MS
        pantalla()
        return 'OK'
    if codigo == 'L':
        if not mqtt_ok or modo_admin == 'O':
            return 'OFF'
        if solicitud_admin_pendiente is not None:
            return 'DUP'
        solicitud = radio_admin.nonce + '-' + ident
        firma = autenticar_liberacion(CLAVE_ADMIN_NRF, SALON, solicitud)
        ok = publicar('admin/solicitud', {'salon': SALON, 'accion': 'liberar',
                      'solicitud_id': solicitud, 'firma': firma})
        if not ok:
            return 'OFF'
        solicitud_admin_pendiente = solicitud
        solicitud_admin_desde = time.ticks_ms()
        ultimo_evento_radio = 'V'
        return 'PEND'
    return 'ERR'


def iniciar_red():
    if MODO_RED == 'STA':
        red = network.WLAN(network.STA_IF)
        red.active(True)
        red.connect(WIFI_SSID, WIFI_CLAVE)
        for _ in range(60):
            if red.isconnected():
                break
            time.sleep_ms(500)
        if not red.isconnected():
            raise RuntimeError('No se pudo conectar al Wi-Fi: ' + WIFI_SSID)
        print('Conectada a Wi-Fi:', red.ifconfig()[0])
    elif MODO_RED == 'AP':
        red = network.WLAN(network.AP_IF)
        red.active(False)
        time.sleep_ms(700)
        red.config(ssid=AP_SSID, password=AP_CLAVE, channel=AP_CANAL)
        red.active(True)
        time.sleep_ms(700)
        if not red.active():
            raise RuntimeError('No se pudo crear AP')
        print('AP activo:', red.ifconfig()[0])
    else:
        raise ValueError('MODO_RED debe ser STA o AP')
    return red


if __name__ == '__main__':
    red = iniciar_red()
    try:
        radio_admin = ControlNRFSalon(estado_administrativo, ejecutar_admin_nrf)
    except Exception as exc:
        print('[NRF SALON] ERROR iniciar: ', repr(exc))
        radio_admin = None
    print('UMNG salon {} - RFID, radar, MQTT, NRF administrativo'.format(SALON))
    pantalla()
    while True:
        try:
            # Radio SIEMPRE atendida, aun durante PAUSA o APAGAR logico.
            if radio_admin is not None:
                radio_admin.paso()
            if modo_admin != 'O':
                revisar_mqtt()
            if modo_admin == 'A':
                leer_rfid()
                revisar_radar()
            if radio_admin is not None:
                radio_admin.paso()
            if apagar_mqtt_pendiente:
                apagar_mqtt_pendiente = False
                if mqtt_ok:
                    publicar('conexion', 'offline', retain=True)
                desconectar()
            if (solicitud_admin_pendiente is not None and solicitud_admin_desde is not None
                    and time.ticks_diff(time.ticks_ms(), solicitud_admin_desde) > 10000):
                print('[ADMIN-PC] Sin confirmacion de liberar; no asumir exito')
                solicitud_admin_pendiente = None
                solicitud_admin_desde = None
                ultimo_evento_radio = 'X'
            if (pendiente is not None and
                    time.ticks_diff(time.ticks_ms(), pendiente['desde']) > RESPUESTA_MAX_MS):
                pendiente = None
                evento('ACCESO DENEGADO', 'servidor no respondio a tiempo')
        except Exception as exc:
            print('Error ciclo:', repr(exc))
        time.sleep_ms(20)
