# Reportes (Fase 4)

Los dos reportes están en `database/05_reportes.sql`. En PostgreSQL no hay `EXEC` ni procedimientos que devuelvan filas como en SQL Server, así que los hicimos como funciones `RETURNS TABLE` en PL/pgSQL y se llaman con `SELECT * FROM ...`. Las dos son `SECURITY INVOKER` (lo que trae PostgreSQL por defecto), entonces corren con los permisos y el RLS de quien las ejecuta.

## Reporte 1: valoración y reabastecimiento

```sql
SELECT * FROM sp_reporte_valoracion_reabastecimiento(1, 10.0);
```

| Parámetro | Tipo | Qué hace |
|---|---|---|
| `p_almacen_id` | INT | Almacén a revisar. Con NULL se revisa toda la empresa. |
| `p_margen_alerta` | NUMERIC | Porcentaje extra sobre el stock mínimo para avisar antes de tiempo. NULL cuenta como 0. |

Cómo trabaja, paso a paso, sobre la tabla temporal `tmp_valoracion`:

1. Revisa los parámetros: el margen no puede ser negativo y el almacén tiene que existir.
2. Carga en la tabla temporal el stock de cada producto activo en cada almacén.
3. Suma lo que viene en camino por transferencias en estado `EN_TRANSITO`.
4. Calcula el valor del inventario (`cantidad × costo_unitario`) y el estado con un `CASE`:
    - **Agotado**: no queda nada.
    - **Crítico**: lo que hay más lo que viene en camino es menor o igual a `stock_minimo × (1 + margen / 100)`.
    - **Óptimo**: todo lo demás.
5. Calcula cuánto pedir (`stock_optimo − stock_actual − en_tránsito`, nunca menos de 0) y cuánto cuesta (`unidades × costo_unitario`).
6. Devuelve todo ordenado por prioridad: primero Agotado, después Crítico y al final Óptimo. Dentro de cada estado va primero lo más caro de reponer.
7. Anota la corrida en la bitácora de reportes (ver más abajo).

Todas las cuentas usan `COALESCE` para que un valor NULL no deje el resultado vacío.

Con los datos de prueba, para el almacén 1 y margen 10 sale el escritorio como Agotado (8 unidades, $1,680 de reposición), el teclado como Crítico (21 unidades, $735) y el resto como Óptimo.

**Seguridad:** maneja costos y presupuestos, así que solo `db_admin` e `inventory_manager` deberían poder ejecutarlo (el `GRANT EXECUTE` lo hace P2 en `07_permisos.sql`). Si el usuario tiene RLS por almacén, la tabla temporal solo se llena con su almacén aunque mande NULL.

## Reporte 2: rotación de inventario

```sql
SELECT * FROM sp_reporte_rotacion_inventario('2026-01-01', '2026-03-31', 2);
```

| Parámetro | Tipo | Qué hace |
|---|---|---|
| `p_fecha_inicio` | DATE | Primer día del periodo (cuenta). |
| `p_fecha_fin` | DATE | Último día del periodo (cuenta). |
| `p_categoria_id` | INT | Categoría a revisar. Si es una categoría padre entran también sus subcategorías. NULL = todas. |

Pasos, sobre la tabla temporal `tmp_rotacion`:

1. Valida las fechas. Si la de inicio es mayor que la de fin lanza el error del enunciado:
   `La fecha de inicio (2026-05-01) no puede ser posterior a la fecha fin (2026-01-01). Operación cancelada.`
2. Carga los productos de la categoría con su stock actual, sumando los almacenes que el usuario puede ver.
3. Suma las salidas por venta del periodo, en unidades y en dinero. El dinero sale del precio guardado en cada movimiento, que es el precio al que se vendió. Las salidas por transferencia no cuentan, porque mueven la mercadería pero no la venden.
4. Calcula el stock promedio del periodo. Con la bitácora de movimientos reconstruye cuánto había al terminar el periodo (stock de hoy menos lo que entró después, más lo que salió después) y cuánto había al empezar (el final menos lo que entró en el periodo, más lo que salió). El promedio es `(inicial + final) / 2`. Aquí sí cuentan las transferencias, porque sí cambian lo que hay en el almacén.
5. Calcula el promedio diario (`unidades / días del periodo`) y los días de inventario restante (`stock actual / promedio diario`). Si no hubo ventas los días quedan en NULL, porque no hay con qué estimar.
6. Clasifica con ABC usando un `FOR` que recorre los productos de mayor a menor valor vendido y va sumando el porcentaje: lo que entra antes del 80 % es **A**, hasta el 95 % es **B** y el resto es **C**.
7. Anota la corrida en la bitácora de reportes.

