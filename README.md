# Sistema de Radar 24 GHz remoto aplicado a la gestión del uso de salones en la UMNG

Proyecto final de **Comunicaciones Digitales** · Ingeniería de Telecomunicaciones · Universidad Militar Nueva Granada (Bogotá, Colombia) · 2026

**Integrantes:** Daniel Mateo Alegría Bernate · Harol Felipe Riveros Sierra · Salomé Bohórquez Blanco

---

## Descripción

En la universidad es difícil saber si un salón está realmente libre. La programación dice una cosa, pero en la práctica hay salones reservados que nadie usa y salones "libres" que están ocupados. Las entrevistas a personal administrativo y a estudiantes mostraron tres necesidades: consultar la disponibilidad desde el celular, reservar sin trámites presenciales y que las reservas abandonadas se liberen solas.

Este sistema resuelve eso combinando tres tecnologías:

- **Radar de 24 GHz (RD-03D):** detecta cuántas personas hay dentro del salón (hasta 3), sin cámaras.
- **RFID de 13,56 MHz (RC522):** el estudiante confirma su llegada con el carné, y solo se le permite el acceso dentro del horario reservado.
- **Portal web de reservas:** se usa desde cualquier celular por Internet. Valida el código estudiantil, los choques de horario y que el radar confirme el salón vacío antes de aceptar una reserva inmediata.

Además, un **nodo de administración inalámbrico** (NRF24L01 a 2496 MHz) permite consultar el estado del salón y pausarlo, apagarlo, encenderlo o liberarlo sin depender de la red Wi-Fi. Las órdenes van firmadas con HMAC-SHA256.

## Funcionalidades

- Conteo de personas en tiempo real con radar FMCW de 24 GHz.
- Reservas remotas en franjas de 30 minutos, de 07:00 a 22:00, hasta 30 días adelante.
- **Filtro de salón vacío:** una reserva inmediata solo se acepta si el radar lleva 60 s seguidos sin detectar a nadie.
- **Autorización por carné:** acceso permitido solo dentro del horario de la reserva.
- **Liberación automática:** si nadie pasa el carné en 10 minutos, o si el salón queda vacío 10 minutos después del ingreso, la reserva se libera.
- **Alertas:** personas en el salón sin ingreso registrado o sin reserva.
- Historial en MariaDB y tableros en Grafana.
- Control administrativo por radio, con menú en pantalla OLED y protección contra órdenes falsas o repetidas.

## Arquitectura

| Hardware | Software |
|---|---|
| ![Diagrama de bloques hardware](Documentacion_Proyecto_Radar_UMNG%20%284%29/Documentacion_Proyecto_Radar_UMNG/02_Diagramas_Bloques/DIA_01_diagrama_bloques_hardware.png) | ![Diagrama de bloques software](Documentacion_Proyecto_Radar_UMNG%20%284%29/Documentacion_Proyecto_Radar_UMNG/02_Diagramas_Bloques/DIA_02_diagrama_bloques_software.png) |

```
 [Radar RD-03D]--UART--+                                    +--> [Flask: portal de reservas] <--HTTPS-- Cloudflare Tunnel <-- Usuario
 [RFID RC522]---SPI0---+--[Pico 2 W salón]--Wi-Fi/MQTT--> [Mosquitto] --> [Puente] --> [MariaDB] --> [Grafana]
 [OLED SSD1306]--I2C---+          |                                 +--> [Agente admin]
                                  | NRF24L01 · GFSK · 2496 MHz
                         [Pico W administración] + OLED + 2 botones
```

## Hardware

