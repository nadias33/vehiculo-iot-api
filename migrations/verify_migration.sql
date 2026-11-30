-- =============================================================================
-- CHECKLIST DE VERIFICACIÓN ANTES / DESPUÉS DE LA MIGRACIÓN V001
-- Ejecutar antes del respaldo y después de V001__admin_iot_up.sql para confirmar
-- que ningún dato histórico fue eliminado ni modificado.
-- =============================================================================

USE vehiculo_iot;

-- 1. Conteos de tablas históricas (deben mantenerse intactos o crecer aditivamente)
SELECT 'vehiculos' AS tabla, COUNT(*) AS filas FROM vehiculos
UNION ALL SELECT 'comandos', COUNT(*) FROM comandos
UNION ALL SELECT 'estado_vehiculo', COUNT(*) FROM estado_vehiculo
UNION ALL SELECT 'historial_comandos', COUNT(*) FROM historial_comandos
UNION ALL SELECT 'demos', COUNT(*) FROM demos
UNION ALL SELECT 'demo_movimientos', COUNT(*) FROM demo_movimientos;

-- 2. Conteos de tablas nuevas del módulo 4.3
SELECT 'roles' AS tabla_nueva, COUNT(*) AS filas FROM roles
UNION ALL SELECT 'usuarios', COUNT(*) FROM usuarios
UNION ALL SELECT 'modelos_vehiculo', COUNT(*) FROM modelos_vehiculo
UNION ALL SELECT 'modelo_comandos', COUNT(*) FROM modelo_comandos
UNION ALL SELECT 'asignaciones_vehiculo', COUNT(*) FROM asignaciones_vehiculo
UNION ALL SELECT 'sesiones_invitado', COUNT(*) FROM sesiones_invitado
UNION ALL SELECT 'bitacora_auditoria', COUNT(*) FROM bitacora_auditoria;

-- 3. Integridad referencial y stored procedures vigentes
SHOW PROCEDURE STATUS WHERE Db = 'vehiculo_iot';
SELECT id_vehiculo, nombre, id_modelo, numero_serie, estado_comercial, activo FROM vehiculos;
