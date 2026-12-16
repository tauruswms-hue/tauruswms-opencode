from datetime import datetime

from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from modules.auditoria import registrar_movimiento
from modules.batch_utils import DatoInvalido
from modules.context import get_tenant_filter
from modules.db_config import _get_admin_connection, get_db_connection
from modules.estados import tomar_estado
from modules.sql_dialect import (
    cast_as_int,
    concat,
    execute_insert,
    group_concat,
    in_clause_sql,
    limit_sql,
    quote,
    substring_index,
    upsert_incremental_sql,
)
from modules.sql_dialect import year as year_func

omc_bp = Blueprint('omc', __name__)

# Roles que pueden confirmar una OMC (además se pide la contraseña del usuario)
ROLES_CONFIRMAN = ('ADMIN', 'SUPERADMIN')


def _puede_confirmar():
    return session.get('rol', '').upper() in ROLES_CONFIRMAN


def _id(valor):
    """Id entero de un formulario, o 0 si no es un id."""
    try:
        return int(str(valor if valor is not None else '').strip() or 0)
    except ValueError:
        return 0


def _ubicacion_destino(cursor, valor, tenant_id):
    """Id de la ubicación destino: tiene que existir, ser de la empresa y estar activa."""
    id_destino = _id(valor)
    if not id_destino:
        raise DatoInvalido('Debe seleccionar una ubicación destino.')
    cursor.execute("SELECT codigo, activo FROM ubicaciones WHERE id = %s AND (%s IS NULL OR tenant_id = %s)",
                   (id_destino, tenant_id, tenant_id))
    fila = cursor.fetchone()
    if not fila:
        raise DatoInvalido('La ubicación destino elegida no existe.')
    if not fila['activo']:
        raise DatoInvalido(f'La ubicación destino "{fila["codigo"]}" está inactiva.')
    return id_destino


def _verificar_contenedor_destino(cursor, contenedor_destino, id_destino, tenant_id):
    """Un contenedor destino que ya tiene stock tiene que estar en la ubicación destino.

    Si estaba en otra, al confirmar quedaba el mismo contenedor con stock en dos ubicaciones.
    """
    cursor.execute("""
        SELECT u.codigo FROM stockcontable sc
        JOIN ubicaciones u ON u.id = sc.Ubicacion
        WHERE sc.IDContenedor = %s AND sc.Ubicacion <> %s
          AND (sc.StockTotal <> 0 OR sc.StockDisponible <> 0)
          AND (%s IS NULL OR sc.tenant_id = %s)
    """, (contenedor_destino, id_destino, tenant_id, tenant_id))
    otra = cursor.fetchone()
    if otra:
        raise DatoInvalido(f'El contenedor destino {contenedor_destino} está en la ubicación {otra["codigo"]}, '
                           'no en la ubicación destino elegida.')


def _borrar_filas_en_cero(cursor, contenedor, id_ubicacion, tenant_id):
    """Quita las filas de stock que quedaron con todas sus cantidades en cero."""
    cursor.execute("""
        DELETE FROM stockcontable
        WHERE IDContenedor = %s AND Ubicacion = %s
          AND StockTotal = 0 AND StockDisponible = 0 AND StockEntrando = 0 AND StockSaliendo = 0
          AND (%s IS NULL OR tenant_id = %s)
    """, (contenedor, id_ubicacion, tenant_id, tenant_id))


def _generar_numero_omc(cursor, tenant_id):
    anio = datetime.now().year
    expr = cast_as_int(substring_index("numero", "-", -1))
    cursor.execute(
        f"SELECT MAX({expr}) AS max_seq "
        f"FROM omc WHERE {year_func('fecha_creacion')} = %s AND (%s IS NULL OR tenant_id = %s)",
        (anio, tenant_id, tenant_id)
    )
    seq = (cursor.fetchone()['max_seq'] or 0) + 1
    return f"OMC-{anio}-{seq:05d}"


def _crear_stock_saliendo(cursor, contenedor, id_ubicacion, usuario, ahora, tenant_id, conn=None):
    cursor.execute("""
        SELECT Material, Lote, TipoStock, StockDisponible AS cantidad
        FROM stockcontable
        WHERE IDContenedor = %s AND Ubicacion = %s AND StockDisponible > 0
          AND (%s IS NULL OR tenant_id = %s)
    """, (contenedor, id_ubicacion, tenant_id, tenant_id))
    salientes = cursor.fetchall()
    cursor.execute("""
        UPDATE stockcontable
        SET StockSaliendo    = StockDisponible,
            StockDisponible  = 0,
            StockTotal       = 0,
            UltimoMovimiento = %s,
            UsuarioUltimoMov = %s
        WHERE IDContenedor = %s AND Ubicacion = %s AND StockDisponible > 0
          AND (%s IS NULL OR tenant_id = %s)
    """, (ahora, usuario, contenedor, id_ubicacion, tenant_id, tenant_id))
    if conn is not None:
        for rec in salientes:
            registrar_movimiento(
                conn, tenant_id=tenant_id, accion='OMC_CREAR', usuario=usuario,
                modulo='omc', id_ubicacion=id_ubicacion, id_material=rec['Material'],
                id_contenedor=contenedor, lote=rec['Lote'], tipo_stock=rec['TipoStock'],
                cantidad=-rec['cantidad'],
                detalle='Stock reservado como saliente al crear la OMC')
    return cursor.rowcount


