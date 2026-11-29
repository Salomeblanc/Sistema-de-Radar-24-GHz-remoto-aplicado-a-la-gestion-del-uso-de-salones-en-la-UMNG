-- UMNG: consultas para Grafana - nuevas alertas por RFID no confirmado
-- Panel Table: alertas actualmente activas (ambos tipos)
SELECT fecha_hora AS Detectada, salon AS Salon, personas AS Objetivos,
       tipo AS Tipo, reserva_id AS Reserva, detalle AS Detalle
FROM alertas_salon
WHERE salon='101' AND estado='activa'
  AND tipo IN ('presencia_sin_ingreso_rfid', 'presencia_sin_programacion')
ORDER BY fecha_hora DESC;

-- Panel Table: liberaciones recientes
SELECT id, fecha_uso, hora_inicio, hora_fin, estado,
       liberado_en, motivo_liberacion
FROM reservas_control
WHERE salon='101' AND estado='liberado'
ORDER BY liberado_en DESC LIMIT 30;

-- Alerting > New alert rule. Formato Time series; Reduce Last > 0.
-- Ajustar el rango de tiempo y el intervalo de evaluacion en Grafana.
SELECT NOW() AS time, CAST(COUNT(*) AS SIGNED) AS alertas_activas
FROM alertas_salon
WHERE salon='101' AND estado='activa'
  AND tipo IN ('presencia_sin_ingreso_rfid', 'presencia_sin_programacion');
