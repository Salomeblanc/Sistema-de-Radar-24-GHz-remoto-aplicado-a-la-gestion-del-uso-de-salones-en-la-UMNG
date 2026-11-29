-- UMNG: vigilancia de reservas y detecciones sin programacion.
-- No elimina datos ni modifica los horarios simulados.
USE umng_salones;

ALTER TABLE reservas_control
    ADD COLUMN IF NOT EXISTS ingreso_confirmado_en DATETIME NULL,
    ADD COLUMN IF NOT EXISTS liberado_en DATETIME NULL,
    ADD COLUMN IF NOT EXISTS motivo_liberacion VARCHAR(80) NULL;

CREATE TABLE IF NOT EXISTS alertas_salon (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    salon VARCHAR(10) NOT NULL,
    tipo VARCHAR(50) NOT NULL,
    estado VARCHAR(20) NOT NULL DEFAULT 'activa',
    fecha_hora DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resuelta_en DATETIME NULL,
    personas TINYINT NULL,
    reserva_id BIGINT NULL,
    detalle VARCHAR(255) NOT NULL,
    INDEX idx_alertas_salon_estado (salon, tipo, estado, fecha_hora)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

GRANT SELECT, INSERT, UPDATE ON umng_salones.alertas_salon TO 'umng'@'localhost';
GRANT SELECT, INSERT, UPDATE ON umng_salones.reservas_control TO 'umng'@'localhost';
FLUSH PRIVILEGES;
