import datetime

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

from modules.auditoria import registrar_movimiento
from modules.context import get_tenant_filter
from modules.db_config import get_db_connection
from modules.errores import error_interno
from modules.estados import tomar_estado
from modules.filtro_fechas import condicion_rango, params_rango, rango_listado
from modules.numeracion import insertar_numerado
from modules.omc import ROLES_CONFIRMAN, password_del_usuario_ok
from modules.sql_dialect import in_clause_sql

inventario_bp = Blueprint('inventario', __name__)


# ── Listar inventarios ────────────────────────────────────────────────────────

@inventario_bp.route('/inventario')
def listar():
    tenant_id = get_tenant_filter()
    rango = rango_listado(request.args, tenant_id)
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"""
                SELECT ic.*,
                       COUNT(id2.id)                                   AS total_lineas,
                       SUM(id2.stock_contado IS NOT NULL)              AS lineas_contadas,
                       SUM(ABS(COALESCE(id2.stock_contado,0) - id2.stock_sistema) > 0
                           AND id2.stock_contado IS NOT NULL)          AS lineas_con_diferencia
                FROM inventarios_cabecera ic
                LEFT JOIN inventarios_detalle id2 ON id2.id_inventario = ic.id
                WHERE (%s IS NULL OR ic.tenant_id = %s)
                  AND {condicion_rango('ic.fecha_creacion', 'ic.estado', ('Ajustado', 'Anulado'))}
                GROUP BY ic.id
                ORDER BY ic.id DESC
            """, (tenant_id, tenant_id, *params_rango(rango)))
            inventarios = cursor.fetchall()

            cursor.execute("""
                SELECT DISTINCT u.id, u.codigo, u.descipcion
                FROM stockcontable sc
                JOIN ubicaciones u ON sc.Ubicacion = u.id
                WHERE (sc.StockTotal > 0 OR sc.StockDisponible > 0)
                  AND (%s IS NULL OR u.tenant_id = %s)
                ORDER BY u.codigo
            """, (tenant_id, tenant_id))
            ubicaciones = cursor.fetchall()

            cursor.execute("""
                SELECT DISTINCT m.id, m.codigo, m.nombre
                FROM stockcontable sc
                JOIN materiales m ON sc.Material = m.id
                WHERE (sc.StockTotal > 0 OR sc.StockDisponible > 0)
                  AND (%s IS NULL OR m.tenant_id = %s)
                ORDER BY m.codigo
            """, (tenant_id, tenant_id))
            materiales = cursor.fetchall()

        from modules import conteo_ciclico
        dias = conteo_ciclico.dias_ciclo(tenant_id) if tenant_id else None
        ciclo = conteo_ciclico.resumen(conn, tenant_id, dias) if dias else None
        return render_template('inventario.html',
                               inventarios=inventarios,
                               rango=rango,
                               ubicaciones=ubicaciones,
                               materiales=materiales,
                               ciclo=ciclo)
    finally:
        conn.close()


# ── Crear nuevo inventario ────────────────────────────────────────────────────