| Componente | Función | Conexión (Pico) |
|---|---|---|
| Raspberry Pi Pico 2 W | Nodo del salón (RP2350 + Wi-Fi CYW43439) | — |
| Raspberry Pi Pico W | Nodo de administración | — |
| Radar Ai-Thinker RD-03D | Detección de personas, 24 GHz FMCW | UART1: TX GP4, RX GP5 · 5 V (VBUS) |
| Lector RFID RC522 | Lectura del carné, 13,56 MHz | SPI0: SCK GP18, MOSI GP19, MISO GP16, CS GP17, RST GP20 · 3,3 V |
| NRF24L01 (×2) | Enlace administrativo GFSK, canal 96 | SPI1: SCK GP10, MOSI GP11, MISO GP12, CSN GP13, CE GP8 · 3,3 V |
| OLED SSD1306 128×64 (×2) | Pantalla de estado | I²C por software: SDA GP14, SCL GP15 · 3,3 V |
| Pulsadores (×2, nodo admin) | Navegar y seleccionar en el menú | GP16 y GP17 a GND (pull-up interno) |

Esquemáticos en KiCad: [nodo del salón](Documentacion_Proyecto_Radar_UMNG%20%284%29/Documentacion_Proyecto_Radar_UMNG/03_Esquematicos/ESQ_01_esquematico_nodo_salon.pdf) · [nodo de administración](Documentacion_Proyecto_Radar_UMNG%20%284%29/Documentacion_Proyecto_Radar_UMNG/03_Esquematicos/ESQ_02_esquematico_nodo_administracion.pdf)

## Tecnologías y protocolos

MicroPython · UART · SPI · I²C · Wi-Fi IEEE 802.11n · TCP/IP · **MQTT 3.1.1** (Eclipse Mosquitto) · Python (Flask, Waitress, paho-mqtt, PyMySQL) · MariaDB · Grafana · Cloudflare Tunnel · NRF24L01 Enhanced ShockBurst (GFSK) · HMAC-SHA256.

El detalle técnico, con referencias en formato IEEE, está en [Documentacion_Proyecto_Radar_UMNG/04_Tecnologias_Protocolos](Documentacion_Proyecto_Radar_UMNG%20%284%29/Documentacion_Proyecto_Radar_UMNG/04_Tecnologias_Protocolos/TEC_01_tecnologias_protocolos_IEEE.pdf).

## Estructura del repositorio

```
.
├── README.md
├── UMNG_Reservas_Remotas_Corregido/      # CÓDIGO
│   └── radar/
│       ├── pico_salon/          # Firmware del nodo del salón (radar, RFID, OLED, MQTT, NRF)
│       ├── pico_admin/          # Firmware del nodo de administración (NRF, OLED, botones)
│       ├── Herramientas_rfid/   # Registro de carnés (UID) y asociación con códigos
│       └── servidor_pc/
│           ├── mosquitto.conf
│           ├── puente_mqtt_mariadb.py
│           ├── *.sql            # Creación de la base de datos y consultas de Grafana
│           └── web_reservas/    # Portal Flask, supervisor de reservas y agente admin
└── Documentacion_Proyecto_Radar_UMNG/    # DOCUMENTACIÓN
    ├── 01_Design_Thinking/
    ├── 02_Diagramas_Bloques/
    ├── 03_Esquematicos/
    ├── 04_Tecnologias_Protocolos/
    ├── 05_Analizador_Logico/     # Capturas, CSV fuente y scripts de decodificación
    ├── 06_Espectro_Inalambrico/
    ├── 08_Pruebas_Validacion/
    ├── 09_Manual_Funcionamiento/
    ├── 10_Analisis_Conclusiones/
    ├── 11_Tabla_Roles/
    └── 12_Anexo_Fotos_Videos/
```

## Instalación rápida

> La guía completa, paso a paso, está en el [manual de funcionamiento del software](Documentacion_Proyecto_Radar_UMNG%20%284%29/Documentacion_Proyecto_Radar_UMNG/09_Manual_Funcionamiento/MAN_01_manual_funcionamiento_software.pdf).

**1. Configuración.** Por seguridad, los archivos con claves no están en el repositorio. Cree cada uno copiando su plantilla y llenando los valores:

