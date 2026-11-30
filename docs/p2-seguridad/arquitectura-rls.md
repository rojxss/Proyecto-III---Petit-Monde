# Arquitectura de la seguridad a nivel de fila (Fase 3)

Todo está en `database/04_rls.sql`. Usamos las políticas de Row-Level Security de PostgreSQL (`CREATE POLICY`), que es el equivalente al `CREATE SECURITY POLICY` de SQL Server. El filtro lo aplica el motor en cada consulta, así que ni las consultas ni las funciones tienen que agregar un `WHERE` por su cuenta: la aplicación cliente no cambia.

## Cómo sabe el motor qué almacenes le tocan a cada usuario

Se creó la tabla `usuario_almacen`, que dice sobre qué almacenes tiene autoridad cada usuario:

| usuario | almacen_id | Significado |
|---|---|---|
| `gestor_central` | 1 | Almacén Central (Cartago) |
| `gestor_norte` | 2 | Bodega Norte (San José) |
| `gestor_regional` | 1 y 2 | Gestor de las dos sucursales |
| `operador_demo` | 1 | Empleado del Almacén Central |

El contexto de sesión es el propio usuario conectado (`current_user`). Cada política pregunta "¿el `almacen_id` de esta fila está entre los almacenes asignados a `current_user`?". Si no está, la fila no existe para ese usuario.

Para dar o quitar acceso a una sucursal no hay que tocar ninguna política: basta con insertar o borrar una fila en `usuario_almacen`.

La propia tabla `usuario_almacen` también tiene RLS: cada gestor u operador solo ve sus propias asignaciones, no las de los demás.

## Políticas por tabla

| Tabla | Política | A quién aplica | Regla |
|---|---|---|---|
| `stock_almacen` | `p_stock_asignado` | inventory_manager, operador | Ver y modificar solo filas de sus almacenes (`USING` y `WITH CHECK`) |
| `stock_almacen` | `p_stock_auditor` | auditor | Ver todo, solo lectura |
| `movimientos_inventario` | `p_mov_asignado` | inventory_manager, operador | Solo movimientos de sus almacenes |
| `movimientos_inventario` | `p_mov_auditor` | auditor | Ver todo |
| `ventas` | `p_ventas_asignado` | inventory_manager, operador | Solo ventas de sus almacenes |
| `ventas` | `p_ventas_auditor` | auditor | Ver todo |
| `detalle_venta` | `p_detalle_asignado` | inventory_manager, operador | Solo el detalle de ventas que puede ver (se apoya en la política de `ventas`) |
| `detalle_venta` | `p_detalle_auditor` | auditor | Ver todo |
| `transferencias` | `p_transf_ver` | inventory_manager | Ver las que salen o llegan a uno de sus almacenes |
| `transferencias` | `p_transf_crear` | inventory_manager | Crear solo si tiene asignados el origen y el destino |
| `transferencias` | `p_transf_recibir` | inventory_manager | Marcar como recibida solo si el destino es suyo |
| `transferencias` | `p_transf_auditor` | auditor | Ver todo |
| `usuario_almacen` | `p_usuario_almacen_propio` | inventory_manager, operador | Solo sus propias asignaciones |

Detalles importantes:

- **`USING` y `WITH CHECK`:** `USING` filtra lo que se puede leer, actualizar o borrar. `WITH CHECK` revisa las filas nuevas o modificadas. Por eso un gestor de la Bodega Norte no puede ni ver el stock del Almacén Central ni insertar una fila con `almacen_id = 1`.
- **db_admin:** tiene el atributo `BYPASSRLS` y es dueño de las tablas, así que ve todo. Es el "bypass autorizado" que menciona el enunciado.
- **auditor:** tiene políticas que solo son `FOR SELECT` con `USING (true)`: ve todas las sucursales pero nunca escribe (además, RBAC no le da `INSERT`, `UPDATE` ni `DELETE`).
- **Rol de grupo sin usuario:** el rol `inventory_manager` por sí solo no tiene almacenes en `usuario_almacen`, entonces no ve filas. Las pruebas usan los usuarios (`gestor_norte`, etc.), que es como trabaja la gente de verdad.

