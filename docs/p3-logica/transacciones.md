# Rutinas transaccionales (Fase 5)

Las dos rutinas están en `database/06_transacciones.sql`.

## Cómo se maneja la transacción

En PostgreSQL una función corre siempre entera dentro de una transacción. Si en cualquier paso hay un `RAISE EXCEPTION` (porque no alcanza el stock, o porque un `CHECK` de la tabla falla), se deshace todo lo que la función había hecho, igual que un `ROLLBACK`. Si termina bien, los cambios quedan con el `COMMIT`. En las pruebas se ve con un `BEGIN; SELECT ...; COMMIT;` explícito para los casos que salen bien, y con un bloque `EXCEPTION` para los que tienen que fallar.

Además, cada rutina tiene un bloque `EXCEPTION WHEN OTHERS` (el `TRY...CATCH` de PL/pgSQL). Si falla algo que no es una de nuestras validaciones, por ejemplo un `CHECK` de la tabla o una política de RLS, el error se atrapa y se devuelve con un mensaje claro, como `La venta no se completó y se deshizo todo (ROLLBACK): ...`, conservando el código de error original. Nuestras propias validaciones (stock insuficiente, cantidades en cero, etc.) salen con su mensaje tal cual.

Las dos rutinas bloquean con `SELECT ... FOR UPDATE` la fila de stock que van a tocar, para que dos operaciones al mismo tiempo no se lleven las mismas unidades.

## Rutina 1: venta (checkout)

```sql
SELECT sp_procesar_venta(1, 'Oficinas del Valle', ARRAY[1, 2], ARRAY[2, 1]);
```

| Parámetro | Tipo | Qué es |
|---|---|---|
| `p_almacen_id` | INT | Almacén que despacha |
| `p_cliente` | VARCHAR | Cliente (puede ir NULL) |
| `p_productos` | INT[] | Ids de los productos |
| `p_cantidades` | INT[] | Cantidad de cada producto, en el mismo orden |

Devuelve el `venta_id` creado.

1. **Validación previa:** recorre todos los productos y revisa que cada uno exista en el almacén y que alcance el stock. Si uno falla, se cancela antes de escribir nada.
2. **Cabecera:** inserta la venta en `ventas` (la fecha y el usuario salen solos por los `DEFAULT`).
3. **Detalle:** una línea por producto en `detalle_venta`, con el precio de venta actual.
4. **Descuento:** resta la cantidad en `stock_almacen`.
5. **Bitácora:** un movimiento `SALIDA` por producto en `movimientos_inventario`, ligado a la venta.

Si el tercer producto de un pedido no alcanza, el primero y el segundo tampoco se descuentan: la venta no queda a medias.

## Rutina 2: transferencia entre almacenes

```sql
SELECT sp_transferir_inventario(1, 2, 1, 5);
```

| Parámetro | Tipo | Qué es |
|---|---|---|
| `p_origen_id` | INT | Almacén que envía |
| `p_destino_id` | INT | Almacén que recibe |
| `p_producto_id` | INT | Producto (uno por transferencia) |
| `p_cantidad` | INT | Unidades a mover |

Devuelve el `transferencia_id` creado.

1. **Validación de origen:** origen y destino distintos, cantidad mayor que cero, el destino existe y el origen tiene las unidades.
2. **Registro:** inserta la transferencia con origen, destino, fecha y usuario. Como la entrada al destino se hace en la misma operación, queda de una vez como `RECIBIDA`.
3. **Salida en origen:** resta las unidades.
4. **Entrada en destino:** suma las unidades. Si el producto nunca había estado en ese almacén, crea la fila con los mismos mínimos del origen y ubicación `S/A` (sin asignar).
5. **Bitácora doble:** un movimiento `SALIDA` en el origen y uno `ENTRADA` en el destino, los dos ligados a la transferencia y valorados al costo unitario.

## Seguridad

- Las dos rutinas son `SECURITY INVOKER`, así que el RLS de quien las llama se aplica. Si un gestor intenta vender o mover desde un almacén que no ve, la fila de stock no aparece y la rutina se cancela.
- En una transferencia el usuario tiene que tener asignados los dos almacenes. Si solo tiene uno, la política de RLS rechaza el registro de la transferencia y se revierte todo. Por ejemplo, `gestor_norte` (solo Bodega Norte) recibe `La transferencia no se completó y se deshizo todo (ROLLBACK): new row violates row-level security policy for table "transferencias"`, mientras que `gestor_regional` (los dos almacenes) sí puede hacerla.
- Quién puede ejecutarlas (`inventory_manager` y `db_admin`, nunca `auditor`) lo define P2 con `GRANT EXECUTE` en `07_permisos.sql`.

## Pruebas relacionadas

En `database/09_pruebas_logica.sql`:

| Prueba | Rol | Qué se ve |
|---|---|---|
| 3 | db_admin | Venta con 5000 teclados: se cancela y el monitor del mismo pedido tampoco se descuenta |
| 5 | db_admin | Transferencia de 5 monitores del almacén 1 al 2: COMMIT y dos movimientos |
| 6 | db_admin | Transferencia de 5000: se cancela y el stock queda igual |
| 9 | inventory_manager (`gestor_norte`) | Venta de 2 mousepads en la Bodega Norte: COMMIT, el stock baja de 45 a 43 y queda un movimiento SALIDA a su nombre |

La prueba 9 se corre con el usuario `gestor_norte` y no con el rol de grupo `inventory_manager`, porque el RLS filtra por usuario y es `gestor_norte` quien tiene asignada la Bodega Norte.
