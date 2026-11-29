"""Monitor temporal del radar para el prototipo académico UMNG.

Solo recibe lecturas MQTT válidas de 0..3 objetivos. Ante datos faltantes,
reinicio del servidor o huecos > max_edad_seg, NO prueba ausencia continua.
La presencia se entiende como 'objetivo radar', no como identidad humana.
"""
from collections import deque
from datetime import timedelta


class MonitorPresencia:
    def __init__(self, max_edad_seg=20, plazo_llegada_seg=600, alerta_presencia_seg=20):
        self.max_edad_seg = float(max_edad_seg)
        self.plazo_llegada_seg = float(plazo_llegada_seg)
        self.alerta_presencia_seg = float(alerta_presencia_seg)
        self.lecturas = deque(maxlen=300)  # hasta ~50 minutos a intervalos de 10 s
        self.inicio_presencia = None
        self.ultima_t_monotonic = None
        self.ultimo_n = None

    def registrar(self, mensaje, fecha, instante):
        n = mensaje.get('personas') if isinstance(mensaje, dict) else None
        valido = (isinstance(mensaje, dict) and mensaje.get('valido') is True
                  and type(n) is int and 0 <= n <= 3)
        if not valido:
            self.inicio_presencia = None
            self.ultima_t_monotonic = None
            self.ultimo_n = None
            self.lecturas.clear()
            return False

        gap = (self.ultima_t_monotonic is None or
               instante < self.ultima_t_monotonic or
               instante - self.ultima_t_monotonic > self.max_edad_seg)
        if gap or n == 0 or self.ultimo_n == 0:
            self.inicio_presencia = fecha if n > 0 else None
        elif n > 0 and self.inicio_presencia is None:
            self.inicio_presencia = fecha

        self.ultima_t_monotonic = instante
        self.ultimo_n = n
        self.lecturas.append((fecha, instante, n))
        return True

    def actual(self, instante):
        return (self.ultima_t_monotonic is not None
                and instante >= self.ultima_t_monotonic
                and instante - self.ultima_t_monotonic <= self.max_edad_seg)

    def presencia_confirmada(self, fecha, instante):
        if not self.actual(instante) or not self.ultimo_n or self.inicio_presencia is None:
            return False
        return (fecha - self.inicio_presencia).total_seconds() >= self.alerta_presencia_seg

    def ausencia_desde_inicio(self, inicio_reserva, fecha_actual, instante):
        """True solo con 10 min cubiertos por lecturas cero, sin huecos.

        En un reinicio a mitad de plazo NO se presume ausencia previa.
        """
        if (fecha_actual - inicio_reserva).total_seconds() < self.plazo_llegada_seg:
            return False
        if not self.actual(instante):
            return False
        intervalo = [(fecha, mono, n) for fecha, mono, n in self.lecturas
                     if inicio_reserva <= fecha <= fecha_actual]
        if not intervalo or intervalo[0][0] > inicio_reserva + timedelta(seconds=self.max_edad_seg):
            return False
        if intervalo[-1][0] < fecha_actual - timedelta(seconds=self.max_edad_seg):
            return False
        anterior_mono = None
        anterior_fecha = None
        for fecha, mono, n in intervalo:
            if n != 0:
                return False
            if anterior_mono is not None:
                if (mono < anterior_mono or mono - anterior_mono > self.max_edad_seg or
                    fecha < anterior_fecha or (fecha - anterior_fecha).total_seconds() > self.max_edad_seg):
                    return False
            anterior_mono = mono
            anterior_fecha = fecha
        return True

    def ausencia_continua_reciente(self, fecha_actual, instante, segundos=600):
        """Comprueba ausencia en la ventana móvil [ahora-segundos, ahora].

        Sirve tanto si no llegó nadie como si el aula quedó desocupada
        después de un ingreso. Exige datos de radar válidos, actuales y
        sin muestras positivas ni huecos mayores de max_edad_seg.
        Un reinicio o pérdida prolongada de datos reinicia la evidencia.
        """
        if segundos <= 0 or not self.actual(instante):
            return False
        limite = fecha_actual - timedelta(seconds=segundos)
        ventana = [(fecha, mono, n) for fecha, mono, n in self.lecturas
                   if limite <= fecha <= fecha_actual]
        if not ventana:
            return False
        # El principio y el final deben estar cubiertos por muestras cercanas.
        if (ventana[0][0] - limite).total_seconds() > self.max_edad_seg:
            return False
        if (fecha_actual - ventana[-1][0]).total_seconds() > self.max_edad_seg:
            return False
        anterior_fecha = None
        anterior_mono = None
        for fecha, mono, personas in ventana:
            if personas != 0:
                return False
            if anterior_fecha is not None:
                if (fecha < anterior_fecha or mono < anterior_mono or
                    (fecha - anterior_fecha).total_seconds() > self.max_edad_seg or
                    mono - anterior_mono > self.max_edad_seg):
                    return False
            anterior_fecha, anterior_mono = fecha, mono
        return True


    def telemetria_continua_reciente(self, fecha_actual, instante, segundos=600):
        """Comprueba flujo de lecturas validas, aunque informe 1..3 objetivos.

        La inasistencia se decide por NO haber registrado un ingreso RFID
        autorizado, NO por lecturas de cero objetivos. Pero se exige un
        enlace vivo y 10 min de telemetria continua para no decidir durante
        una desconexion del nodo de acceso/radar.
        """
        if segundos <= 0 or not self.actual(instante):
            return False
        limite = fecha_actual - timedelta(seconds=segundos)
        ventana = [(fecha, mono, n) for fecha, mono, n in self.lecturas
                   if limite <= fecha <= fecha_actual]
        if not ventana:
            return False
        if (ventana[0][0] - limite).total_seconds() > self.max_edad_seg:
            return False
        if (fecha_actual - ventana[-1][0]).total_seconds() > self.max_edad_seg:
            return False
        previo_fecha, previo_mono = None, None
        for fecha, mono, n in ventana:
            if n not in (0, 1, 2, 3):
                return False
            if previo_fecha is not None and (
                fecha < previo_fecha or mono < previo_mono or
                (fecha - previo_fecha).total_seconds() > self.max_edad_seg or
                mono - previo_mono > self.max_edad_seg
            ):
                return False
            previo_fecha, previo_mono = fecha, mono
        return True
