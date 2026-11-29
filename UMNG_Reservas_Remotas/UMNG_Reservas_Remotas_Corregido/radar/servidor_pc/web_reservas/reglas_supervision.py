"""Reglas de supervisión: no-show RFID y desocupación tras ingreso.

La ausencia de ingreso registrado NO demuestra ausencia fisica de personas.
Se trata de una politica academica, no de autenticacion institucional.
"""


def motivo_liberacion(segundos_desde_inicio, ingreso_confirmado, flujo_datos_ok,
                      ausencia_radar_10min, plazo_seg=600):
    """Devuelve el motivo de liberacion o None.

    El no-show no depende del conteo de objetivos, pero solo se automatiza
    cuando se pudo observar la conectividad del nodo durante 10 minutos.
    """
    if segundos_desde_inicio < plazo_seg or not flujo_datos_ok:
        return None
    if not ingreso_confirmado:
        return 'sin_llegada_rfid_10min'
    if ausencia_radar_10min:
        return 'desocupacion_10min'
    return None


def presencia_sin_confirmacion(hay_clase, hay_reserva, hay_ingreso_autorizado,
                                presencia_confirmada):
    """Presencia con reserva vigente pero sin registro RFID autorizado."""
    return (not hay_clase and hay_reserva and not hay_ingreso_autorizado
            and presencia_confirmada)
