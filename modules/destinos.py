"""Destino de almacenamiento al cerrar una recepción: candidatas, filtros y sugerencia.

Para cada contenedor de la recepción se calcula lo que lleva (unidades, peso y volumen de lo
recibido, con las mismas cuentas que `modules/capacidad.py`) y se evalúan las ubicaciones de
almacenamiento activas que admiten entradas:

- `entra`: lo del contenedor cabe en todos los máximos definidos (0 = sin límite). Es la misma
  regla que `capacidad.verificar` aplica al crear la OMC, así que lo que se ofrece no se rechaza
  después (salvo que otra operación ocupe el lugar en el medio).
- `mismo_material`: la ubicación ya tiene stock de alguno de los materiales del contenedor.
- La zona "habitual" es la zona donde ya está el stock de esos materiales.

La sugerencia es la primera candidata con este orden de preferencia:
  0. ya tiene el material y entra (consolidar);
  1. vacía, en la zona habitual del material y entra;
  2. en la zona habitual y entra;
  3. vacía y entra;
  4. entra;
  5. no entra (solo se muestran si se apaga "solo con lugar").
y dentro de cada grupo, por orden de picking y código.
"""

from decimal import Decimal

from modules.capacidad import LITROS_POR_M3, _dec, ocupacion, porcentaje
from modules.recepciones import contenedor_item

LIMITE = 60
MEDIDAS = (('unidades', 'capacidad_maxima'), ('peso', 'peso_maximo'), ('volumen', 'volumen_maximo'))
MOTIVOS = {
    0: 'Ya tiene el material',
    1: 'Vacía, en la zona del material',
    2: 'En la zona del material',
    3: 'Vacía',
    4: 'Tiene lugar',
    5: 'No tiene lugar',
}


def carga_por_contenedor(cursor, recepcion, tenant_id):
    """{contenedor: {'materiales': {id: codigo}, 'unidades', 'peso' (kg), 'volumen' (m³)}} de lo recibido."""
    cursor.execute("""
        SELECT d.id_contenedor, d.id_material, m.codigo, d.cantidad_recibida AS cantidad,
               COALESCE(m.peso_bruto, 0) AS peso, COALESCE(m.volumen, 0) * COALESCE(um.conversion_a_base, 1) AS litros
        FROM recepciones_detalle d
        JOIN materiales m ON m.id = d.id_material
        LEFT JOIN unidades_medida um ON um.id_unidad = m.volumen_unidad_id
        WHERE d.id_recepcion = %s AND d.cantidad_recibida > 0 AND (%s IS NULL OR d.tenant_id = %s)
    """, (recepcion['id_recepcion'], tenant_id, tenant_id))
    carga = {}
    for f in cursor.fetchall():
        c = carga.setdefault(contenedor_item(f['id_contenedor'], recepcion),
                             {'materiales': {}, 'unidades': Decimal(0), 'peso': Decimal(0), 'volumen': Decimal(0)})
        cantidad = _dec(f['cantidad'])
        c['materiales'][f['id_material']] = f['codigo']
        c['unidades'] += cantidad
        c['peso'] += cantidad * _dec(f['peso'])
        c['volumen'] += cantidad * _dec(f['litros']) / LITROS_POR_M3
    return carga