Resultado con los datos de prueba (primer trimestre, Electrónica):

| sku | stock_promedio | total_salidas_unidades | valor_total_salidas_usd | promedio_diario_salidas | dias_inventario_restante | clasificacion_abc |
|---|---|---|---|---|---|---|
| ELE-101 | 27.5 | 45 | 12600.00 | 0.50 | 30 | Clase A (Alta Rotación) |
| ELE-102 | 16.0 | 28 | 1820.00 | 0.31 | 13 | Clase B (Rotación Media) |
| ELE-105 | 36.5 | 3 | 75.00 | 0.03 | 1050 | Clase C (Baja Rotación) |

Las unidades, el valor, el promedio diario y la clase coinciden con el ejemplo del enunciado. El stock promedio es distinto porque depende de nuestros datos de prueba: por ejemplo, del monitor había 50 al iniciar el trimestre y 5 al terminarlo, así que el promedio es 27.5. Los días del cable DisplayPort dan 1050 y no 1166 porque el enunciado divide entre el promedio ya redondeado (35 / 0.03); nosotros dividimos entre el promedio real (35 / 0.0333).

**Seguridad:** lo pueden ejecutar `db_admin`, `inventory_manager` y `auditor`. El auditor solo lee: el reporte no modifica ninguna tabla del inventario, únicamente su tabla temporal y la bitácora de reportes. Con RLS, las salidas y el stock se calculan solo con los almacenes que el usuario puede ver.

## Detalles que aplican a los dos reportes

**Tablas temporales.** Se crean con `ON COMMIT DROP`, así que se borran solas cuando termina la llamada. Esto evita un problema que encontramos al juntar todo: si `db_admin` corría el reporte y después el auditor lo corría en la misma sesión, la tabla temporal quedaba a nombre de `db_admin` y el auditor no la podía borrar.

**Manejo de excepciones.** Cada función tiene un bloque `EXCEPTION WHEN OTHERS`, que es el equivalente en PL/pgSQL al `TRY...CATCH` de SQL Server. Los errores que lanzamos nosotros (fechas al revés, margen negativo, almacén inexistente) salen tal cual, con el mensaje del enunciado. Cualquier otro error inesperado se atrapa y se devuelve con un mensaje que dice qué reporte falló, conservando el código de error original.

**Bitácora de reportes.** Cada corrida queda en la tabla `bitacora_reportes` con el nombre del reporte, los parámetros, cuántas filas devolvió, el usuario y la fecha. Como el auditor no puede escribir en ninguna tabla, la línea la escribe la función `sp_registrar_bitacora_reporte`, que es `SECURITY DEFINER` (corre como su dueño, `db_admin`) y no hace nada más que ese `INSERT`. El auditor sí puede leer la bitácora para fiscalizar quién corrió qué. Con las pruebas queda así:

| reporte | parametros | filas | usuario |
|---|---|---|---|
| sp_reporte_valoracion_reabastecimiento | almacen=1, margen=10.0 | 5 | db_admin |
| sp_reporte_rotacion_inventario | inicio=2026-01-01, fin=2026-12-31, categoria=todas | 7 | db_admin |
| sp_reporte_valoracion_reabastecimiento | almacen=1, margen=10.0 | 5 | db_admin |
| sp_reporte_rotacion_inventario | inicio=2026-01-01, fin=2026-03-31, categoria=2 | 3 | auditor |

## Pruebas relacionadas

En `database/09_pruebas_logica.sql`: prueba 4 (reporte 1 con `db_admin`), prueba 13 (reporte 2 con `auditor`) y prueba 14 (error de fechas con `auditor`).
