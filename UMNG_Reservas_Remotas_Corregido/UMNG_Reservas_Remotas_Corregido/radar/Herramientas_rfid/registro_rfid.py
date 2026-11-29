
from machine import Pin, SPI
import time
import json
import os

# ==========================================
# CONFIGURACION
# ==========================================

ARCHIVO = "estudiantes.json"
TEMPORAL = "estudiantes.tmp"
RESPALDO = "estudiantes.bak"
MAX_ESTUDIANTES = 15


# ==========================================
# DRIVER RC522
# ==========================================

class RC522:

    def __init__(self, spi, cs, rst):
        self.spi = spi
        self.cs = cs
        self.rst = rst

        self.cs.value(1)
        self.rst.value(0)
        time.sleep_ms(50)
        self.rst.value(1)
        time.sleep_ms(50)

        self.write(0x01, 0x0F)
        time.sleep_ms(50)

        self.write(0x2A, 0x8D)
        self.write(0x2B, 0x3E)
        self.write(0x2C, 0x00)
        self.write(0x2D, 30)
        self.write(0x15, 0x40)
        self.write(0x11, 0x3D)

        self.antenna_on()

    def write(self, reg, val):
        self.cs.value(0)
        self.spi.write(
            bytes([(reg << 1) & 0x7E, val])
        )
        self.cs.value(1)

    def read(self, reg):
        buf = bytearray(2)

        self.cs.value(0)

        self.spi.write_readinto(
            bytes([((reg << 1) & 0x7E) | 0x80, 0]),
            buf
        )

        self.cs.value(1)
        return buf[1]

    def set_bits(self, reg, mask):
        self.write(reg, self.read(reg) | mask)

    def clear_bits(self, reg, mask):
        self.write(
            reg,
            self.read(reg) & (~mask & 0xFF)
        )

    def antenna_on(self):
        if not (self.read(0x14) & 0x03):
            self.set_bits(0x14, 0x03)

    def transceive(self, data, tx_last_bits=0):

        self.write(0x02, 0xF7)
        self.write(0x04, 0x7F)
        self.set_bits(0x0A, 0x80)
        self.write(0x01, 0x00)

        for b in data:
            self.write(0x09, b)

        self.write(0x0D, tx_last_bits)
        self.write(0x01, 0x0C)
        self.set_bits(0x0D, 0x80)

        n = 0

        for _ in range(2000):
            n = self.read(0x04)

            if n & 0x31:
                break

        self.clear_bits(0x0D, 0x80)

        if not (n & 0x30):
            return None

        if self.read(0x06) & 0x1B:
            return None

        nbytes = self.read(0x0A)

        return [
            self.read(0x09)
            for _ in range(nbytes)
        ]

    def crc(self, data):

        self.write(0x05, 0x7F)
        self.set_bits(0x0A, 0x80)
        self.write(0x01, 0x00)

        for b in data:
            self.write(0x09, b)

        self.write(0x01, 0x03)

        for _ in range(255):
            if self.read(0x05) & 0x04:
                break

        return [
            self.read(0x22),
            self.read(0x21)
        ]

    def request(self):
        r = self.transceive([0x52], 7)

        if r and len(r) == 2:
            return r

        return None

    def anticoll(self):

        self.clear_bits(0x0E, 0x80)

        r = self.transceive([0x93, 0x20])

        if r and len(r) == 5:

            bcc = r[0] ^ r[1] ^ r[2] ^ r[3]

            if bcc == r[4]:
                return r

        return None

    def select(self, uid5):

        buf = [0x93, 0x70] + uid5
        buf += self.crc(buf)

        r = self.transceive(buf)

        if r and len(r) == 3:
            return r[0]

        return None

    def halt(self):

        buf = [0x50, 0x00]
        buf += self.crc(buf)

        self.transceive(buf)


# ==========================================
# BASE DE DATOS JSON
# ==========================================

def existe(nombre):
    try:
        os.stat(nombre)
        return True
    except OSError:
        return False