## RLS dentro de los reportes y las rutinas

Las cuatro funciones de la lógica de negocio son `SECURITY INVOKER`, o sea que corren con los permisos de quien las llama. Eso hace que el RLS se aplique solo, sin código extra:

- **Reporte de valoración:** aunque el gestor de la Bodega Norte mande `NULL` para pedir toda la empresa, la tabla temporal solo se llena con el stock que él ve, así que nunca obtiene costos de otra sucursal.
- **Reporte de rotación:** las salidas, el stock promedio y los días de inventario se calculan solo con los movimientos de sus almacenes.
- **Venta:** si el gestor intenta vender desde un almacén que no tiene asignado, la fila de stock no aparece y la venta se cancela.
- **Transferencia:** como el enunciado anticipa, hay un conflicto cuando el usuario solo tiene una de las dos sucursales. La política `p_transf_crear` exige tener las dos, así que la transferencia se rechaza y la transacción completa se revierte. Lo probamos así:

```
SET ROLE gestor_norte;   -- solo tiene la Bodega Norte
SELECT sp_transferir_inventario(2, 1, 5, 1);
ERROR:  La transferencia no se completó y se deshizo todo (ROLLBACK):
        new row violates row-level security policy for table "transferencias" (código 42501)

SET ROLE gestor_regional;   -- tiene las dos
SELECT sp_transferir_inventario(2, 1, 5, 1);   -- se completa
```

## Evidencia: cada rol ve un subconjunto distinto

Al final de `database/08_pruebas_seguridad.sql` hay un bloque que entra con cada usuario y cuenta cuántas filas ve en cada tabla. Esta es la salida real al correr `run_all.sql` desde una base limpia:

| Usuario | Almacenes que ve en stock | stock_almacen | movimientos | ventas | detalle_venta |
|---|---|---|---|---|---|
| db_admin | 1, 2 | 7 | 30 | 10 | 17 |
| gestor_central | 1 | 5 | 20 | 6 | 11 |
| gestor_norte | 2 | 2 | 10 | 4 | 6 |
| gestor_regional | 1, 2 | 7 | 30 | 10 | 17 |
| operador_demo | 1 | 5 | sin acceso | sin acceso | sin acceso |
| auditor_demo | 1, 2 | 7 | 30 | 10 | 17 |

Sobre la misma tabla, `gestor_central` ve 5 filas de stock y `gestor_norte` ve 2, y entre los dos suman las 7 que ven el administrador y el auditor. El operador ve el stock de su almacén pero no tiene permiso sobre ventas ni movimientos (eso lo corta RBAC antes de llegar al RLS).

## Pruebas del enunciado que lo demuestran

**Prueba 7** (`gestor_norte`): consulta todo `stock_almacen` sin ningún filtro y solo recibe filas del almacén 2.

```
 usuario      | almacen_id | productos_visibles | unidades
--------------+------------+--------------------+----------
 gestor_norte |          2 |                  2 |       53
```

Como contraste, la misma tabla vista sin RLS tiene 5 filas del almacén 1 y 2 del almacén 2.

**Prueba 8** (`gestor_norte` intentando tocar el Almacén Central):

```
a) select stock del almacén 1 -> 0 filas (el registro existe, rls lo oculta)
b) update stock del almacén 1 -> 0 filas modificadas
c) select ventas del almacén 1 -> 0 filas
d) insert en almacén 1 rechazado -> new row violates row-level security policy for table "stock_almacen"
e) insert de venta en almacén 1 rechazado -> new row violates row-level security policy for table "ventas"
ok: el stock del almacén 1 permanece intacto
```

**Prueba 9** (`gestor_norte` vendiendo en su propia bodega): la venta se confirma, los mousepads bajan de 45 a 43 y queda el movimiento `SALIDA` a su nombre. Es el caso permitido de la misma política.
