from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from modules.batch_utils import (
    DatoInvalido,
    export_csv,
    export_json,
    export_xlsx,
    parse_file,
    plantilla_csv,
    plantilla_json,
    plantilla_xlsx,
)
from modules.context import get_tenant_filter
from modules.db_config import get_db_connection
from modules.errores import error_archivo, error_interno, razon_fila
from modules.sql_dialect import is_duplicate_key_error

tipos_almacenamiento_bp = Blueprint('tipos_almacenamiento', __name__)

# Largo máximo de cada texto (el de su columna)
LARGOS = {'codigo': 20, 'nombre': 100, 'descripcion': 200}

# Tipos que se ofrecen para cargar de una vez en un tenant nuevo
SUGERIDOS = [
    ('RACK', 'Rack selectivo', 'Rack con acceso directo a cada posición', False),
    ('MEZZ', 'Mezzanine', 'Entrepiso elevado con posiciones de picking y almacenamiento', False),
    ('VLM', 'VLM', 'Almacenamiento vertical automatizado', True),
    ('CARR', 'Carrusel', 'Almacenamiento rotativo automatizado', True),
    ('PISO', 'Piso', 'Mercadería apoyada directamente en el piso', False),
    ('DRIVEIN', 'Drive-in', 'Rack compacto de acceso por un solo frente', False),
    ('ESTANT', 'Estantería', 'Estantería liviana de picking', False),
    ('BLOQUE', 'Bloque apilado', 'Apilado en bloques sin estructura', False),
]

_SI = ('1', 'on', 'true', 'si', 'sí', 'yes')


def _activo(valor, por_defecto=True):
    """Estado: True = Activo. Acepta 1/0 (lista Estado, archivos) y on (casillas)."""
    valor = str(valor if valor is not None else '').strip().lower()
    if not valor:
        return bool(por_defecto)
    return valor in _SI


def _validar(datos):
    """Código (en mayúsculas), nombre, descripción y automatizado, verificados."""
    codigo = str(datos.get('codigo') or '').strip().upper()
    nombre = str(datos.get('nombre') or '').strip()
    descripcion = str(datos.get('descripcion') or '').strip() or None
    if not codigo:
        raise DatoInvalido('Código: es obligatorio.')
    if not nombre:
        raise DatoInvalido('Nombre: es obligatorio.')
    if len(codigo) > LARGOS['codigo']:
        raise DatoInvalido(f'Código: admite hasta {LARGOS["codigo"]} caracteres.')
    if len(nombre) > LARGOS['nombre']:
        raise DatoInvalido(f'Nombre: admite hasta {LARGOS["nombre"]} caracteres.')
    if descripcion and len(descripcion) > LARGOS['descripcion']:
        raise DatoInvalido(f'Descripción: admite hasta {LARGOS["descripcion"]} caracteres.')
    return {
        'codigo': codigo,
        'nombre': nombre,
        'descripcion': descripcion,
        'automatizado': _activo(datos.get('automatizado'), por_defecto=False),
    }


def _codigo_en_uso(cursor, codigo, tenant_id, excluir_id=0):
    cursor.execute("""SELECT id FROM tipos_almacenamiento
                      WHERE codigo = %s AND id <> %s AND (%s IS NULL OR tenant_id = %s)""",
                   (codigo, excluir_id, tenant_id, tenant_id))
    return cursor.fetchone() is not None