def opciones_filtros(cursor, tenant_id):
    """Valores para los filtros del buscador: zonas, tipos de almacenamiento, pasillos y niveles en uso."""
    base = """FROM ubicaciones u JOIN tipoubicacion t ON u.tipoubicacion = t.id
              WHERE u.activo = 1 AND COALESCE(UPPER(TRIM(t.operacion)), '') NOT IN ('R', 'S')
                AND (%s IS NULL OR u.tenant_id = %s)"""
    p = (tenant_id, tenant_id)
    cursor.execute("""SELECT DISTINCT z.id, z.codigo, z.nombre FROM ubicaciones u
                      JOIN zonas z ON z.id = u.id_zona
                      JOIN tipoubicacion t ON u.tipoubicacion = t.id
                      WHERE u.activo = 1 AND COALESCE(UPPER(TRIM(t.operacion)), '') NOT IN ('R', 'S')
                        AND (%s IS NULL OR u.tenant_id = %s) ORDER BY z.codigo""", p)
    zonas = cursor.fetchall()
    cursor.execute("""SELECT DISTINCT ta.id, ta.nombre FROM ubicaciones u
                       JOIN tipos_almacenamiento ta ON ta.id = u.id_tipo_almacenamiento
                       JOIN tipoubicacion t ON u.tipoubicacion = t.id
                       WHERE u.activo = 1 AND COALESCE(UPPER(TRIM(t.operacion)), '') NOT IN ('R', 'S')
                         AND (%s IS NULL OR u.tenant_id = %s) ORDER BY ta.nombre""", p)
    tipos = cursor.fetchall()
    valores = {}
    for campo in ('pasillo', 'estante', 'nivel'):
        cursor.execute(f"""SELECT DISTINCT u.{campo} AS valor {base}
                           AND u.{campo} IS NOT NULL AND u.{campo} <> '' ORDER BY u.{campo}""", p)
        valores[campo] = [f['valor'] for f in cursor.fetchall()]
    return {'zonas': zonas, 'tipos_almacenamiento': tipos, **valores}


def _texto(valor):
    return str(valor or '').strip()


