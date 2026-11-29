"""Filtro experimental de ocupacion por mensajes MQTT del radar RD-03D.

Un salon solo es posiblemente libre despues de >=60 segundos de lecturas
VALIDAS con 0 objetivos, sin huecos de telemetria de mas de 20 segundos.
No significa certeza fisica de que el salon este desocupado.
"""
import math


class FiltroOcupacion:
    def __init__(self, tiempo_vacio_seg=60, max_edad_seg=20):
        self.tiempo_vacio_seg = float(tiempo_vacio_seg)
        self.max_edad_seg = float(max_edad_seg)
        self.ultimo_t = None
        self.inicio_vacio_t = None
        self.personas = None

    def registrar(self, mensaje, t):
        """Registrar lectura. t es time.monotonic() en segundos."""
        n = mensaje.get('personas') if isinstance(mensaje, dict) else None
        valido = (isinstance(mensaje, dict)
                  and mensaje.get('valido') is True
                  and type(n) is int and 0 <= n <= 3)
        if not valido:
            self.reiniciar()
            return

        # Si el flujo se interrumpio, no contar el silencio como ausencia.
        interrumpido = (self.ultimo_t is None or
                       t - self.ultimo_t > self.max_edad_seg or
                       t < self.ultimo_t)
        if n == 0:
            if interrumpido or self.personas != 0 or self.inicio_vacio_t is None:
                self.inicio_vacio_t = t
        else:
            self.inicio_vacio_t = None
        self.personas = n
        self.ultimo_t = t

    def reiniciar(self):
        self.ultimo_t = None
        self.inicio_vacio_t = None
        self.personas = None

    def consultar(self, t):
        """(estado, segundos_confirmados, segundos_pendientes)."""
        if self.ultimo_t is None or t - self.ultimo_t > self.max_edad_seg or t < self.ultimo_t:
            return 'sin_datos', 0, self.tiempo_vacio_seg
        if self.personas is None:
            return 'sin_datos', 0, self.tiempo_vacio_seg
        if self.personas > 0:
            return 'ocupado', 0, self.tiempo_vacio_seg
        # Solo contar hasta la ultima lectura real, no hasta la hora del HTTP.
        segundos = max(0.0, self.ultimo_t - self.inicio_vacio_t)
        pendientes = max(0.0, self.tiempo_vacio_seg - segundos)
        if pendientes <= 0:
            return 'posiblemente_vacio', segundos, 0
        return 'verificando', segundos, pendientes