@tipos_almacenamiento_bp.route('/tipos-almacenamiento')
def listar():
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT t.*,
                       (SELECT COUNT(*) FROM ubicaciones u
                         WHERE u.id_tipo_almacenamiento = t.id
                           AND (%s IS NULL OR u.tenant_id = %s)) AS total_ubicaciones
                FROM tipos_almacenamiento t
                WHERE (%s IS NULL OR t.tenant_id = %s)
                ORDER BY t.codigo
            """, (tenant_id, tenant_id, tenant_id, tenant_id))
            tipos = cursor.fetchall()
        return render_template('tipos_almacenamiento.html', tipos=tipos, largos=LARGOS)
    finally:
        conn.close()


@tipos_almacenamiento_bp.route('/tipos-almacenamiento/guardar', methods=['POST'])
def guardar():
    tenant_id = get_tenant_filter()
    d = request.form
    conn = get_db_connection()
    try:
        try:
            t_id = int((d.get('id') or '0').strip() or 0)
        except ValueError:
            raise DatoInvalido('Tipo de almacenamiento inválido.') from None
        datos = _validar(d)

        with conn.cursor() as cursor:
            anterior = None
            if t_id:
                cursor.execute("SELECT activo FROM tipos_almacenamiento WHERE id = %s AND (%s IS NULL OR tenant_id = %s)",
                               (t_id, tenant_id, tenant_id))
                anterior = cursor.fetchone()
                if not anterior:
                    raise DatoInvalido('El tipo de almacenamiento que se intenta modificar no existe.')
            if _codigo_en_uso(cursor, datos['codigo'], tenant_id, excluir_id=t_id):
                raise DatoInvalido(f'Ya existe un tipo de almacenamiento con el código "{datos["codigo"]}".')
            # Uno nuevo nace activo; al editar sin el dato se conserva el estado
            activo = _activo(d.get('activo'), por_defecto=bool(anterior['activo']) if anterior else True)

            aviso = ''
            if t_id:
                cursor.execute("""UPDATE tipos_almacenamiento
                                  SET codigo=%s, nombre=%s, descripcion=%s, automatizado=%s, activo=%s
                                  WHERE id=%s""",
                               (datos['codigo'], datos['nombre'], datos['descripcion'],
                                datos['automatizado'], activo, t_id))
                if anterior['activo'] and not activo:
                    cursor.execute("SELECT COUNT(*) AS n FROM ubicaciones WHERE id_tipo_almacenamiento = %s", (t_id,))
                    n = cursor.fetchone()['n']
                    if n:
                        aviso = ('El tipo quedó inactivo: no se ofrece para ubicaciones nuevas. Lo tiene '
                                 + ('1 ubicación, que lo conserva.' if n == 1 else f'{n} ubicaciones, que lo conservan.'))
            else:
                cursor.execute("""INSERT INTO tipos_almacenamiento
                                  (codigo, nombre, descripcion, automatizado, activo, tenant_id)
                                  VALUES (%s, %s, %s, %s, %s, %s)""",
                               (datos['codigo'], datos['nombre'], datos['descripcion'],
                                datos['automatizado'], activo, tenant_id))
            conn.commit()
            flash("Tipo de almacenamiento guardado correctamente.", "success")
            if aviso:
                flash(aviso, "warning")
    except DatoInvalido as e:
        conn.rollback()
        flash(str(e), "danger")
    except Exception as e:
        conn.rollback()
        if is_duplicate_key_error(e):
            flash("Ya existe un tipo de almacenamiento con ese código.", "danger")
        else:
            flash(error_interno("Error al guardar el tipo de almacenamiento", e), "danger")
    finally:
        conn.close()
    return redirect(url_for('tipos_almacenamiento.listar'))


@tipos_almacenamiento_bp.route('/tipos-almacenamiento/eliminar/<int:id>', methods=['POST'])
def eliminar(id):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT codigo FROM tipos_almacenamiento WHERE id = %s AND (%s IS NULL OR tenant_id = %s)",
                           (id, tenant_id, tenant_id))
            tipo = cursor.fetchone()
            if not tipo:
                flash("Tipo de almacenamiento no encontrado.", "warning")
                return redirect(url_for('tipos_almacenamiento.listar'))
            cursor.execute("SELECT COUNT(*) AS total FROM ubicaciones WHERE id_tipo_almacenamiento = %s", (id,))
            total = cursor.fetchone()['total']
            if total:
                flash(f'No se puede eliminar el tipo "{tipo["codigo"]}": tiene '
                      + ('1 ubicación asignada.' if total == 1 else f'{total} ubicaciones asignadas.')
                      + ' Se puede inactivar desde su edición.', "danger")
            else:
                cursor.execute("DELETE FROM tipos_almacenamiento WHERE id = %s", (id,))
                conn.commit()
                flash("Tipo de almacenamiento eliminado.", "success")
    except Exception as e:
        conn.rollback()
        flash(error_interno("No se pudo eliminar el tipo de almacenamiento", e), "danger")
    finally:
        conn.close()
    return redirect(url_for('tipos_almacenamiento.listar'))


@tipos_almacenamiento_bp.route('/tipos-almacenamiento/sugeridos', methods=['POST'])
def sugeridos():
    """Carga los tipos habituales en el tenant, sin pisar los códigos que ya existen."""
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    insertados, existentes = 0, 0
    try:
        with conn.cursor() as cursor:
            for codigo, nombre, descripcion, automatizado in SUGERIDOS:
                if _codigo_en_uso(cursor, codigo, tenant_id):
                    existentes += 1
                    continue
                cursor.execute("""INSERT INTO tipos_almacenamiento
                                  (codigo, nombre, descripcion, automatizado, activo, tenant_id)
                                  VALUES (%s, %s, %s, %s, 1, %s)""",
                               (codigo, nombre, descripcion, automatizado, tenant_id))
                insertados += 1
        conn.commit()
        if insertados:
            flash(f'Se cargaron {insertados} tipos de almacenamiento sugeridos'
                  + (f'; {existentes} ya existían.' if existentes else '.'), "success")
        else:
            flash('Ya estaban cargados todos los tipos sugeridos.', "info")
    except Exception as e:
        conn.rollback()
        flash(error_interno("No se pudieron cargar los tipos sugeridos", e), "danger")
    finally:
        conn.close()
    return redirect(url_for('tipos_almacenamiento.listar'))


# ── Batch ─────────────────────────────────────────────────────────────────────
_CAMPOS = ['codigo', 'nombre', 'descripcion', 'automatizado', 'activo']
_EJEMPLO = ['RACK', 'Rack selectivo', 'Rack con acceso directo a cada posición', '0', '1']


@tipos_almacenamiento_bp.route('/tipos-almacenamiento/importar', methods=['POST'])
def importar():
    tenant_id = get_tenant_filter()
    file = request.files.get('archivo')
    if not file or not file.filename:
        return jsonify({'error': 'No se proporcionó archivo'}), 400
    try:
        rows = parse_file(file, request.form.get('hoja'))
    except Exception as e:
        return jsonify({'error': error_archivo(e)}), 400

    insertados, omitidos, errores = 0, [], []
    conn = get_db_connection()
    try:
        for i, row in enumerate(rows, 1):
            codigo = str(row.get('codigo', '') or '').strip().upper()
            nombre = str(row.get('nombre', '') or '').strip()
            if not codigo or not nombre:
                errores.append({'fila': i, 'codigo': codigo or '(vacío)',
                                'razon': 'Código y Nombre son obligatorios'})
                continue
            try:
                datos = _validar(row)
                with conn.cursor() as cursor:
                    if _codigo_en_uso(cursor, codigo, tenant_id):
                        omitidos.append(codigo)
                        continue
                    cursor.execute("""INSERT INTO tipos_almacenamiento
                                      (codigo, nombre, descripcion, automatizado, activo, tenant_id)
                                      VALUES (%s, %s, %s, %s, %s, %s)""",
                                   (datos['codigo'], datos['nombre'], datos['descripcion'],
                                    datos['automatizado'], _activo(row.get('activo')), tenant_id))
                    insertados += 1
            except Exception as e:
                errores.append({'fila': i, 'codigo': codigo, 'razon': razon_fila(e)})
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({'error': error_interno('No se pudo importar el archivo', e)}), 500
    finally:
        conn.close()
    return jsonify({'insertados': insertados, 'omitidos': omitidos, 'errores': errores})


@tipos_almacenamiento_bp.route('/tipos-almacenamiento/exportar/<formato>')
def exportar(formato):
    tenant_id = get_tenant_filter()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("""SELECT codigo, nombre, descripcion, automatizado, activo
                              FROM tipos_almacenamiento
                              WHERE (%s IS NULL OR tenant_id = %s)
                              ORDER BY codigo""", (tenant_id, tenant_id))
            rows = cursor.fetchall()
    finally:
        conn.close()

    if formato == 'csv':
        return export_csv(rows, _CAMPOS, 'tipos_almacenamiento.csv')
    elif formato == 'json':
        return export_json(rows, _CAMPOS, 'tipos_almacenamiento.json')
    elif formato == 'xlsx':
        return export_xlsx(rows, _CAMPOS, 'tipos_almacenamiento.xlsx')
    return 'Formato no válido', 400


@tipos_almacenamiento_bp.route('/tipos-almacenamiento/plantilla/<formato>')
def plantilla(formato):
    if formato == 'csv':
        return plantilla_csv(_CAMPOS, _EJEMPLO, 'plantilla_tipos_almacenamiento.csv')
    elif formato == 'json':
        return plantilla_json(_CAMPOS, _EJEMPLO, 'plantilla_tipos_almacenamiento.json')
    elif formato == 'xlsx':
        return plantilla_xlsx(_CAMPOS, _EJEMPLO, 'plantilla_tipos_almacenamiento.xlsx')
    return 'Formato no válido', 400
