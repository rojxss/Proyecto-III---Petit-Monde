# Pruebas funcionales

Las 15 pruebas del enunciado están en dos archivos: `database/08_pruebas_seguridad.sql` (pruebas 1, 2, 7, 8, 10, 11, 12 y 15) y `database/09_pruebas_logica.sql` (pruebas 3, 4, 5, 6, 9, 13 y 14). Se ejecutan solas al final de `run_all.sql`.

Cada prueba cumple las dos reglas del enunciado:

- Antes de la llamada imprime su número con `RAISE NOTICE`, por ejemplo `>>> PRUEBA 9: Venta de 2 unidades en su almacén`.
- Cambia al rol o usuario de la prueba con `SET ROLE` y al terminar vuelve con `RESET ROLE`.

Las pruebas que tienen que fallar (permisos negados, stock insuficiente, fechas al revés) atrapan el error en un bloque `EXCEPTION` e imprimen el mensaje que devolvió el motor. Así el script sigue con la siguiente prueba y se ve el error tal cual.

## Resultados

Todas se corrieron seguidas desde una base vacía con `run_all.sql`, sin ningún error.

| Prueba | Usuario / rol | Qué se hizo | Resultado obtenido |
|---|---|---|---|
| 1 | db_admin | Crear y borrar una tabla, crear un rol, GRANT/REVOKE, ver todo el stock y correr los dos reportes | Todo permitido. Ve las 7 filas de stock de los dos almacenes (sin RLS). Valoración: 5 filas. Rotación: 7 filas. |
| 2 | inventory_manager | `CREATE ROLE`, `CREATE TABLE` y `ALTER TABLE` | Los tres rechazados: `permission denied to create role`, `permission denied for schema inventario` y `must be owner of table productos`. |
| 3 | db_admin | Venta de 2 monitores y 5000 teclados en el almacén 1 | `No hay suficiente stock de ELE-102 en el almacén 1: se pidieron 5000 y solo hay 4. Operación cancelada.` El monitor tampoco se descontó (15 antes y 15 después) y no quedó ninguna venta. |
| 4 | db_admin | `sp_reporte_valoracion_reabastecimiento(1, 10.0)` | 5 filas: escritorio Agotado (reponer 8, $1,680), teclado Crítico (reponer 21, $735) y el resto Óptimo. |
| 5 | db_admin | Transferir 5 monitores del almacén 1 al 2 con `BEGIN ... COMMIT` | Almacén 1 baja de 15 a 10, almacén 2 queda con 5 (la fila se creó porque no tenía monitores) y hay dos movimientos: SALIDA en 1 y ENTRADA en 2. |
| 6 | db_admin | Transferir 5000 monitores | `El almacén 1 solo tiene 10 unidades del producto 1 y se quieren mover 5000. Operación cancelada.` El stock de los dos almacenes y la cantidad de transferencias no cambiaron. |
| 7 | gestor_norte | `SELECT` de todo `stock_almacen` sin filtros | Solo ve las 2 filas del almacén 2. La tabla real tiene 7. |
| 8 | gestor_norte | Ver, actualizar e insertar en el almacén 1 | Ve 0 filas, actualiza 0 filas y los `INSERT` se rechazan con `new row violates row-level security policy`. El stock del almacén 1 quedó intacto. |
| 9 | gestor_norte | Venta de 2 mousepads en su bodega con `BEGIN ... COMMIT` | Venta confirmada. El stock baja de 45 a 43 y queda el movimiento SALIDA a nombre de `gestor_norte`. |
| 10 | operador_demo | `sp_reporte_valoracion_reabastecimiento(1, 10.0)` | `permission denied for function sp_reporte_valoracion_reabastecimiento` |
| 11 | auditor_demo | `INSERT` y `UPDATE` en productos, `DELETE` en movimientos | Los tres rechazados con `permission denied for table ...` |
| 12 | auditor_demo | Consultar `movimientos_inventario` | Ve los movimientos de las dos sucursales (entradas y salidas de cada almacén). |
| 13 | auditor | `sp_reporte_rotacion_inventario('2026-01-01', '2026-03-31', 2)` | 3 filas: ELE-101 Clase A, ELE-102 Clase B y ELE-105 Clase C, con promedio diario y días de inventario. La corrida queda en la bitácora de reportes a nombre de `auditor`. |
| 14 | auditor | Mismo reporte con la fecha de inicio después de la fecha fin | `ERROR: La fecha de inicio (2026-05-01) no puede ser posterior a la fecha fin (2026-01-01). Operación cancelada.` |
| 15 | auditor_demo | Llamar la venta y la transferencia, y escribir directo en ventas y stock | Todo rechazado: `permission denied for function sp_procesar_venta`, `... sp_transferir_inventario`, `... for table ventas` y `... for table stock_almacen`. |

## Cómo ejecutarlas

Con PostgreSQL 16 o superior y `psql`:

```
cd database
psql -U postgres -d petit_monde -v ON_ERROR_STOP=1 -f run_all.sql
```

`run_all.sql` borra todo lo anterior, crea el esquema, carga los datos, crea los roles, el RLS, los reportes, las rutinas y los permisos, y al final corre las 15 pruebas. Con Docker también se puede usar `npm run db:up` y después `npm run db:reset`.

El archivo `.sql` de la entrega (`entrega/Proyecto3_PetitMonde.sql`) es la unión de todos los scripts en ese mismo orden, y se corre igual desde una base vacía.