def crear_inventario(cursor, tenant_id, usuario, descripcion=None, ubicaciones=None, material=None, origen='manual'):
    """Crea un inventario Abierto con las posiciones de stock del alcance. Devuelve (numero, id, posiciones).

    Alcance: todas las posiciones con stock, las de `ubicaciones` (ids), las de `material` (id), o las
    de ese material en esas ubicaciones.
    `origen`: 'manual' o 'ciclico' (conteo cíclico, modules/conteo_ciclico.py). Devuelve None si
    no hay posiciones. No hace commit.
    """
    where_extra = "AND (sc.StockTotal > 0 OR sc.StockDisponible > 0)"
    params = []
    if material:
        where_extra += " AND sc.Material = %s"
        params.append(int(material))
    if ubicaciones:
        where_extra += f" AND sc.Ubicacion IN ({in_clause_sql(ubicaciones)})"
        params.extend(int(x) for x in ubicaciones)
    cursor.execute(f"""
        SELECT sc.Ubicacion, sc.Material, sc.IDContenedor, sc.Lote,
               sc.TipoStock, sc.StockTotal
        FROM stockcontable sc
        WHERE 1=1 AND (%s IS NULL OR sc.tenant_id = %s) {where_extra}
        ORDER BY sc.Ubicacion, sc.Material, sc.IDContenedor
    """, (tenant_id, tenant_id, *params))
    posiciones = cursor.fetchall()
    if not posiciones:
        return None
    numero, id_inventario = insertar_numerado(
        cursor, 'inventario', tenant_id,
        "INSERT INTO inventarios_cabecera (numero, descripcion, usuario_creacion, origen, tenant_id) "
        "VALUES (%s, %s, %s, %s, %s)",
        (descripcion or None, usuario, origen, tenant_id))
    cursor.executemany("""
        INSERT INTO inventarios_detalle
            (id_inventario, id_ubicacion, id_material, id_contenedor, lote, tipo_stock, stock_sistema, tenant_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    """, [
        (id_inventario, p['Ubicacion'], p['Material'],
         p['IDContenedor'], p['Lote'], p['TipoStock'], p['StockTotal'], tenant_id)
        for p in posiciones
    ])
    return numero, id_inventario, len(posiciones)


@inventario_bp.route('/inventario/ciclico/generar', methods=['POST'])
def generar_ciclico():
    """Genera ahora el conteo cíclico del día (lo mismo que hace la tarea conteo_ciclico.py)."""
    from modules import conteo_ciclico
    tenant_id = get_tenant_filter()
    dias = conteo_ciclico.dias_ciclo(tenant_id) if tenant_id else None
    if not dias:
        flash('El conteo cíclico no está configurado para su empresa.', 'warning')
        return redirect(url_for('inventario.listar'))
    conn = get_db_connection()
    try:
        numero, id_inventario, ubicaciones, posiciones = conteo_ciclico.generar(
            conn, tenant_id, session.get('nombre', 'sistema'), dias)
        flash(f'Conteo cíclico {numero} generado: {ubicaciones} ubicación(es), {posiciones} posición(es).', 'success')
        return redirect(url_for('inventario.detalle', id_inventario=id_inventario))
    except conteo_ciclico.ConteoNoGenerado as e:
        flash(str(e), 'warning')
    except Exception as e:
        flash(error_interno('No se pudo generar el conteo cíclico', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('inventario.listar'))


@inventario_bp.route('/inventario/crear', methods=['POST'])
def crear():
    descripcion   = request.form.get('descripcion', '').strip()
    modo          = request.form.get('modo', 'todo')
    id_material   = request.form.get('id_material', '').strip()
    id_ubicaciones = request.form.getlist('id_ubicaciones')
    usuario = session.get('nombre', 'sistema')
    tenant_id = get_tenant_filter()

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            creado = crear_inventario(
                cursor, tenant_id, usuario, descripcion,
                ubicaciones=id_ubicaciones if modo == 'ubicaciones' else None,
                material=id_material if modo == 'material' and id_material else None)
            if not creado:
                flash('No se encontraron posiciones de stock con los filtros seleccionados.', 'warning')
                return redirect(url_for('inventario.listar'))
            numero, id_inventario, cantidad = creado

        conn.commit()
        flash(f'Inventario {numero} creado con {cantidad} posiciones.', 'success')
        return redirect(url_for('inventario.detalle', id_inventario=id_inventario))
    except Exception as e:
        conn.rollback()
        flash(error_interno('Error al crear inventario', e), 'danger')
        return redirect(url_for('inventario.listar'))
    finally:
        conn.close()


# ── Detalle / conteo ──────────────────────────────────────────────────────────

@inventario_bp.route('/inventario/<int:id_inventario>', endpoint='detalle_legacy')
@inventario_bp.route('/inventario/ver/<int:id_inventario>', endpoint='detalle')
def ver_inventario(id_inventario):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT * FROM inventarios_cabecera WHERE id = %s AND (%s IS NULL OR tenant_id = %s)", 
                (id_inventario, tenant_id, tenant_id)
            )
            inventario = cursor.fetchone()
            if not inventario:
                flash('Inventario no encontrado.', 'danger')
                return redirect(url_for('inventario.listar'))

            cursor.execute("""
                SELECT d.*,
                       u.codigo      AS ubicacion_codigo,
                       u.descipcion  AS ubicacion_descripcion,
                       m.codigo      AS material_codigo,
                       m.nombre      AS material_nombre
                FROM inventarios_detalle d
                LEFT JOIN ubicaciones u ON d.id_ubicacion = u.id
                LEFT JOIN materiales  m ON d.id_material  = m.id
                WHERE d.id_inventario = %s
                  AND (%s IS NULL OR d.tenant_id = %s)
                ORDER BY u.codigo, m.codigo, d.id_contenedor
            """, (id_inventario, tenant_id, tenant_id))
            lineas = cursor.fetchall()

        con_diferencia = sum(1 for l in lineas
                             if l['stock_contado'] is not None and l['stock_contado'] != l['stock_sistema'])
        return render_template('inventario_detalle.html',
                               inventario=inventario, lineas=lineas, con_diferencia=con_diferencia,
                               puede_ajustar=session.get('rol', '').upper() in ROLES_CONFIRMAN)
    finally:
        conn.close()


