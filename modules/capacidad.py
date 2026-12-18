"""Capacidad de las ubicaciones: unidades, peso y volumen.

Cada ubicación puede tener un máximo de unidades (`capacidad_maxima`), de peso en kg
(`peso_maximo`) y de volumen en m³ (`volumen_maximo`); 0 = sin límite. La ocupación es el
stock que está y el que está llegando (StockTotal + StockEntrando):

- peso: cantidad por `materiales.peso_bruto` (en kg);
- volumen: cantidad por `materiales.volumen`, pasado a litros con la unidad del material
  (`unidades_medida.conversion_a_base`, la base de VOLUMEN es el litro; sin unidad se toma
  en litros) y a m³ dividiendo por 1000.

Un material sin peso o sin volumen no suma en esa medida (la ocupación queda por debajo
de la real). Se controla al crear o modificar una OMC (`verificar`, llamada desde
`_crear_stock_entrando` en modules/omc.py): si el destino quedaría por encima de alguno
de sus máximos, la OMC no se crea.
"""

from decimal import Decimal

from modules.batch_utils import DatoInvalido

LITROS_POR_M3 = Decimal(1000)


class CapacidadExcedida(DatoInvalido):
    """El destino no tiene lugar para lo que se quiere mover."""


def _dec(valor):
    return Decimal(str(valor or 0))


def ocupacion(cursor, tenant_id, ids=None):
    """{id_ubicacion: {'unidades', 'peso', 'volumen'}} con la ocupación actual (peso en kg, volumen en m³)."""
    filtro, params = '', [tenant_id, tenant_id]
    if ids:
        filtro = f" AND sc.Ubicacion IN ({', '.join(['%s'] * len(ids))})"
        params.extend(ids)
    cursor.execute(f"""
        SELECT sc.Ubicacion AS id,
               SUM(sc.StockTotal + sc.StockEntrando) AS unidades,
               SUM((sc.StockTotal + sc.StockEntrando) * COALESCE(m.peso_bruto, 0)) AS peso,
               SUM((sc.StockTotal + sc.StockEntrando) * COALESCE(m.volumen, 0)
                   * COALESCE(um.conversion_a_base, 1)) AS litros
        FROM stockcontable sc
        JOIN materiales m ON m.id = sc.Material
        LEFT JOIN unidades_medida um ON um.id_unidad = m.volumen_unidad_id
        WHERE (%s IS NULL OR sc.tenant_id = %s){filtro}
        GROUP BY sc.Ubicacion
    """, params)
    return {f['id']: {'unidades': _dec(f['unidades']), 'peso': _dec(f['peso']),
                      'volumen': _dec(f['litros']) / LITROS_POR_M3}
            for f in cursor.fetchall()}


def porcentaje(ubicacion, ocupada):
    """Mayor porcentaje de uso entre los máximos definidos, o None si la ubicación no tiene límites."""
    ocupada = ocupada or {}
    usos = []
    for medida, limite in (('unidades', ubicacion.get('capacidad_maxima')), ('peso', ubicacion.get('peso_maximo')),
                           ('volumen', ubicacion.get('volumen_maximo'))):
        if _dec(limite) > 0:
            usos.append(_dec(ocupada.get(medida)) * 100 / _dec(limite))
    return round(max(usos)) if usos else None


def _formato(valor, decimales):
    texto = f'{valor:,.{decimales}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return texto.rstrip('0').rstrip(',') if ',' in texto else texto


def verificar(cursor, id_destino, entrante, tenant_id):
    """Lanza CapacidadExcedida si el destino no admite `entrante` ([{Material, cantidad}]) además de lo que ya tiene."""
    cursor.execute("SELECT codigo, capacidad_maxima, peso_maximo, volumen_maximo FROM ubicaciones WHERE id = %s",
                   (id_destino,))
    ubicacion = cursor.fetchone()
    if not ubicacion or not any(_dec(ubicacion[c]) > 0 for c in ('capacidad_maxima', 'peso_maximo', 'volumen_maximo')):
        return
    ids = sorted({e['Material'] for e in entrante})
    cursor.execute(f"""
        SELECT m.id, COALESCE(m.peso_bruto, 0) AS peso, COALESCE(m.volumen, 0) * COALESCE(um.conversion_a_base, 1) AS litros
        FROM materiales m LEFT JOIN unidades_medida um ON um.id_unidad = m.volumen_unidad_id
        WHERE m.id IN ({', '.join(['%s'] * len(ids))})
    """, ids)
    por_material = {f['id']: f for f in cursor.fetchall()}
    suma = {'unidades': Decimal(0), 'peso': Decimal(0), 'volumen': Decimal(0)}
    for e in entrante:
        cantidad = _dec(e['cantidad'])
        m = por_material.get(e['Material'], {})
        suma['unidades'] += cantidad
        suma['peso'] += cantidad * _dec(m.get('peso'))
        suma['volumen'] += cantidad * _dec(m.get('litros')) / LITROS_POR_M3
    actual = ocupacion(cursor, tenant_id, [id_destino]).get(id_destino, {})
    for medida, campo, unidad, decimales in (('unidades', 'capacidad_maxima', 'unidades', 0),
                                             ('peso', 'peso_maximo', 'kg', 1), ('volumen', 'volumen_maximo', 'm³', 4)):
        limite = _dec(ubicacion[campo])
        total = _dec(actual.get(medida)) + suma[medida]
        if limite > 0 and suma[medida] > 0 and total > limite:
            raise CapacidadExcedida(
                f"La ubicación {ubicacion['codigo']} no tiene lugar: quedaría con {_formato(total, decimales)} {unidad} "
                f"y admite {_formato(limite, decimales)} {unidad}.")
