"""Inicializador comun de nRF24L01 para ambas Picos; usa driver de la practica.

El transceptor funciona en la misma direccion RF para RX/TX. Una consulta
se responde en una trama de aplicacion posterior al ACK de hardware.
"""
from machine import Pin, SPI
from nrf24 import NRF24
from config_admin_nrf import (NRF_CANAL, NRF_DIRECCION, NRF_LNA,
    NRF_POT_NIVEL, NRF_TASA, NRF_ACK_TIMEOUT_MS)


def crear_radio():
    # El RFID del salon usa SPI0; el NRF24 va por SPI1 en AMBOS nodos.
    spi = SPI(1, baudrate=4_000_000, polarity=0, phase=0,
              sck=Pin(10), mosi=Pin(11), miso=Pin(12))
    nrf = NRF24(spi, csn=Pin(13, Pin.OUT, value=1),
                 ce=Pin(8, Pin.OUT, value=0), payload=32, addr=NRF_DIRECCION)
    if not nrf.presente():
        raise RuntimeError('NRF24 no responde en SPI1 GP8/10/11/12/13')
    if NRF_TASA == '250K' and not nrf.soporta_250k():
        raise RuntimeError('Este nRF24 no confirma soporte de 250 kbps')
    if not nrf.aplicar(NRF_CANAL, NRF_POT_NIVEL, NRF_TASA, NRF_LNA, True, True):
        raise RuntimeError('NRF24: fallo al verificar RF_CH / RF_SETUP')
    nrf.start_rx()
    return nrf


def transmitir_y_escuchar(nrf, trama, timeout_ms=NRF_ACK_TIMEOUT_MS):
    """Devuelve True si hubo ACK de hardware; siempre recupera modo receptor."""
    try:
        if len(trama) > 32:
            raise ValueError('Trama NRF excede 32 bytes')
        return nrf.send(trama, timeout_ms=timeout_ms)
    finally:
        nrf.start_rx()