def _crear_stock_entrando(cursor, contenedor_origen, id_origen, id_destino,
                          usuario, ahora, contenedor_destino=None, tenant_id=None, conn=None):
    contenedor_dest = contenedor_destino or contenedor_origen
    cursor.execute("""
        SELECT Material, Lote, TipoStock, StockSaliendo, FechaVencimiento
        FROM stockcontable
        WHERE IDContenedor = %s AND Ubicacion = %s AND StockSaliendo > 0
          AND (%s IS NULL OR tenant_id = %s)
    """, (contenedor_origen, id_origen, tenant_id, tenant_id))
    registros = cursor.fetchall()
    for rec in registros:
        cols = ['Ubicacion', 'Material', 'Lote', 'TipoStock', 'IDContenedor',
                'StockTotal', 'StockDisponible', 'StockEntrando', 'StockSaliendo',
                'UltimaEntrada', 'UltimoMovimiento', 'FechaVencimiento', 'UsuarioUltimoMov', 'tenant_id']
        increment = ['StockEntrando']
        passthrough = ['UltimoMovimiento', 'UsuarioUltimoMov']
        sql = upsert_incremental_sql('stockcontable', cols, ['Ubicacion', 'Material', 'IDContenedor'], increment, passthrough)
        cursor.execute(sql, (
            id_destino, rec['Material'], rec['Lote'], rec['TipoStock'], contenedor_dest,
            0, 0, rec['StockSaliendo'], 0, None, ahora, rec['FechaVencimiento'], usuario, tenant_id
        ))
        if conn is not None:
            registrar_movimiento(
                conn, tenant_id=tenant_id, accion='OMC_CREAR', usuario=usuario,
                modulo='omc', id_ubicacion=id_destino, id_material=rec['Material'],
                id_contenedor=contenedor_dest, lote=rec['Lote'], tipo_stock=rec['TipoStock'],
                cantidad=rec['StockSaliendo'],
                detalle='Stock entrando al destino de la OMC')
    return len(registros)


def _get_contenedores_omc(cursor, id_omc, tenant_id=None):
    """Lista de contenedores de la OMC con info de ubicación origen."""
    cursor.execute("""
        SELECT oc.id, oc.id_contenedor, oc.id_contenedor_destino, oc.id_ubicacion_origen,
               u.codigo AS origen_codigo, u.descipcion AS origen_nombre
        FROM omc_contenedores oc
        JOIN ubicaciones u ON oc.id_ubicacion_origen = u.id
        WHERE oc.id_omc = %s AND (%s IS NULL OR u.tenant_id = %s)
        ORDER BY oc.id
    """, (id_omc, tenant_id, tenant_id))
    return cursor.fetchall()


# ============================================================================
# LISTADO
# ============================================================================
@omc_bp.route('/omc')
def listar():
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"""
                SELECT o.*,
                       ud.codigo    AS destino_codigo, ud.descipcion AS destino_nombre,
                       r.numero     AS recepcion_numero,
                       p.nro_pedido AS pedido_numero,
                       {group_concat('oc.id_contenedor', 'oc.id_contenedor')} AS contenedores_lista,
                       COUNT(oc.id) AS num_contenedores,
                       CASE WHEN COUNT(oc.id) = 1 THEN MAX(uo.codigo)
                            ELSE {concat('COUNT(oc.id)', "' ubicaciones'")}
                       END AS origen_display
                FROM omc o
                JOIN ubicaciones ud ON o.id_ubicacion_destino = ud.id
                LEFT JOIN recepciones_cabecera r ON o.id_recepcion = r.id_recepcion
                LEFT JOIN pedidos_cabecera p ON o.id_pedido = p.id_pedido
                LEFT JOIN omc_contenedores oc ON o.id_omc = oc.id_omc
                LEFT JOIN ubicaciones uo ON oc.id_ubicacion_origen = uo.id
                WHERE (%s IS NULL OR o.tenant_id = %s)
                GROUP BY o.id_omc
                ORDER BY o.id_omc DESC
            """, (tenant_id, tenant_id))
            omcs = cursor.fetchall()

            cursor.execute("""
                SELECT DISTINCT oc.id_contenedor 
                FROM omc_contenedores oc
                JOIN omc o ON oc.id_omc = o.id_omc
                WHERE (%s IS NULL OR o.tenant_id = %s)
                ORDER BY oc.id_contenedor
            """, (tenant_id, tenant_id))
            contenedores = [r['id_contenedor'] for r in cursor.fetchall()]

        conn_admin = _get_admin_connection()
        try:
            with conn_admin.cursor() as cursor_admin:
                cursor_admin.execute("SELECT dias_filtro_fechas FROM tenants WHERE id = %s", (tenant_id,))
                param = cursor_admin.fetchone()
                dias_filtro = param['dias_filtro_fechas'] if param else 30
        finally:
            conn_admin.close()

        return render_template('omc.html', omcs=omcs, contenedores=contenedores, dias_filtro=dias_filtro)
    finally:
        conn.close()


# ============================================================================
# NUEVA OMC — formulario
# ============================================================================
@omc_bp.route('/omc/nueva')
def nueva():
    return render_template('omc_nueva.html')