# ── Guardar conteo de una línea (AJAX) ────────────────────────────────────────

@inventario_bp.route('/inventario/linea/<int:id_linea>/contar', methods=['POST'])
def guardar_conteo(id_linea):
    tenant_id = get_tenant_filter()
    data = request.get_json()
    if data is None:
        return jsonify({'ok': False, 'error': 'Sin datos'}), 400

    try:
        cantidad = float(data.get('cantidad'))
        if cantidad < 0:
            return jsonify({'ok': False, 'error': 'La cantidad no puede ser negativa'}), 400
    except (TypeError, ValueError):
        return jsonify({'ok': False, 'error': 'Cantidad inválida'}), 400

    usuario = session.get('nombre', 'sistema')
    ahora = datetime.datetime.now()

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # Verificar que el inventario esté Abierto y pertenezca al tenant
            cursor.execute("""
                SELECT ic.estado, d.stock_sistema
                FROM inventarios_detalle d
                JOIN inventarios_cabecera ic ON ic.id = d.id_inventario
                WHERE d.id = %s AND (%s IS NULL OR ic.tenant_id = %s)
            """, (id_linea, tenant_id, tenant_id))
            row = cursor.fetchone()
            if not row:
                return jsonify({'ok': False, 'error': 'Línea no encontrada'}), 404
            if row['estado'].upper() != 'ABIERTO':
                return jsonify({'ok': False, 'error': 'El inventario está cerrado'}), 400

            stock_sistema = float(row['stock_sistema'])
            diferencia = cantidad - stock_sistema

            cursor.execute("""
                UPDATE inventarios_detalle
                SET stock_contado  = %s,
                    fecha_conteo   = %s,
                    usuario_conteo = %s
                WHERE id = %s
                  AND (%s IS NULL OR tenant_id = %s)
                  AND EXISTS (SELECT 1 FROM inventarios_cabecera ic
                              WHERE ic.id = inventarios_detalle.id_inventario AND ic.estado = 'Abierto')
            """, (cantidad, ahora, usuario, id_linea, tenant_id, tenant_id))
            if cursor.rowcount == 0:
                # 0 filas también si se guardó el mismo valor en el mismo segundo: ver si de verdad se cerró
                cursor.execute("""SELECT ic.estado FROM inventarios_detalle d
                                  JOIN inventarios_cabecera ic ON ic.id = d.id_inventario WHERE d.id = %s""",
                               (id_linea,))
                if cursor.fetchone()['estado'] != 'Abierto':
                    conn.rollback()
                    return jsonify({'ok': False, 'error': 'El inventario está cerrado'}), 400
        conn.commit()
        return jsonify({
            'ok': True,
            'stock_contado': cantidad,
            'diferencia': diferencia,
            'fecha': ahora.strftime('%d/%m/%Y %H:%M'),
            'usuario': usuario
        })
    except Exception as e:
        conn.rollback()
        return jsonify({'ok': False, 'error': error_interno('No se pudo guardar el conteo', e)}), 500
    finally:
        conn.close()


