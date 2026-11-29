-- UMNG SALON 101 - HORARIO INSTITUCIONAL SIMULADO (se repite cada semana)
-- Esta programacion NO es oficial de la universidad. No afecta reservas previas.
-- Ejecutar con usuario root. El servidor web solo necesita SELECT en esta tabla.
CREATE DATABASE IF NOT EXISTS umng_salones CHARACTER SET utf8mb4;
USE umng_salones;

CREATE TABLE IF NOT EXISTS horario_base (
    id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    salon VARCHAR(10) NOT NULL,
    dia_semana TINYINT UNSIGNED NOT NULL COMMENT '0=lunes ... 6=domingo',
    inicio TIME NOT NULL,
    fin TIME NOT NULL,
    etiqueta VARCHAR(80) NOT NULL DEFAULT 'Clase programada',
    activo TINYINT(1) NOT NULL DEFAULT 1,
    UNIQUE KEY uk_clase (salon, dia_semana, inicio, fin),
    INDEX ix_horario_base (salon, dia_semana, activo, inicio, fin)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- La insercion repetida NO duplica franjas; no borra datos de reservas.
INSERT IGNORE INTO horario_base (salon, dia_semana, inicio, fin, etiqueta) VALUES
-- LUNES
('101',0,'07:00:00','09:00:00','Clase programada'),
('101',0,'10:00:00','12:00:00','Clase programada'),
('101',0,'14:00:00','16:00:00','Clase programada'),
('101',0,'18:00:00','19:00:00','Clase programada'),
-- MARTES
('101',1,'08:00:00','10:00:00','Clase programada'),
('101',1,'11:00:00','13:00:00','Clase programada'),
('101',1,'15:00:00','17:00:00','Clase programada'),
('101',1,'19:00:00','21:00:00','Clase programada'),
-- MIERCOLES
('101',2,'07:00:00','08:30:00','Clase programada'),
('101',2,'09:30:00','12:00:00','Clase programada'),
('101',2,'13:30:00','15:30:00','Clase programada'),
('101',2,'17:00:00','19:00:00','Clase programada'),
-- JUEVES
('101',3,'07:00:00','09:00:00','Clase programada'),
('101',3,'10:00:00','12:00:00','Clase programada'),
('101',3,'14:00:00','16:00:00','Clase programada'),
('101',3,'18:00:00','20:00:00','Clase programada'),
-- VIERNES
('101',4,'08:00:00','10:00:00','Clase programada'),
('101',4,'11:00:00','13:00:00','Clase programada'),
('101',4,'14:30:00','16:30:00','Clase programada'),
('101',4,'18:00:00','20:00:00','Clase programada'),
-- SABADO
('101',5,'08:00:00','10:00:00','Clase programada'),
('101',5,'10:30:00','12:30:00','Clase programada'),
('101',5,'14:00:00','16:00:00','Clase programada');
-- DOMINGO: sin clases preprogramadas. Franjas disponibles 07:00-22:00.

GRANT SELECT ON umng_salones.horario_base TO 'umng'@'localhost';
FLUSH PRIVILEGES;