# ============================================================================
# GUARDAR NUEVA OMC (manual)
# ============================================================================
@omc_bp.route('/omc/guardar', methods=['POST'])
def guardar():
    d = request.form
    id_destino         = d.get('id_ubicacion_destino', '').strip()
    contenedor_destino = (d.get('id_contenedor_destino') or '').strip().upper() or None
    observaciones      = d.get('observaciones') or None

    contenedores_input = request.form.getlist('contenedores_origen[]')
    origenes_input     = request.form.getlist('origenes[]')

    if not id_destino:
        flash("Debe seleccionar una ubicación destino.", "warning")
        return redirect(url_for('omc.nueva'))

    # Build and validate pairs (contenedor, id_origen)
    pares = []
    seen = set()
    for i, cont in enumerate(contenedores_input):
        cont = cont.strip().upper()
        if not cont:
            continue
        if i >= len(origenes_input) or not origenes_input[i]:
            flash(f"El contenedor {cont} no tiene ubicación origen definida.", "warning")
            return redirect(url_for('omc.nueva'))
        if cont in seen:
            flash(f"El contenedor {cont} está duplicado.", "warning")
            return redirect(url_for('omc.nueva'))
        seen.add(cont)
        if not _id(origenes_input[i]):
            flash(f"El contenedor {cont} tiene una ubicación origen inválida.", "warning")
            return redirect(url_for('omc.nueva'))
        pares.append({'contenedor': cont, 'id_origen': _id(origenes_input[i])})

    if not pares:
        flash("Debe agregar al menos un contenedor.", "warning")
        return redirect(url_for('omc.nueva'))

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            ahora   = datetime.now()
            usuario = session.get('nombre', 'sistema')
            tenant_id = get_tenant_filter()
            id_destino = _ubicacion_destino(cursor, id_destino, tenant_id)

            # Validate each container
            for par in pares:
                contenedor = par['contenedor']
                id_origen  = par['id_origen']

                cursor.execute("""
                    SELECT SUM(StockDisponible) AS total_disp,
                           SUM(StockSaliendo)  AS total_sal,
                           SUM(StockEntrando)  AS total_ent
                    FROM stockcontable
                    WHERE IDContenedor = %s AND Ubicacion = %s
                      AND (%s IS NULL OR tenant_id = %s)
                """, (contenedor, id_origen, tenant_id, tenant_id))
                row = cursor.fetchone()
                if not row or not row['total_disp']:
                    flash(f"Contenedor {contenedor}: sin stock disponible en la ubicación seleccionada.", "warning")
                    return redirect(url_for('omc.nueva'))
                if row['total_sal'] or row['total_ent']:
                    flash(f"Contenedor {contenedor}: tiene movimientos pendientes.", "warning")
                    return redirect(url_for('omc.nueva'))

                # No pending OMC for this container+origin
                cursor.execute("""
                    SELECT o.id_omc, o.numero FROM omc o
                    JOIN omc_contenedores oc ON o.id_omc = oc.id_omc
                    WHERE oc.id_contenedor = %s AND oc.id_ubicacion_origen = %s AND o.estado = 'Pendiente'
                      AND (%s IS NULL OR o.tenant_id = %s)
                """, (contenedor, id_origen, tenant_id, tenant_id))
                existente = cursor.fetchone()
                if existente:
                    flash(f"Contenedor {contenedor}: ya existe la OMC {existente['numero']} pendiente.", "warning")
                    return redirect(url_for('omc.nueva'))

                if id_origen == id_destino and not contenedor_destino:
                    flash(f"Contenedor {contenedor}: origen y destino no pueden ser la misma ubicación.", "warning")
                    return redirect(url_for('omc.nueva'))

            # Validate destination container (if any)
            if contenedor_destino:
                cursor.execute("""
                    SELECT SUM(StockSaliendo) AS total_sal, SUM(StockEntrando) AS total_ent
                    FROM stockcontable WHERE IDContenedor = %s
                      AND (%s IS NULL OR tenant_id = %s)
                """, (contenedor_destino, tenant_id, tenant_id))
                row_dest = cursor.fetchone()
                if row_dest and (row_dest['total_sal'] or row_dest['total_ent']):
                    flash(f"El contenedor destino {contenedor_destino} tiene movimientos pendientes.", "warning")
                    return redirect(url_for('omc.nueva'))
                _verificar_contenedor_destino(cursor, contenedor_destino, id_destino, tenant_id)

            numero = _generar_numero_omc(cursor, tenant_id)

            # Stock operations per container
            for par in pares:
                _crear_stock_saliendo(cursor, par['contenedor'], par['id_origen'], usuario, ahora, tenant_id, conn=conn)
                _crear_stock_entrando(cursor, par['contenedor'], par['id_origen'], id_destino,
                                      usuario, ahora, contenedor_destino, tenant_id, conn=conn)

            id_omc = execute_insert(cursor, """
                INSERT INTO omc
                    (numero, id_contenedor, id_ubicacion_origen,
                     id_contenedor_destino, id_ubicacion_destino,
                     id_recepcion, estado, observaciones, usuario_creacion, fecha_creacion, tenant_id)
                VALUES (%s, NULL, NULL, %s, %s, NULL, 'Pendiente', %s, %s, %s, %s)
            """, (numero, contenedor_destino, id_destino, observaciones, usuario, ahora, tenant_id))

            # Insert omc_contenedores rows
            for par in pares:
                cursor.execute("""
                    INSERT INTO omc_contenedores
                        (id_omc, id_contenedor, id_contenedor_destino, id_ubicacion_origen, tenant_id)
                    VALUES (%s, %s, %s, %s, %s)
                """, (id_omc, par['contenedor'], contenedor_destino, par['id_origen'], tenant_id))

            conn.commit()
            flash(f"OMC {numero} creada con {len(pares)} contenedor(es).", "success")
            return redirect(url_for('omc.ver', id_omc=id_omc))

    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), "warning")
        return redirect(url_for('omc.nueva'))
    except Exception as e:
        conn.rollback()
        flash(f"Error al crear la OMC: {e!s}", "danger")
        return redirect(url_for('omc.nueva'))
    finally:
        conn.close()