| Plantilla | Copiar como | Ubicación |
|---|---|---|
| `config_pc_ejemplo.py` | `config_pc.py` | `UMNG_Reservas_Remotas_Corregido/radar/servidor_pc/web_reservas/` |
| `config_pico_ejemplo.py` | `config_pico.py` | `UMNG_Reservas_Remotas_Corregido/radar/pico_salon/` |
| `config_admin_nrf_ejemplo.py` | `config_admin_nrf.py` | **El mismo archivo** en `pico_salon/`, `pico_admin/` y `servidor_pc/web_reservas/` |

El archivo `estudiantes.json` (UID y códigos de los carnés) se genera con `Herramientas_rfid/registro_rfid.py` y `asociar_codigos.py`.

**2. PC (Windows).**

```bash
py -m pip install -r UMNG_Reservas_Remotas_Corregido/radar/servidor_pc/web_reservas/requirements_pc.txt
mysql -u root -p < UMNG_Reservas_Remotas_Corregido/radar/servidor_pc/base_datos.sql
# luego: migracion_reservas_control.sql, migracion_supervision.sql, horario_simulado.sql, migracion_admin.sql
```

**3. Picos.** Con Thonny, copiar a cada Pico todos los archivos de `UMNG_Reservas_Remotas_Corregido/radar/pico_salon` o `UMNG_Reservas_Remotas_Corregido/radar/pico_admin`.

**4. Puesta en marcha** (una ventana de CMD para cada uno, en este orden):

```bash
mosquitto -c "UMNG_Reservas_Remotas_Corregido/radar/servidor_pc/mosquitto.conf" -v        # 1. Broker MQTT
py -u servidor_web.py                                      # 2. Portal web   (en web_reservas)
py puente_mqtt_mariadb.py                                  # 3. Puente → MariaDB (en servidor_pc)
py admin_control_pc.py                                     # 4. Agente admin (en web_reservas)
cloudflared tunnel --url http://127.0.0.1:8080             # 5. Acceso remoto por HTTPS
```

Después se encienden la Pico del salón y la de administración.

## Resultados de la validación

| Prueba | Resultado |
|---|---|
| Bus SPI del NRF24L01 (analizador lógico) | Reloj de 4,00 MHz, modo 0; consulta cada ≈300 ms; pulso CE de 52 µs |
| Bus I²C de la OLED (analizador lógico) | ≈47,6 kHz, dirección 0x3C, ACK en todos los bytes |
| Espectro del enlace NRF24L01 (Anritsu MS2724B) | Emisión en 2,496 GHz (canal 96), pico de −62,52 dBm |
| Latencia del enlace administrativo | RTT de 36 ms (OLED de administración) |
| Alcance del enlace administrativo | ≈90 pasos en interiores; último paquete OK 656 y luego "SIN ACK RADIO" |
| Detección del radar | Cambios 0 → 1 → 0 personas registrados por MQTT, con distancias de 0,47 a 2,46 m |
| Filtro de salón vacío | Reserva aceptada solo tras 60 s sin objetivos (conteo regresivo en el portal) |
| Liberación automática | Reservas 13 y 14 liberadas con motivo `sin_llegada_rfid_10min` |
| Acceso remoto | Reservas hechas desde celular con datos móviles (5G) a través del túnel |

Evidencias en [Documentacion_Proyecto_Radar_UMNG/05_Analizador_Logico](Documentacion_Proyecto_Radar_UMNG%20%284%29/Documentacion_Proyecto_Radar_UMNG/05_Analizador_Logico), [06_Espectro_Inalambrico](Documentacion_Proyecto_Radar_UMNG%20%284%29/Documentacion_Proyecto_Radar_UMNG/06_Espectro_Inalambrico) y [08_Pruebas_Validacion](Documentacion_Proyecto_Radar_UMNG%20%284%29/Documentacion_Proyecto_Radar_UMNG/08_Pruebas_Validacion).

## Videos