def cargar_datos():

    # Recuperar respaldo si hubo interrupcion
    if not existe(ARCHIVO) and existe(RESPALDO):
        os.rename(RESPALDO, ARCHIVO)

    if not existe(ARCHIVO):
        return {}

    with open(ARCHIVO, "r") as f:
        datos = json.load(f)

    if not isinstance(datos, dict):
        raise ValueError("JSON invalido")

    return datos


def guardar_datos(datos):

    # Escribir primero en archivo temporal
    with open(TEMPORAL, "w") as f:
        json.dump(datos, f)

    # Conservar una copia anterior
    if existe(RESPALDO) and existe(ARCHIVO):
        os.remove(RESPALDO)

    if existe(ARCHIVO):
        os.rename(ARCHIVO, RESPALDO)

    try:
        os.rename(TEMPORAL, ARCHIVO)

    except OSError:
        if not existe(ARCHIVO) and existe(RESPALDO):
            os.rename(RESPALDO, ARCHIVO)
        raise

    if existe(RESPALDO):
        os.remove(RESPALDO)


def buscar_uid(uid):

    for identificador, datos in estudiantes.items():

        if datos["uid"] == uid:
            return identificador

    return None


def generar_id():

    numero = 1

    while True:

        identificador = "E{:03d}".format(numero)

        if identificador not in estudiantes:
            return identificador

        numero += 1


# ==========================================
# INICIALIZACION
# ==========================================

spi = SPI(
    0,
    baudrate=1000000,
    polarity=0,
    phase=0,
    sck=Pin(18),
    mosi=Pin(19),
    miso=Pin(16)
)

reader = RC522(
    spi,
    Pin(17, Pin.OUT),
    Pin(20, Pin.OUT)
)

version = reader.read(0x37)

if version in (0x00, 0xFF):
    raise RuntimeError("RC522 no detectado")

estudiantes = cargar_datos()

print("================================")
print(" SISTEMA REGISTRO RFID - UMNG")
print("================================")
print("RC522 detectado")
print("Estudiantes:", len(estudiantes))
print("Maximo:", MAX_ESTUDIANTES)
print("--------------------------------")
print("Acerque un carne...")

ultimo_uid = None
ausencias = 0


# ==========================================
# PROGRAMA PRINCIPAL
# ==========================================

while True:

    atqa = reader.request()

    if atqa:

        uid = reader.anticoll()

        if uid:

            sak = reader.select(uid)

            if sak is not None:

                if uid[0] == 0x88:
                    print("UID de 7 bytes no soportado")

                else:

                    uid_texto = ":".join(
                        "%02X" % b for b in uid[:4]
                    )

                    if uid_texto != ultimo_uid:

                        print()
                        print("------------------------")
                        print("Carne detectado")
                        print("UID:", uid_texto)

                        existente = buscar_uid(uid_texto)

                        if existente:

                            print("YA REGISTRADO")
                            print("ID:", existente)

                        elif len(estudiantes) >= MAX_ESTUDIANTES:

                            print("BASE DE DATOS LLENA")
                            print("15 estudiantes registrados")

                        else:

                            nuevo_id = generar_id()

                            estudiantes[nuevo_id] = {
                                "uid": uid_texto,
                                "estado": "activo"
                            }

                            try:
                                guardar_datos(estudiantes)

                                print("REGISTRO EXITOSO")
                                print("ID:", nuevo_id)
                                print("Guardado en:", ARCHIVO)

                            except OSError as error:

                                del estudiantes[nuevo_id]
                                print("ERROR AL GUARDAR")
                                print(error)

                        print(
                            "Total:",
                            len(estudiantes),
                            "/",
                            MAX_ESTUDIANTES
                        )

                        ultimo_uid = uid_texto

            reader.halt()

        ausencias = 0

    else:

        ausencias += 1

        if ausencias >= 3:
            ultimo_uid = None

    time.sleep_ms(150)