def candidatas(cursor, tenant_id, carga, id_ubicacion_recep, filtros=None):
    """Ubicaciones de almacenamiento evaluadas para la `carga` de un contenedor, ordenadas por preferencia.

    `filtros`: q (código o nombre), zona (id), tipo_almacenamiento (id), pasillo, estante, nivel,
    solo_con_lugar (por defecto True), mismo_material (solo las que ya tienen el material).
    Devuelve (lista, total): la lista recortada a LIMITE y el total que cumple los filtros.
    """
    filtros = filtros or {}
    condiciones, params = [], [id_ubicacion_recep or 0, tenant_id, tenant_id]
    q = _texto(filtros.get('q'))
    if q:
        like = '%' + q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        condiciones.append('(u.codigo LIKE %s OR u.descipcion LIKE %s)')
        params += [like, like]
    for campo, columna in (('zona', 'u.id_zona'), ('tipo_almacenamiento', 'u.id_tipo_almacenamiento'),
                           ('pasillo', 'u.pasillo'), ('estante', 'u.estante'), ('nivel', 'u.nivel')):
        valor = _texto(filtros.get(campo))
        if valor:
            condiciones.append(f'{columna} = %s')
            params.append(valor)
    extra = ''.join(' AND ' + c for c in condiciones)
    cursor.execute(f"""
        SELECT u.id, u.codigo, u.descipcion AS nombre, u.pasillo, u.estante, u.nivel, u.posicion, u.orden_picking,
               u.capacidad_maxima, u.peso_maximo, u.volumen_maximo, u.id_zona,
               COALESCE(z.codigo, u.zona) AS zona, ta.nombre AS tipo_almacenamiento
        FROM ubicaciones u
        JOIN tipoubicacion t ON u.tipoubicacion = t.id
        LEFT JOIN zonas z ON z.id = u.id_zona
        LEFT JOIN tipos_almacenamiento ta ON ta.id = u.id_tipo_almacenamiento
        WHERE u.activo = 1 AND COALESCE(u.disponible_entrada, 1) <> 0
          AND COALESCE(UPPER(TRIM(t.operacion)), '') NOT IN ('R', 'S') AND u.id <> %s
          AND (%s IS NULL OR u.tenant_id = %s){extra}
    """, params)
    ubicaciones = cursor.fetchall()
    if not ubicaciones:
        return [], 0

    ids_material = sorted((carga or {}).get('materiales', {}))
    con_material, zonas_material = {}, set()
    if ids_material:
        marcas = ', '.join(['%s'] * len(ids_material))
        cursor.execute(f"""
            SELECT sc.Ubicacion, sc.Material, u.id_zona
            FROM stockcontable sc JOIN ubicaciones u ON u.id = sc.Ubicacion
            WHERE sc.Material IN ({marcas}) AND (sc.StockTotal + sc.StockEntrando) > 0
              AND (%s IS NULL OR sc.tenant_id = %s)
        """, (*ids_material, tenant_id, tenant_id))
        for f in cursor.fetchall():
            con_material.setdefault(f['Ubicacion'], set()).add(carga['materiales'][f['Material']])
            if f['id_zona']:
                zonas_material.add(f['id_zona'])

    ocupadas = ocupacion(cursor, tenant_id)
    solo_con_lugar = filtros.get('solo_con_lugar', True) not in (False, '0', 0, 'false', '')
    solo_mismo = filtros.get('mismo_material') in (True, '1', 1, 'true')
    resultado = []
    for u in ubicaciones:
        actual = ocupadas.get(u['id'], {})
        entra = all(_dec(u[limite]) <= 0 or _dec(actual.get(medida)) + _dec((carga or {}).get(medida)) <= _dec(u[limite])
                    for medida, limite in MEDIDAS)
        materiales = sorted(con_material.get(u['id'], ()))
        if (solo_con_lugar and not entra) or (solo_mismo and not materiales):
            continue
        vacia = _dec(actual.get('unidades')) <= 0
        en_zona = bool(u['id_zona']) and u['id_zona'] in zonas_material
        if not entra:
            prioridad = 5
        elif materiales:
            prioridad = 0
        elif vacia and en_zona:
            prioridad = 1
        elif en_zona:
            prioridad = 2
        elif vacia:
            prioridad = 3
        else:
            prioridad = 4
        uso_despues = porcentaje(u, {m: _dec(actual.get(m)) + _dec((carga or {}).get(m)) for m, _ in MEDIDAS})
        resultado.append({
            'id': u['id'], 'codigo': u['codigo'], 'nombre': u['nombre'] or '',
            'zona': u['zona'] or '', 'tipo_almacenamiento': u['tipo_almacenamiento'] or '',
            'pasillo': u['pasillo'] or '', 'estante': u['estante'] or '', 'nivel': u['nivel'] or '',
            'posicion': u['posicion'] or '',
            'uso': porcentaje(u, actual), 'uso_despues': uso_despues, 'limitada': uso_despues is not None,
            'vacia': vacia, 'entra': entra, 'materiales': materiales,
            'prioridad': prioridad, 'motivo': MOTIVOS[prioridad],
            '_orden': (prioridad, u['orden_picking'] or 0, u['codigo']),
        })
    resultado.sort(key=lambda r: r['_orden'])
    for r in resultado:
        del r['_orden']
    return resultado[:LIMITE], len(resultado)


def sugerida(cursor, tenant_id, carga, id_ubicacion_recep):
    """La mejor candidata para la carga (sin filtros), o None si ninguna tiene lugar."""
    lista, _ = candidatas(cursor, tenant_id, carga, id_ubicacion_recep, {'solo_con_lugar': True})
    return lista[0] if lista else None


def resumen_carga(carga):
    """La carga en números simples para mostrarla (unidades, kg, m³)."""
    carga = carga or {}
    return {'unidades': float(carga.get('unidades', 0)), 'peso': float(carga.get('peso', 0)),
            'volumen': float(carga.get('volumen', 0)), 'materiales': sorted(carga.get('materiales', {}).values())}


def sumar_cargas(cargas):
    """Una sola carga con lo de varios contenedores (todos a la misma ubicación)."""
    total = {'materiales': {}, 'unidades': Decimal(0), 'peso': Decimal(0), 'volumen': Decimal(0)}
    for c in cargas:
        total['materiales'].update(c['materiales'])
        for medida in ('unidades', 'peso', 'volumen'):
            total[medida] += c[medida]
    return total
