# Matriz de permisos RBAC (Fase 2)

Los roles se crean en `database/03_roles.sql` y los permisos se dan en `database/07_permisos.sql`. La idea es la de mínimo privilegio: primero se le quita todo a `PUBLIC` (esquema, tablas, secuencias y rutinas) y después a cada rol se le da solo lo que necesita para su trabajo.

## Roles y usuarios de ejemplo

Los roles son de grupo (`NOLOGIN`). Las personas entran con usuarios que heredan de esos roles.

| Rol | Para quién es | Atributos especiales | Usuarios de ejemplo |
|---|---|---|---|
| `db_admin` | Administrador general | `CREATEROLE`, `BYPASSRLS`, dueño del esquema y de todos los objetos | `admin_demo` |
| `inventory_manager` | Gestor de inventario de una o varias sucursales | ninguno | `gestor_central` (almacén 1), `gestor_norte` (almacén 2), `gestor_regional` (los dos) |
| `auditor` | Auditoría y fiscalización | ninguno | `auditor_demo` |
| `operador` | Empleado operativo sin permisos gerenciales ni analíticos | ninguno | `operador_demo` (almacén 1) |

El enunciado pide como mínimo los tres primeros. Agregamos `operador` porque la prueba 10 habla de "un rol operativo sin permisos gerenciales o analíticos asignados", y así se puede demostrar que un empleado común no llega a los reportes.

`db_admin` recibe los otros tres roles `WITH ADMIN OPTION` para poder asignarlos a usuarios nuevos, pero con `INHERIT FALSE` y `SET FALSE`, o sea que no hereda sus permisos ni puede hacerse pasar por ellos. No es superusuario: puede crear usuarios y es dueño de la estructura, que es lo que pide el enunciado.

## Permisos sobre tablas

S = SELECT, I = INSERT, U = UPDATE, D = DELETE. Una raya significa que no tiene ningún permiso.

| Tabla | db_admin | inventory_manager | auditor | operador |
|---|---|---|---|---|
| `categorias` | todo (dueño) | S | S | S |
| `proveedores` | todo (dueño) | S | S | – |
| `almacenes` | todo (dueño) | S | S | S |
| `productos` | todo (dueño) | S, I, U | S | S |
| `stock_almacen` | todo (dueño) | S, I, U | S | S |
| `ventas` | todo (dueño) | S, I | S | – |
| `detalle_venta` | todo (dueño) | S, I | S | – |
| `transferencias` | todo (dueño) | S, I, U (solo `estado` y `fecha_recepcion`) | S | – |
| `movimientos_inventario` | todo (dueño) | S, I | S | – |
| `usuario_almacen` | todo (dueño) | S (solo sus filas) | – | S (solo sus filas) |
| `bitacora_reportes` | todo (dueño) | – | S | – |

Ningún rol que no sea `db_admin` tiene `DELETE`. Las ventas, transferencias y movimientos son historia del inventario: si algo sale mal se corrige con otro movimiento, no borrando.

Además de estos permisos, las tablas operativas tienen RLS, así que lo que cada usuario ve dentro de la tabla depende de los almacenes que tiene asignados. Eso se explica en la parte de RLS (`arquitectura-rls.md`).

## Permisos sobre rutinas (EXECUTE)

| Rutina | db_admin | inventory_manager | auditor | operador |
|---|---|---|---|---|
| `sp_reporte_valoracion_reabastecimiento` | Sí (dueño) | Sí | No | No |
| `sp_reporte_rotacion_inventario` | Sí (dueño) | Sí | Sí | No |
| `sp_procesar_venta` | Sí (dueño) | Sí | No | No |
| `sp_transferir_inventario` | Sí (dueño) | Sí | No | No |
| `sp_registrar_bitacora_reporte` | Sí (dueño) | Sí (la usan los reportes) | Sí (la usan los reportes) | No |

Por qué así:

- **Valoración y reabastecimiento:** maneja costos unitarios y presupuestos de compra, así que solo es para gerencia y administración. El auditor y el operador quedan fuera (prueba 10).
- **Rotación:** es un análisis histórico, por eso lo puede correr el auditor (prueba 13). No modifica ninguna tabla del inventario.
- **Venta y transferencia:** cambian existencias. Solo las ejecutan quienes operan el inventario. El auditor tiene prohibido llamarlas (prueba 15).
- **Bitácora de reportes:** es `SECURITY DEFINER` y lo único que hace es agregar una línea en `bitacora_reportes`. Así queda registro de cada reporte sin darle al auditor permiso de escribir en ninguna tabla.

## Esquema

| Objeto | db_admin | inventory_manager | auditor | operador |
|---|---|---|---|---|
| Esquema `inventario` | dueño | USAGE | USAGE | USAGE |
| Crear objetos (DDL) | Sí | No | No | No |
| Crear usuarios / roles | Sí | No | No | No |

La prueba 2 lo comprueba: un `inventory_manager` que intenta `CREATE ROLE`, `CREATE TABLE` o `ALTER TABLE` recibe `permission denied`.

## Pruebas que validan la matriz

| Prueba | Usuario | Qué se comprueba |
|---|---|---|
| 1 | db_admin | Crea y borra tablas, crea roles, hace GRANT/REVOKE y corre los dos reportes |
| 2 | inventory_manager | No puede crear roles ni cambiar la estructura |
| 10 | operador_demo | No puede ejecutar el reporte de valoración |
| 11 | auditor_demo | No puede insertar, actualizar ni borrar |
| 12 | auditor_demo | Puede leer los movimientos de inventario |
| 13 | auditor | Puede ejecutar el reporte de rotación |
| 15 | auditor_demo | No puede ejecutar la venta ni la transferencia, ni escribir directo en esas tablas |
