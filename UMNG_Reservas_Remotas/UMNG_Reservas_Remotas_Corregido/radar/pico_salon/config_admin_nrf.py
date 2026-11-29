# CONFIGURACION UNIFICADA PARA LAS DOS RASPBERRY Y EL PC
# NO SUBIR ESTE ARCHIVO CON CLAVES A UN GITHUB PUBLICO.
# Clave de prueba generada para este paquete. Rotar antes de un despliegue real.
CLAVE_ADMIN_NRF = 'bb9671c83ffcffbcccbdb24b4811b1031f60833042c0b937'

# El usuario habia pedido canal 96 = 2496 MHz.
# 2496 MHz queda FUERA de la banda libre 2400-2483.5 MHz en Colombia.
# Por ello la configuracion segura inicial es 80 = 2480 MHz.
# Usar 96 SOLO si la operacion cuenta con autorizacion pertinente.
NRF_CANAL = 96

# Parametros identicos en las dos Pico: misma direccion / tasa / potencia.
NRF_DIRECCION = b'UMNG1'  # EXACTAMENTE cinco bytes
NRF_POT_NIVEL = 3         # 0=-18, 1=-12, 2=-6, 3=0 dBm
NRF_TASA = '1M'           # '1M' (compatible con NRF24L01 y +); '250K' (+ solamente); '2M'
NRF_LNA = 1

# Traffic regular ~4 requests/s + responses. RF measure ~10 requests/s.
NRF_INTERVALO_MS = 250
NRF_INTERVALO_MEDICION_MS = 100
NRF_TIMEOUT_RESP_MS = 430
NRF_ACK_TIMEOUT_MS = 120