# ── Anular / cerrar ───────────────────────────────────────────────────────────

def _cambiar_estado(id_inventario, desde, hasta, campos, mensaje_ok, mensaje_no):
    """Anular o cerrar: solo desde `desde`, con el estado tomado en el mismo UPDATE."""
    tenant_id = get_tenant_filter()
    usuario = session.get('nombre', 'sistema')
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            extras = {f'fecha_{campos}': datetime.datetime.now(), f'usuario_{campos}': usuario}
            if tomar_estado(cursor, 'inventarios_cabecera', 'id', id_inventario, desde, hasta, tenant_id, **extras):
                conn.commit()
                flash(*mensaje_ok)
            else:
                conn.rollback()
                flash(mensaje_no, 'warning')
    except Exception as e:
        conn.rollback()
        flash(error_interno('No se pudo cambiar el estado del inventario', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('inventario.detalle', id_inventario=id_inventario))


@inventario_bp.route('/inventario/<int:id_inventario>/anular', methods=['POST'])
def anular(id_inventario):
    return _cambiar_estado(id_inventario, 'Abierto', 'Anulado', 'anulacion',
                           ('Inventario anulado.', 'warning'),
                           'Solo se pueden anular inventarios en estado Abierto.')


@inventario_bp.route('/inventario/<int:id_inventario>/cerrar', methods=['POST'])
def cerrar(id_inventario):
    return _cambiar_estado(id_inventario, 'Abierto', 'Cerrado', 'cierre',
                           ('Inventario cerrado: el conteo quedó congelado. Revisá las diferencias y, '
                            'si corresponde, ajustá el stock.', 'success'),
                           'El inventario no existe o ya está cerrado.')


# ── Ajustar stock con las diferencias de un inventario cerrado ────────────────

def _numero(valor):
    return f'{float(valor):g}'


def ajustar_lineas(conn, cursor, inventario, tenant_id, usuario, ahora):
    """Aplica al stock la diferencia de cada línea contada. Devuelve (ajustadas, omitidas).

    Una línea se ajusta solo si su posición sigue como estaba al crear el inventario
    (mismo stock total y sin OMC en curso): si el stock se movió después, el conteo
    ya no se puede comparar y la línea queda para un recuento. La condición va en el
    mismo UPDATE, así un movimiento simultáneo no se pisa. Cada línea guarda el
    resultado en `resultado_ajuste` y cada ajuste queda en el historial.
    """
    cursor.execute("""
        SELECT id, id_ubicacion, id_material, id_contenedor, lote, tipo_stock,
               stock_sistema, stock_contado
        FROM inventarios_detalle
        WHERE id_inventario = %s AND (%s IS NULL OR tenant_id = %s)
        ORDER BY id
    """, (inventario['id'], tenant_id, tenant_id))
    ajustadas = omitidas = 0
    for linea in cursor.fetchall():
        ajuste = None
        if linea['stock_contado'] is None:
            resultado = 'No contada: no se ajustó.'
        elif linea['stock_contado'] == linea['stock_sistema']:
            resultado = 'Sin diferencia.'
        else:
            diferencia = linea['stock_contado'] - linea['stock_sistema']
            cursor.execute("""
                UPDATE stockcontable
                SET StockTotal = StockTotal + %s, StockDisponible = StockDisponible + %s,
                    UltimoMovimiento = %s, UsuarioUltimoMov = %s
                WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s
                  AND StockTotal = %s AND StockEntrando = 0 AND StockSaliendo = 0
                  AND (%s IS NULL OR tenant_id = %s)
            """, (diferencia, diferencia, ahora, usuario, linea['id_ubicacion'], linea['id_material'],
                  linea['id_contenedor'], linea['stock_sistema'], tenant_id, tenant_id))
            if cursor.rowcount == 1:
                ajuste = diferencia
                ajustadas += 1
                resultado = f'Ajustada: {"+" if diferencia > 0 else ""}{_numero(diferencia)}.'
                if linea['stock_contado'] == 0:
                    cursor.execute("""
                        DELETE FROM stockcontable
                        WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s
                          AND StockTotal = 0 AND StockDisponible = 0 AND StockEntrando = 0 AND StockSaliendo = 0
                          AND (%s IS NULL OR tenant_id = %s)
                    """, (linea['id_ubicacion'], linea['id_material'], linea['id_contenedor'], tenant_id, tenant_id))
                registrar_movimiento(
                    conn, tenant_id=tenant_id, accion='AJUSTE_INVENTARIO', usuario=usuario,
                    modulo='inventario', id_ubicacion=linea['id_ubicacion'],
                    id_material=linea['id_material'], id_contenedor=linea['id_contenedor'],
                    lote=linea['lote'], tipo_stock=linea['tipo_stock'], cantidad=diferencia,
                    detalle=(f"Inventario {inventario['numero']}: sistema {_numero(linea['stock_sistema'])}, "
                             f"contado {_numero(linea['stock_contado'])}"))
            else:
                omitidas += 1
                cursor.execute("""
                    SELECT StockTotal, StockEntrando, StockSaliendo FROM stockcontable
                    WHERE Ubicacion = %s AND Material = %s AND IDContenedor = %s
                      AND (%s IS NULL OR tenant_id = %s)
                """, (linea['id_ubicacion'], linea['id_material'], linea['id_contenedor'], tenant_id, tenant_id))
                actual = cursor.fetchone()
                if actual and (actual['StockEntrando'] or actual['StockSaliendo']):
                    resultado = 'No se ajustó: el contenedor tiene una OMC en curso. Recontar.'
                else:
                    resultado = (f"No se ajustó: el stock cambió desde que se creó el inventario "
                                 f"(era {_numero(linea['stock_sistema'])}, ahora "
                                 f"{_numero(actual['StockTotal'] if actual else 0)}). Recontar.")
        cursor.execute("UPDATE inventarios_detalle SET ajuste = %s, resultado_ajuste = %s WHERE id = %s",
                       (ajuste, resultado, linea['id']))
    return ajustadas, omitidas


@inventario_bp.route('/inventario/<int:id_inventario>/ajustar', methods=['POST'])
def ajustar(id_inventario):
    if session.get('rol', '').upper() not in ROLES_CONFIRMAN:
        flash('Solo un administrador puede ajustar el stock.', 'danger')
        return redirect(url_for('inventario.detalle', id_inventario=id_inventario))
    if not password_del_usuario_ok(request.form.get('password_admin', '')):
        flash('Contraseña incorrecta.', 'danger')
        return redirect(url_for('inventario.detalle', id_inventario=id_inventario))

    tenant_id = get_tenant_filter()
    usuario = session.get('nombre', 'sistema')
    ahora = datetime.datetime.now()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, numero FROM inventarios_cabecera WHERE id = %s AND (%s IS NULL OR tenant_id = %s)",
                           (id_inventario, tenant_id, tenant_id))
            inventario = cursor.fetchone()
            # Cerrado -> Ajustado antes de tocar el stock: un doble envío no ajusta dos veces
            if not inventario or not tomar_estado(cursor, 'inventarios_cabecera', 'id', id_inventario, 'Cerrado',
                                                  'Ajustado', tenant_id, fecha_ajuste=ahora, usuario_ajuste=usuario):
                conn.rollback()
                flash('Solo se puede ajustar el stock de un inventario Cerrado que todavía no se ajustó.', 'warning')
                return redirect(url_for('inventario.detalle', id_inventario=id_inventario))
            ajustadas, omitidas = ajustar_lineas(conn, cursor, inventario, tenant_id, usuario, ahora)
        conn.commit()
        flash(f'Stock ajustado: {ajustadas} línea(s) con diferencia aplicada.', 'success')
        if omitidas:
            flash(f'{omitidas} línea(s) con diferencia no se ajustaron porque su stock cambió durante el inventario. '
                  'El motivo figura en la columna Resultado; hay que recontarlas.', 'warning')
    except Exception as e:
        conn.rollback()
        flash(error_interno('Error al ajustar el stock (sin cambios guardados)', e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('inventario.detalle', id_inventario=id_inventario))