# ============================================================================
# VER OMC
# ============================================================================
@omc_bp.route('/omc/ver/<int:id_omc>')
def ver(id_omc):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT o.*,
                       ud.codigo    AS destino_codigo, ud.descipcion AS destino_nombre,
                       r.numero     AS recepcion_numero,
                       p.nro_pedido AS pedido_numero
                FROM omc o
                JOIN ubicaciones ud ON o.id_ubicacion_destino = ud.id
                LEFT JOIN recepciones_cabecera r ON o.id_recepcion = r.id_recepcion
                LEFT JOIN pedidos_cabecera p ON o.id_pedido = p.id_pedido
                WHERE o.id_omc = %s AND (%s IS NULL OR o.tenant_id = %s)
            """, (id_omc, tenant_id, tenant_id))
            omc = cursor.fetchone()

            if not omc:
                flash("OMC no encontrada.", "danger")
                return redirect(url_for('omc.listar'))

            contenedores = _get_contenedores_omc(cursor, id_omc, tenant_id)

            # Stock en origen — per container at its origin location
            stock_origen = []
            for cont in contenedores:
                cursor.execute("""
                    SELECT sc.*, m.codigo AS mat_codigo, m.nombre AS mat_nombre,
                           u.codigo AS ubi_codigo,
                           %s AS contenedor_id
                    FROM stockcontable sc
                    JOIN materiales m ON sc.Material = m.id
                    JOIN ubicaciones u ON sc.Ubicacion = u.id
                    WHERE sc.IDContenedor = %s AND sc.Ubicacion = %s
                      AND (%s IS NULL OR sc.tenant_id = %s)
                    ORDER BY m.codigo
                """, (cont['id_contenedor'], cont['id_contenedor'], cont['id_ubicacion_origen'], tenant_id, tenant_id))
                stock_origen.extend(cursor.fetchall())

            # Stock en destino — all containers at the destination location
            cont_dests = list({c.get('id_contenedor_destino') or c['id_contenedor'] for c in contenedores})
            stock_destino = []
            if cont_dests:
                ph = in_clause_sql(cont_dests)
                cursor.execute(f"""
                    SELECT sc.*, m.codigo AS mat_codigo, m.nombre AS mat_nombre,
                           u.codigo AS ubi_codigo
                    FROM stockcontable sc
                    JOIN materiales m ON sc.Material = m.id
                    JOIN ubicaciones u ON sc.Ubicacion = u.id
                    WHERE sc.IDContenedor IN ({ph}) AND sc.Ubicacion = %s
                      AND (%s IS NULL OR sc.tenant_id = %s)
                    ORDER BY sc.IDContenedor, m.codigo
                """, (*tuple(cont_dests), omc['id_ubicacion_destino'], tenant_id, tenant_id))
                stock_destino = cursor.fetchall()

            # Las activas, más el destino que la OMC ya tiene aunque haya quedado inactivo
            cursor.execute("""SELECT id, codigo, descipcion AS nombre FROM ubicaciones
                              WHERE (activo = 1 OR id = %s) AND (%s IS NULL OR tenant_id = %s) ORDER BY codigo""",
                           (omc['id_ubicacion_destino'] or 0, tenant_id, tenant_id))
            ubicaciones = cursor.fetchall()

        es_admin = _puede_confirmar()
        return render_template('omc_ver.html',
                               omc=omc,
                               contenedores=contenedores,
                               stock_origen=stock_origen,
                               stock_destino=stock_destino,
                               ubicaciones=ubicaciones,
                               es_admin=es_admin)
    finally:
        conn.close()


# ============================================================================
# CONFIRMAR OMC
# ============================================================================
@omc_bp.route('/omc/confirmar/<int:id_omc>', methods=['POST'])
def confirmar(id_omc):
    tenant_id = get_tenant_filter()
    if not _puede_confirmar():
        flash("Solo un administrador puede confirmar una OMC.", "danger")
        return redirect(url_for('omc.ver', id_omc=id_omc))

    password = request.form.get('password_admin', '')
    if not password:
        flash("Debe ingresar la contraseña de administrador.", "warning")
        return redirect(url_for('omc.ver', id_omc=id_omc))

    conn_admin = _get_admin_connection()
    try:
        with conn_admin.cursor() as cursor_admin:
            cursor_admin.execute(
                "SELECT password_hash FROM usuarios WHERE id = %s AND activo = 1",
                (session.get('user_id'),)
            )
            user = cursor_admin.fetchone()
    finally:
        conn_admin.close()

    if not user or not check_password_hash(user['password_hash'], password):
        flash("Contraseña incorrecta.", "danger")
        return redirect(url_for('omc.ver', id_omc=id_omc))

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM omc WHERE id_omc = %s AND estado = 'Pendiente' AND (%s IS NULL OR tenant_id = %s)",
                (id_omc, tenant_id, tenant_id)
            )
            omc = cursor.fetchone()
            if not omc:
                flash("La OMC no existe o no está en estado Pendiente.", "danger")
                return redirect(url_for('omc.listar'))

            ahora    = datetime.now()
            usuario  = session.get('nombre', 'sistema')
            # Tomar la OMC antes de mover stock: si otro la confirmó o anuló a la vez, no se mueve dos veces
            if not tomar_estado(cursor, 'omc', 'id_omc', id_omc, 'Pendiente', 'Confirmada', tenant_id,
                                fecha_confirmacion=ahora, usuario_confirmacion=usuario):
                conn.rollback()
                flash("La OMC ya fue procesada por otro usuario.", "danger")
                return redirect(url_for('omc.ver', id_omc=id_omc))
            contenedores = _get_contenedores_omc(cursor, id_omc, tenant_id)

            # Capturar materiales para Cantidad_preparada ANTES de mover el stock
            materiales_confirmados = []
            if omc.get('id_pedido'):
                for cont in contenedores:
                    cont_dest = cont.get('id_contenedor_destino') or cont['id_contenedor']
                    cursor.execute("""
                        SELECT Material, TipoStock, StockEntrando AS cantidad
                        FROM stockcontable
                        WHERE IDContenedor = %s AND Ubicacion = %s AND StockEntrando > 0
                          AND (%s IS NULL OR tenant_id = %s)
                    """, (cont_dest, omc['id_ubicacion_destino'], tenant_id, tenant_id))
                    materiales_confirmados.extend(cursor.fetchall())

            filas = 0
            for cont in contenedores:
                cont_dest = cont.get('id_contenedor_destino') or cont['id_contenedor']

                cursor.execute("""
                    SELECT Material, Lote, TipoStock, StockSaliendo AS cantidad
                    FROM stockcontable
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockSaliendo > 0
                      AND (%s IS NULL OR tenant_id = %s)
                """, (cont['id_contenedor'], cont['id_ubicacion_origen'], tenant_id, tenant_id))
                origen_salientes = cursor.fetchall()

                cursor.execute("""
                    SELECT Ubicacion, Material, Lote, TipoStock,
                           SUM(StockEntrando) AS cantidad
                    FROM stockcontable
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockEntrando > 0
                      AND (%s IS NULL OR tenant_id = %s)
                    GROUP BY Ubicacion, Material, Lote, TipoStock
                """, (cont_dest, omc['id_ubicacion_destino'], tenant_id, tenant_id))
                destino_entrantes = cursor.fetchall()

                # Eliminar contenedor de la ubicación origen
                cursor.execute("""
                    DELETE FROM stockcontable
                    WHERE IDContenedor = %s AND Ubicacion = %s
                      AND (%s IS NULL OR tenant_id = %s)
                """, (cont['id_contenedor'], cont['id_ubicacion_origen'], tenant_id, tenant_id))

                # Convertir StockEntrando en disponible en destino
                cursor.execute("""
                    UPDATE stockcontable
                    SET StockTotal       = StockTotal       + StockEntrando,
                        StockDisponible  = StockDisponible  + StockEntrando,
                        StockEntrando    = 0,
                        UltimaEntrada    = %s,
                        UltimoMovimiento = %s,
                        UsuarioUltimoMov = %s
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockEntrando > 0
                      AND (%s IS NULL OR tenant_id = %s)
                """, (ahora, ahora, usuario, cont_dest, omc['id_ubicacion_destino'], tenant_id, tenant_id))
                filas += cursor.rowcount

                for rec in origen_salientes:
                    registrar_movimiento(
                        conn, tenant_id=tenant_id, accion='CONFIRMAR_OMC', usuario=usuario,
                        modulo='omc', id_ubicacion=cont['id_ubicacion_origen'],
                        id_material=rec['Material'], id_contenedor=cont['id_contenedor'],
                        lote=rec['Lote'], tipo_stock=rec['TipoStock'], cantidad=-rec['cantidad'],
                        detalle=f"Stock sale del origen al confirmar OMC {omc['numero']}")
                for rec in destino_entrantes:
                    registrar_movimiento(
                        conn, tenant_id=tenant_id, accion='CONFIRMAR_OMC', usuario=usuario,
                        modulo='omc', id_ubicacion=rec['Ubicacion'],
                        id_material=rec['Material'], id_contenedor=cont_dest,
                        lote=rec['Lote'], tipo_stock=rec['TipoStock'], cantidad=rec['cantidad'],
                        detalle=f"Stock pasó a Disponible en destino (OMC {omc['numero']})")

            # Si vino de una recepción
            if omc['id_recepcion']:
                cursor.execute("""
                    UPDATE recepciones_cabecera
                    SET estado = 'Confirmada'
                    WHERE id_recepcion = %s AND estado = 'Cerrada'
                      AND (%s IS NULL OR tenant_id = %s)
                      AND NOT EXISTS (SELECT 1 FROM omc o2
                                      WHERE o2.id_recepcion = recepciones_cabecera.id_recepcion
                                        AND o2.estado = 'Pendiente' AND o2.id_omc <> %s)
                """, (omc['id_recepcion'], tenant_id, tenant_id, omc['id_omc']))

            # Si vino de un pedido: actualizar Cantidad_preparada y verificar si está completo
            if omc.get('id_pedido'):
                for mat in materiales_confirmados:
                    # Solo el renglón del mismo tipo de stock: con el material pedido en dos tipos,
                    # lo preparado se sumaba a los dos renglones
                    cursor.execute("""
                        UPDATE pedidos_detalle
                        SET Cantidad_preparada = Cantidad_preparada + %s
                        WHERE id_pedido = %s AND id_material = %s AND LOWER(tipo_stock) = LOWER(%s)
                          AND (%s IS NULL OR tenant_id = %s)
                    """, (mat['cantidad'], omc['id_pedido'], mat['Material'], mat['TipoStock'], tenant_id, tenant_id))

                cursor.execute("""
                    SELECT COUNT(*) AS total,
                           SUM(CASE WHEN estado = 'Confirmada' THEN 1 ELSE 0 END) AS confirmadas
                    FROM omc
                    WHERE id_pedido = %s AND estado != 'Anulada'
                      AND (%s IS NULL OR tenant_id = %s)
                """, (omc['id_pedido'], tenant_id, tenant_id))
                counts = cursor.fetchone()
                if counts and counts['total'] > 0 and counts['total'] == counts['confirmadas']:
                    cursor.execute("""
                        UPDATE pedidos_cabecera SET estado = 'Preparado'
                        WHERE id_pedido = %s AND estado NOT IN ('Preparado', 'Despachado', 'Anulado')
                          AND (%s IS NULL OR tenant_id = %s)
                    """, (omc['id_pedido'], tenant_id, tenant_id))

            conn.commit()
            flash(f"OMC {omc['numero']} confirmada. {filas} registro(s) de stock pasaron a Disponible.", "success")

    except Exception as e:
        conn.rollback()
        flash(f"Error al confirmar la OMC: {e!s}", "danger")
    finally:
        conn.close()

    return redirect(url_for('omc.ver', id_omc=id_omc))


# ============================================================================
# MODIFICAR OMC — solo cambia destino y observaciones
# ============================================================================
@omc_bp.route('/omc/modificar/<int:id_omc>', methods=['POST'])
def modificar(id_omc):
    tenant_id = get_tenant_filter()
    d = request.form
    new_destino   = d.get('id_ubicacion_destino')
    observaciones = d.get('observaciones') or None

    if not new_destino:
        flash("Debe indicar la ubicación destino.", "warning")
        return redirect(url_for('omc.ver', id_omc=id_omc))

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM omc WHERE id_omc = %s AND estado = 'Pendiente' AND (%s IS NULL OR tenant_id = %s)",
                (id_omc, tenant_id, tenant_id)
            )
            omc = cursor.fetchone()
            if not omc:
                flash("La OMC no existe o no está en estado Pendiente.", "danger")
                return redirect(url_for('omc.listar'))

            old_destino     = omc['id_ubicacion_destino']
            new_destino_int = _ubicacion_destino(cursor, new_destino, tenant_id)
            ahora           = datetime.now()
            usuario         = session.get('nombre', 'sistema')
            contenedores = _get_contenedores_omc(cursor, id_omc, tenant_id)

            # Mismas reglas que al crear: con el origen como destino, al confirmar se borraba el stock
            for cont in contenedores:
                if cont.get('id_contenedor_destino'):
                    _verificar_contenedor_destino(cursor, cont['id_contenedor_destino'], new_destino_int, tenant_id)
                elif cont['id_ubicacion_origen'] == new_destino_int:
                    raise DatoInvalido(f'Contenedor {cont["id_contenedor"]}: origen y destino no pueden ser la misma ubicación.')

            for cont in contenedores if new_destino_int != old_destino else []:
                cont_dest = cont.get('id_contenedor_destino') or cont['id_contenedor']

                cursor.execute("""
                    SELECT Material, Lote, TipoStock, StockEntrando AS cantidad
                    FROM stockcontable
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockEntrando > 0
                      AND (%s IS NULL OR tenant_id = %s)
                """, (cont_dest, old_destino, tenant_id, tenant_id))
                dest_entrantes = cursor.fetchall()

                # Eliminar StockEntrando en destino actual
                cursor.execute("""
                    UPDATE stockcontable
                    SET StockEntrando = 0, UltimoMovimiento = %s, UsuarioUltimoMov = %s
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockEntrando > 0
                      AND (%s IS NULL OR tenant_id = %s)
                """, (ahora, usuario, cont_dest, old_destino, tenant_id, tenant_id))
                for rec in dest_entrantes:
                    registrar_movimiento(
                        conn, tenant_id=tenant_id, accion='MODIFICAR_OMC', usuario=usuario,
                        modulo='omc', id_ubicacion=old_destino, id_material=rec['Material'],
                        id_contenedor=cont_dest, lote=rec['Lote'], tipo_stock=rec['TipoStock'],
                        cantidad=-rec['cantidad'],
                        detalle=f"Stock entrando removido del destino anterior (OMC {omc['numero']})")
                _borrar_filas_en_cero(cursor, cont_dest, old_destino, tenant_id)

                # Crear StockEntrando en nuevo destino
                _crear_stock_entrando(cursor, cont['id_contenedor'], cont['id_ubicacion_origen'],
                                      new_destino_int, usuario, ahora,
                                      cont.get('id_contenedor_destino'), tenant_id, conn=conn)

            cursor.execute("""
                UPDATE omc
                SET id_ubicacion_destino = %s, observaciones = %s
                WHERE id_omc = %s AND (%s IS NULL OR tenant_id = %s)
            """, (new_destino_int, observaciones, id_omc, tenant_id, tenant_id))

            conn.commit()
            flash(f"OMC {omc['numero']} modificada correctamente.", "success")

    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), "warning")
    except Exception as e:
        conn.rollback()
        flash(f"Error al modificar la OMC: {e!s}", "danger")
    finally:
        conn.close()

    return redirect(url_for('omc.ver', id_omc=id_omc))


# ============================================================================
# ANULAR OMC
# ============================================================================
@omc_bp.route('/omc/anular/<int:id_omc>', methods=['POST'])
def anular(id_omc):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM omc WHERE id_omc = %s AND estado = 'Pendiente' AND (%s IS NULL OR tenant_id = %s)",
                (id_omc, tenant_id, tenant_id)
            )
            omc = cursor.fetchone()
            if not omc:
                flash("La OMC no existe o no está en estado Pendiente.", "danger")
                return redirect(url_for('omc.listar'))

            ahora        = datetime.now()
            usuario      = session.get('nombre', 'sistema')
            if not tomar_estado(cursor, 'omc', 'id_omc', id_omc, 'Pendiente', 'Anulada', tenant_id,
                                fecha_anulacion=ahora, usuario_anulacion=usuario):
                conn.rollback()
                flash("La OMC ya fue procesada por otro usuario.", "danger")
                return redirect(url_for('omc.ver', id_omc=id_omc))
            contenedores = _get_contenedores_omc(cursor, id_omc, tenant_id)

            for cont in contenedores:
                cont_dest = cont.get('id_contenedor_destino') or cont['id_contenedor']

                cursor.execute("""
                    SELECT Material, Lote, TipoStock, StockEntrando AS cantidad
                    FROM stockcontable
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockEntrando > 0
                      AND (%s IS NULL OR tenant_id = %s)
                """, (cont_dest, omc['id_ubicacion_destino'], tenant_id, tenant_id))
                dest_entrantes = cursor.fetchall()

                cursor.execute("""
                    SELECT Material, Lote, TipoStock, StockSaliendo AS cantidad
                    FROM stockcontable
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockSaliendo > 0
                      AND (%s IS NULL OR tenant_id = %s)
                """, (cont['id_contenedor'], cont['id_ubicacion_origen'], tenant_id, tenant_id))
                origen_salientes = cursor.fetchall()

                # Eliminar StockEntrando en destino
                cursor.execute("""
                    UPDATE stockcontable
                    SET StockEntrando    = 0,
                        UltimoMovimiento = %s,
                        UsuarioUltimoMov = %s
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockEntrando > 0
                      AND (%s IS NULL OR tenant_id = %s)
                """, (ahora, usuario, cont_dest, omc['id_ubicacion_destino'], tenant_id, tenant_id))

                # Convertir StockSaliendo en disponible en origen
                cursor.execute("""
                    UPDATE stockcontable
                    SET StockTotal       = StockTotal       + StockSaliendo,
                        StockDisponible  = StockDisponible  + StockSaliendo,
                        StockSaliendo    = 0,
                        UltimaEntrada    = %s,
                        UltimoMovimiento = %s,
                        UsuarioUltimoMov = %s
                    WHERE IDContenedor = %s AND Ubicacion = %s AND StockSaliendo > 0
                      AND (%s IS NULL OR tenant_id = %s)
                """, (ahora, ahora, usuario, cont['id_contenedor'], cont['id_ubicacion_origen'], tenant_id, tenant_id))

                _borrar_filas_en_cero(cursor, cont_dest, omc['id_ubicacion_destino'], tenant_id)

                for rec in dest_entrantes:
                    registrar_movimiento(
                        conn, tenant_id=tenant_id, accion='ANULAR_OMC', usuario=usuario,
                        modulo='omc', id_ubicacion=omc['id_ubicacion_destino'],
                        id_material=rec['Material'], id_contenedor=cont_dest,
                        lote=rec['Lote'], tipo_stock=rec['TipoStock'], cantidad=-rec['cantidad'],
                        detalle=f"Stock entrando removido al anular OMC {omc['numero']}")
                for rec in origen_salientes:
                    registrar_movimiento(
                        conn, tenant_id=tenant_id, accion='ANULAR_OMC', usuario=usuario,
                        modulo='omc', id_ubicacion=cont['id_ubicacion_origen'],
                        id_material=rec['Material'], id_contenedor=cont['id_contenedor'],
                        lote=rec['Lote'], tipo_stock=rec['TipoStock'], cantidad=rec['cantidad'],
                        detalle=f"Stock vuelve a Disponible en origen al anular OMC {omc['numero']}")

            # Si vino de una recepción: la mercadería ingresó y queda disponible en la ubicación de
            # recepción (el origen de la OMC). La recepción pasa a Confirmada con esa ubicación como
            # destino; antes quedaba Cerrada para siempre, sin ningún paso siguiente.
            if omc['id_recepcion']:
                cursor.execute("""
                    UPDATE recepciones_cabecera
                    SET estado = 'Confirmada', id_ubicacion_destino = id_ubicacion_recep
                    WHERE id_recepcion = %s AND estado = 'Cerrada'
                      AND (%s IS NULL OR tenant_id = %s)
                      AND NOT EXISTS (SELECT 1 FROM omc o2
                                      WHERE o2.id_recepcion = recepciones_cabecera.id_recepcion
                                        AND o2.estado = 'Pendiente' AND o2.id_omc <> %s)
                """, (omc['id_recepcion'], tenant_id, tenant_id, omc['id_omc']))

            # Si vino de un pedido (antes se anulaba el pedido entero, aunque tuviera otras OMC):
            #   - sin otras OMC en curso ni confirmadas, vuelve a Pendiente;
            #   - si las que le quedan están todas confirmadas, queda Preparado (la misma regla que al
            #     confirmar: sin esto quedaba en Trabajo para siempre);
            #   - con alguna todavía pendiente, no cambia.
            if omc.get('id_pedido'):
                cursor.execute("""SELECT SUM(CASE WHEN estado = 'Pendiente'  THEN 1 ELSE 0 END) AS pendientes,
                                         SUM(CASE WHEN estado = 'Confirmada' THEN 1 ELSE 0 END) AS confirmadas
                                  FROM omc WHERE id_pedido = %s""", (omc['id_pedido'],))
                quedan = cursor.fetchone()
                if not (quedan['pendientes'] or 0):
                    nuevo_estado = 'Preparado' if (quedan['confirmadas'] or 0) else 'Pendiente'
                    cursor.execute("""
                        UPDATE pedidos_cabecera
                        SET estado = %s
                        WHERE id_pedido = %s AND estado IN ('Trabajo', 'Trabajo OMC')
                          AND (%s IS NULL OR tenant_id = %s)
                    """, (nuevo_estado, omc['id_pedido'], tenant_id, tenant_id))

            conn.commit()
            flash(f"OMC {omc['numero']} anulada. Stock liberado en todos los orígenes.", "success")

    except Exception as e:
        conn.rollback()
        flash(f"Error al anular la OMC: {e!s}", "danger")
    finally:
        conn.close()

    return redirect(url_for('omc.ver', id_omc=id_omc))


# ============================================================================
# AJAX: Buscar contenedores disponibles (origen)
# ============================================================================
@omc_bp.route('/omc/buscar_contenedores')
def buscar_contenedores():
    tenant_id = get_tenant_filter()
    q      = request.args.get('q',    '').strip()
    ubi    = request.args.get('ubi',  '').strip()
    tipo   = request.args.get('tipo', '').strip()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            sql = f"""
                SELECT sc.IDContenedor,
                       u.id              AS ubicacion_id,
                       u.codigo          AS ubicacion_codigo,
                       u.descipcion      AS ubicacion_nombre,
                       tu.id             AS tipo_id,
                       tu.{quote('descripcion')}     AS tipo_nombre,
                       SUM(sc.StockDisponible) AS total_disponible
                FROM stockcontable sc
                JOIN ubicaciones u    ON sc.Ubicacion    = u.id
                JOIN tipoubicacion tu ON u.tipoubicacion = tu.id
                WHERE sc.IDContenedor LIKE %s
                  AND (%s IS NULL OR sc.tenant_id = %s)
            """
            params = [f'%{q}%', tenant_id, tenant_id]
            if ubi:
                sql += " AND (u.codigo LIKE %s OR u.descipcion LIKE %s)"
                params += [f'%{ubi}%', f'%{ubi}%']
            if tipo:
                sql += " AND tu.id = %s"
                params.append(int(tipo))
            sql += f"""
                GROUP BY sc.IDContenedor, sc.Ubicacion, u.id, u.codigo, u.descipcion, tu.id, tu.{quote('descripcion')}
                HAVING SUM(sc.StockDisponible) > 0
                   AND SUM(sc.StockSaliendo)   = 0
                   AND SUM(sc.StockEntrando)   = 0
                ORDER BY u.codigo, sc.IDContenedor
                {limit_sql(30)}
            """
            cursor.execute(sql, params)
            return jsonify(cursor.fetchall())
    finally:
        conn.close()


# ============================================================================
# AJAX: Tipos de ubicación (para filtros)
# ============================================================================
@omc_bp.route('/omc/tipos_ubicacion')
def tipos_ubicacion():
    picking = request.args.get('picking', '').strip()
    tenant_id = session.get('tenant_id')
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            sql = f"SELECT id, {quote('descripcion')} AS nombre FROM tipoubicacion WHERE (%s IS NULL OR tenant_id = %s)"
            params = [tenant_id, tenant_id]
            if picking == '1':
                sql += " AND soporte_picking = 1"
            sql += f" ORDER BY {quote('descripcion')}"
            cursor.execute(sql, params)
            return jsonify(cursor.fetchall())
    finally:
        conn.close()


# ============================================================================
# AJAX: Buscar contenedores destino
# ============================================================================
@omc_bp.route('/omc/buscar_contenedores_destino')
def buscar_contenedores_destino():
    q       = request.args.get('q', '').strip()
    excluir = request.args.get('excluir', '').strip().upper()
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            like = f'%{q}%'
            cursor.execute(f"""
                SELECT sc.IDContenedor,
                       u.id           AS ubicacion_id,
                       u.codigo       AS ubicacion_codigo,
                       u.descipcion   AS ubicacion_nombre,
                       SUM(sc.StockDisponible) AS total_disponible
                FROM stockcontable sc
                JOIN ubicaciones u ON sc.Ubicacion = u.id
                WHERE sc.IDContenedor LIKE %s
                  AND sc.IDContenedor != %s
                  AND (%s IS NULL OR u.tenant_id = %s)
                GROUP BY sc.IDContenedor, sc.Ubicacion, u.id, u.codigo, u.descipcion
                HAVING SUM(sc.StockSaliendo) = 0
                   AND SUM(sc.StockEntrando) = 0
                ORDER BY sc.IDContenedor
                {limit_sql(20)}
            """, (like, excluir or '', tenant_id, tenant_id))
            return jsonify(cursor.fetchall())
    finally:
        conn.close()


# ============================================================================
# AJAX: Buscar ubicaciones
# ============================================================================
@omc_bp.route('/omc/buscar_ubicaciones')
def buscar_ubicaciones():
    tenant_id = get_tenant_filter()
    q       = request.args.get('q',       '').strip()
    picking = request.args.get('picking', '').strip()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            like = f'%{q}%'
            sql = f"""
                SELECT u.id, u.codigo, u.descipcion AS nombre, t.{quote('descripcion')} AS tipo
                FROM ubicaciones u
                JOIN tipoubicacion t ON u.tipoubicacion = t.id
                WHERE (u.codigo LIKE %s OR u.descipcion LIKE %s) AND u.activo = 1
                  AND (%s IS NULL OR u.tenant_id = %s)
            """
            params = [like, like, tenant_id, tenant_id]
            if picking == '1':
                sql += " AND t.soporte_picking = 1"
            sql += f" ORDER BY u.codigo {limit_sql(20)}"
            cursor.execute(sql, params)
            return jsonify(cursor.fetchall())
    finally:
        conn.close()