Los videos están adjuntos en el [release v1.0](https://github.com/Salomeblanc/Sistema-de-Radar-24-GHz-remoto-aplicado-a-la-gestion-del-uso-de-salones-en-la-UMNG/releases/tag/v1.0) (se descargan para verlos):

- [Explicación del sistema y prueba de alcance](https://github.com/Salomeblanc/Sistema-de-Radar-24-GHz-remoto-aplicado-a-la-gestion-del-uso-de-salones-en-la-UMNG/releases/download/v1.0/VID_01_explicacion_sistema_y_prueba_de_alcance_2026-11-27.mp4) (15 min)
- [Validación del alcance del enlace NRF24L01](https://github.com/Salomeblanc/Sistema-de-Radar-24-GHz-remoto-aplicado-a-la-gestion-del-uso-de-salones-en-la-UMNG/releases/download/v1.0/VID_PRU_01_validacion_alcance_enlace_NRF24L01.mp4) (3,5 min)

## Documentación del proyecto

| # | Entregable | Ubicación |
|---|---|---|
| 1 | Design Thinking | `Documentacion_Proyecto_Radar_UMNG/01_Design_Thinking` |
| 2 | Diagramas de bloques (hardware y software) | `Documentacion_Proyecto_Radar_UMNG/02_Diagramas_Bloques` |
| 3 | Esquemáticos (KiCad) | `Documentacion_Proyecto_Radar_UMNG/03_Esquematicos` |
| 4 | Tecnologías y protocolos (formato IEEE) | `Documentacion_Proyecto_Radar_UMNG/04_Tecnologias_Protocolos` |
| 5 y 7 | Analizador lógico, con archivos fuente | `Documentacion_Proyecto_Radar_UMNG/05_Analizador_Logico` |
| 6 y 7 | Espectro inalámbrico, con archivos fuente | `Documentacion_Proyecto_Radar_UMNG/06_Espectro_Inalambrico` |
| 8 | Pruebas de funcionamiento y validación del alcance | `Documentacion_Proyecto_Radar_UMNG/08_Pruebas_Validacion` |
| 9 | Manuales de hardware y software | `Documentacion_Proyecto_Radar_UMNG/09_Manual_Funcionamiento` |
| 10 | Análisis técnico y conclusiones | `Documentacion_Proyecto_Radar_UMNG/10_Analisis_Conclusiones` |
| 11 | Tabla de roles | `Documentacion_Proyecto_Radar_UMNG/11_Tabla_Roles` |
| 12 | Fotos y videos | `Documentacion_Proyecto_Radar_UMNG/12_Anexo_Fotos_Videos` |

## Roles del equipo

| Integrante | Aportes principales |
|---|---|
| Daniel Mateo Alegría Bernate | Plano y soldadura en baquela, montaje en la caja, montaje del sistema administrador en protoboard, entrevistas a estudiantes |
| Salomé Bohórquez Blanco | Broker MQTT (Mosquitto), base de datos MariaDB, visualización en Grafana, servidor web y página Flask |
| Harol Felipe Riveros Sierra | Diseño y adecuación de la caja, mediciones con el analizador de espectro, esquemáticos en KiCad |
| Los tres | Diagrama de bloques, funcionamiento del sistema, entrevistas a administrativos, pruebas de alcance y del radar, base de carnés y programas de las dos Picos |

## Nota sobre el uso del espectro

El enlace administrativo usó el **canal 96 (2496 MHz)** solo en pruebas de laboratorio cortas y a 0 dBm. Esa frecuencia queda por encima de 2483,5 MHz, el límite habitual de la banda de 2,4 GHz para equipos de corto alcance. Para una instalación permanente en Colombia se recomienda usar un canal entre 0 y 83 (por ejemplo, el 80 = 2480 MHz) y revisar las condiciones de la Resolución ANE 105 de 2020. Basta con cambiar `NRF_CANAL` en `config_admin_nrf.py`.

## Uso académico

Prototipo desarrollado con fines académicos. No es un sistema oficial de la Universidad Militar Nueva Granada.
