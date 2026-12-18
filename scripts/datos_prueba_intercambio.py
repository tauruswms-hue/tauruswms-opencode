"""Datos de prueba de Intercambio, con foco en el aislamiento entre empresas (tenants).

Crea tres empresas de prueba en taurus_admin (QAINT_A y QAINT_B activas, QAINT_X
inactiva), un usuario ADMIN por empresa, los datos del WMS que Intercambio no carga
(tipo de ubicación de recepción, ubicaciones, proveedor, materiales asignados al
proveedor) y una serie de registros en las tablas de intercambio. A propósito
las dos empresas activas usan los MISMOS códigos (materiales, rutas, clientes,
proveedor, número de pedido, remito): cada una tiene que quedar con lo suyo.

Uso (desde la raíz del proyecto, con conexiones.json apuntando a QA o desarrollo):

    python scripts/datos_prueba_intercambio.py cargar [--password CLAVE]
    python scripts/datos_prueba_intercambio.py verificar --etapa 1|2|3
    python scripts/datos_prueba_intercambio.py limpiar

Etapas (después de "cargar"):
  1. Entrar al WMS como qaint_b y tocar "Procesar Pendientes" en Intercambio.
     Solo se aplican los registros de QAINT_B; el resto sigue pendiente.
  2. Entrar como qaint_a y procesar. Se aplican los de QAINT_A; los que apuntan
     a datos que solo existen en QAINT_B tienen que quedar en error.
  3. Correr "python procesar_intercambio.py" (todas las empresas). Los registros
     de la empresa inactiva y de una empresa inexistente tienen que quedar en error.
Después de cada etapa, "verificar --etapa N" compara contra lo esperado.

No corre con APP_ENV=production. "limpiar" borra solo las empresas QAINT_*.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

from modules.db_config import (
    _get_admin_connection,
    get_db_connection,
    get_intercambio_connection,
)
from modules.schema_generator import WMS_TABLES

TENANTS = {
    'A': {'codigo': 'QAINT_A', 'nombre': 'QA Intercambio A', 'activo': 1, 'usuario': 'qaint_a'},
    'B': {'codigo': 'QAINT_B', 'nombre': 'QA Intercambio B', 'activo': 1, 'usuario': 'qaint_b'},
    'X': {'codigo': 'QAINT_X', 'nombre': 'QA Intercambio X (inactiva)', 'activo': 0, 'usuario': 'qaint_x'},
}
TENANT_INEXISTENTE = 'QAINT_NOEXISTE'
PASSWORD_DEFECTO = 'QaInt@2026!'

# Etapa en la que se procesa cada empresa (ver docstring).
ETAPA_DE = {'B': 1, 'A': 2, 'X': 3, 'N': 3}


def _codigo(t):
    return TENANT_INEXISTENTE if t == 'N' else TENANTS[t]['codigo']


def _items(*items):
    return json.dumps(list(items))


# Cada caso: id del chequeo, tabla, empresa, datos y resultado final esperado
# ('procesado' o 'error' + texto que tiene que aparecer en error_mensaje).
CASOS = [
    # --- Empresa B (etapa 1): crea los datos "solo de B" y los mismos códigos que A
    ('T-01', 'intercambio_rutas', 'B', {'nombre_ruta': 'QA-RUTA-NORTE', 'descripcion': 'Ruta norte de B'}, 'procesado', None),
    ('T-02', 'intercambio_rutas', 'B', {'nombre_ruta': 'QA-RUTA-SOLO-B', 'descripcion': 'Solo existe en B'}, 'procesado', None),
    ('T-03', 'intercambio_transportes', 'B', {'codigo': 'QA-TRA-01', 'razonsocial': 'Transporte de B'}, 'procesado', None),
    ('T-04', 'intercambio_clientes', 'B', {'codigo': 'QA-CLI-01', 'razonsocial': 'Cliente de B',
                                           'ruta_nombre': 'QA-RUTA-NORTE'}, 'procesado', None),
    ('T-05', 'intercambio_clientes', 'B', {'codigo': 'QA-CLI-SOLO-B', 'razonsocial': 'Cliente solo de B'}, 'procesado', None),
    ('T-06', 'intercambio_materiales', 'B', {'codigo': 'QA-MAT-001', 'nombre': 'Tornillo de B'}, 'procesado', None),
    ('T-07', 'intercambio_materiales', 'B', {'codigo': 'QA-MAT-SOLO-B', 'nombre': 'Material solo de B'}, 'procesado', None),
    ('T-08', 'intercambio_recepciones', 'B', {'proveedor_codigo': 'QA-PROV-01', 'referencia_externa': 'QA-REM-0001',
                                              'items_json': _items({'material_codigo': 'QA-MAT-REC', 'cantidad': 7})},
     'procesado', None),
    ('T-09', 'intercambio_pedidos', 'B', {'nro_pedido': 'QA-PED-1', 'cliente_codigo': 'QA-CLI-01',
                                          'items_json': _items({'material_codigo': 'QA-MAT-001', 'cantidad': 3})},
     'procesado', None),

    # --- Empresa A (etapa 2): mismos códigos que B y referencias cruzadas
    ('T-10', 'intercambio_rutas', 'A', {'nombre_ruta': 'QA-RUTA-NORTE', 'descripcion': 'Ruta norte de A'}, 'procesado', None),
    ('T-11', 'intercambio_transportes', 'A', {'codigo': 'QA-TRA-01', 'razonsocial': 'Transporte de A',
                                              'cuit': '30-71234567-1'}, 'procesado', None),
    ('T-12', 'intercambio_transportes', 'A', {'codigo': 'QA-TRA-CUIT', 'razonsocial': 'CUIT inválido',
                                              'cuit': '123'}, 'error', 'CUIT'),
    ('T-13', 'intercambio_transporte_rutas', 'A', {'transporte_codigo': 'QA-TRA-01', 'ruta_nombre': 'QA-RUTA-NORTE'},
     'procesado', None),
    ('T-14', 'intercambio_transporte_rutas', 'A', {'transporte_codigo': 'QA-TRA-01', 'ruta_nombre': 'QA-RUTA-SOLO-B'},
     'error', 'QA-RUTA-SOLO-B'),
    ('T-15', 'intercambio_clientes', 'A', {'codigo': 'QA-CLI-01', 'razonsocial': 'Cliente de A',
                                           'ruta_nombre': 'QA-RUTA-NORTE', 'transporte_codigo': 'QA-TRA-01'},
     'procesado', None),
    ('T-16', 'intercambio_clientes', 'A', {'codigo': 'QA-CLI-RUTA-B', 'razonsocial': 'Ruta de otra empresa',
                                           'ruta_nombre': 'QA-RUTA-SOLO-B'}, 'error', 'QA-RUTA-SOLO-B'),
    ('T-17', 'intercambio_materiales', 'A', {'codigo': 'QA-MAT-001', 'nombre': 'Tornillo de A'}, 'procesado', None),
    ('T-18', 'intercambio_materiales', 'A', {'codigo': 'QA-MAT-001', 'nombre': 'Tornillo de A (modificado)',
                                             'accion': 'modificacion'}, 'procesado', None),
    ('T-19', 'intercambio_materiales', 'A', {'codigo': '', 'nombre': 'Sin código'}, 'error', 'codigo'),
    ('T-20', 'intercambio_recepciones', 'A', {'proveedor_codigo': 'QA-PROV-01', 'referencia_externa': 'QA-REM-0001',
                                              'items_json': _items({'material_codigo': 'QA-MAT-REC', 'cantidad': 10})},
     'procesado', None),
    ('T-21', 'intercambio_recepciones', 'A', {'proveedor_codigo': 'QA-PROV-01', 'referencia_externa': 'QA-REM-0002',
                                              'items_json': _items({'material_codigo': 'QA-MAT-SOLO-B', 'cantidad': 1})},
     'error', 'QA-MAT-SOLO-B'),
    ('T-22', 'intercambio_recepciones', 'A', {'proveedor_codigo': 'QA-PROV-01', 'referencia_externa': 'QA-REM-0003',
                                              'items_json': _items({'material_codigo': 'QA-MAT-REC', 'cantidad': 2})},
     'procesado', None),
    ('T-23', 'intercambio_recepciones', 'A', {'proveedor_codigo': 'QA-PROV-01', 'referencia_externa': 'QA-REM-0003',
                                              'accion': 'baja'}, 'procesado', None),
    ('T-24', 'intercambio_pedidos', 'A', {'nro_pedido': 'QA-PED-1', 'cliente_codigo': 'QA-CLI-01',
                                          'items_json': _items({'material_codigo': 'QA-MAT-001', 'cantidad': 5})},
     'procesado', None),
    ('T-25', 'intercambio_pedidos', 'A', {'nro_pedido': 'QA-PED-2', 'cliente_codigo': 'QA-CLI-SOLO-B',
                                          'items_json': _items({'material_codigo': 'QA-MAT-001', 'cantidad': 1})},
     'error', 'QA-CLI-SOLO-B'),
    ('T-26', 'intercambio_pedidos', 'A', {'nro_pedido': 'QA-PED-3', 'cliente_codigo': 'QA-CLI-01',
                                          'items_json': _items({'material_codigo': 'QA-MAT-SOLO-B', 'cantidad': 1})},
     'error', 'QA-MAT-SOLO-B'),
    ('T-27', 'intercambio_pedidos', 'A', {'nro_pedido': 'QA-PED-4', 'cliente_codigo': 'QA-CLI-01',
                                          'items_json': _items({'material_codigo': 'QA-MAT-001', 'cantidad': -5})},
     'error', 'cantidad'),

    # --- Empresa inactiva e inexistente (etapa 3: proceso general)
    ('T-28', 'intercambio_rutas', 'X', {'nombre_ruta': 'QA-RUTA-X', 'descripcion': 'Empresa inactiva'}, 'error', 'inactiv'),
    ('T-29', 'intercambio_rutas', 'N', {'nombre_ruta': 'QA-RUTA-N', 'descripcion': 'Empresa inexistente'},
     'error', 'no encontrado'),
]

DEFECTOS = {
    'intercambio_materiales': {'trazabilidad': 'ninguna', 'metodo_picking': 'fifo', 'activo': 1},
    'intercambio_transportes': {'activo': 1},
    'intercambio_clientes': {'activo': 1},
    'intercambio_pedidos': {'fecha_pedido': '2026-12-17', 'estado_pedido': 'Pendiente'},
    'intercambio_recepciones': {'ubicacion_recep_codigo': 'QA-RECEP', 'ubicacion_destino_codigo': 'QA-DEPO'},
}


def _no_produccion():
    load_dotenv('.env')
    if (os.getenv('APP_ENV') or '').lower() == 'production':
        sys.exit('No se cargan datos de prueba con APP_ENV=production.')


def _tenant_ids(cur_admin):
    cur_admin.execute("SELECT id, codigo FROM tenants WHERE codigo IN (%s, %s, %s)",
                      tuple(t['codigo'] for t in TENANTS.values()))
    por_codigo = {f['codigo']: f['id'] for f in cur_admin.fetchall()}
    return {k: por_codigo.get(t['codigo']) for k, t in TENANTS.items()}


def cargar(password):
    admin = _get_admin_connection()
    ca = admin.cursor()
    ids = _tenant_ids(ca)
    if any(ids.values()):
        sys.exit('Ya hay datos QAINT_*: correr primero "limpiar".')
    for k, t in TENANTS.items():
        ca.execute("INSERT INTO tenants (codigo, nombre, activo) VALUES (%s, %s, 1)", (t['codigo'], t['nombre']))
        ids[k] = ca.lastrowid
        ca.execute("INSERT INTO usuarios (username, password_hash, nombre, rol, tenant_id, activo) "
                   "VALUES (%s, %s, %s, 'ADMIN', %s, 1)",
                   (t['usuario'], generate_password_hash(password), 'Usuario ' + t['nombre'], ids[k]))
    admin.commit()

    # Datos del WMS que Intercambio no carga, iguales en las dos empresas activas.
    wms = get_db_connection()
    cw = wms.cursor()
    for k in ('A', 'B'):
        tid = ids[k]
        cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('QA Recepción', 'R', %s)", (tid,))
        tipo_r = cw.lastrowid
        cw.execute("INSERT INTO tipoubicacion (descripcion, operacion, tenant_id) VALUES ('QA Depósito', '', %s)", (tid,))
        tipo_d = cw.lastrowid
        for codigo, tipo in (('QA-RECEP', tipo_r), ('QA-DEPO', tipo_d)):
            cw.execute("INSERT INTO ubicaciones (codigo, nombre, tipoubicacion, activo, tenant_id) "
                       "VALUES (%s, %s, %s, 1, %s)", (codigo, codigo, tipo, tid))
        cw.execute("INSERT INTO proveedores (codigo, razonsocial, activo, tenant_id) VALUES ('QA-PROV-01', %s, 1, %s)",
                   ('Proveedor de ' + k, tid))
        id_prov = cw.lastrowid
        cw.execute("INSERT INTO materiales (codigo, nombre, trazabilidad, metodo_picking, activo, tenant_id) "
                   "VALUES ('QA-MAT-REC', %s, 'ninguna', 'fifo', 1, %s)", ('Material de recepción ' + k, tid))
        cw.execute("INSERT INTO material_proveedor (id_material, id_proveedor, codigo_referencia_prov, es_habitual, "
                   "tenant_id) VALUES (%s, %s, 'QA-REF', 1, %s)", (cw.lastrowid, id_prov, tid))
    wms.commit()
    wms.close()

    # La empresa X se desactiva después de cargarle datos: así quedan registros "huérfanos".
    ca.execute("UPDATE tenants SET activo = 0 WHERE id = %s", (ids['X'],))
    admin.commit()
    admin.close()

    inter = get_intercambio_connection()
    ci = inter.cursor()
    for caso, tabla, t, datos, _esperado, _texto in CASOS:
        fila = {'tenant_codigo': _codigo(t), 'accion': 'alta'}
        fila.update(DEFECTOS.get(tabla, {}))
        fila.update(datos)
        if tabla == 'intercambio_materiales':
            fila.setdefault('descripcion', caso)
        elif tabla in ('intercambio_transporte_rutas', 'intercambio_pedidos', 'intercambio_recepciones'):
            fila['observaciones'] = caso
        columnas = ', '.join(fila)
        marcas = ', '.join(['%s'] * len(fila))
        ci.execute(f"INSERT INTO {tabla} ({columnas}) VALUES ({marcas})", tuple(fila.values()))
    inter.commit()
    inter.close()
    print(f'Cargadas 3 empresas, 3 usuarios (clave: {password}) y {len(CASOS)} registros de intercambio.')
    print('Siguiente paso: etapa 1 (entrar como qaint_b y procesar).')


def _registro(ci, tabla, t, datos):
    """Último registro de intercambio del caso (busca por la clave del módulo)."""
    clave = {'intercambio_rutas': 'nombre_ruta', 'intercambio_pedidos': 'nro_pedido',
             'intercambio_recepciones': 'referencia_externa'}.get(tabla, 'codigo')
    if tabla == 'intercambio_transporte_rutas':
        ci.execute(f"SELECT * FROM {tabla} WHERE tenant_codigo = %s AND transporte_codigo = %s AND ruta_nombre = %s",
                   (_codigo(t), datos['transporte_codigo'], datos['ruta_nombre']))
        return ci.fetchall()
    ci.execute(f"SELECT * FROM {tabla} WHERE tenant_codigo = %s AND {clave} = %s ORDER BY id",
               (_codigo(t), datos[clave]))
    return ci.fetchall()


def verificar(etapa):
    admin = _get_admin_connection()
    ids = _tenant_ids(admin.cursor())
    admin.close()
    if not all(ids.values()):
        sys.exit('No están las empresas QAINT_*: correr primero "cargar".')
    inter = get_intercambio_connection()
    ci = inter.cursor()
    fallas = 0
    print(f'Etapa {etapa}')
    for caso, tabla, t, datos, esperado, texto in CASOS:
        filas = _registro(ci, tabla, t, datos)
        # Varios casos comparten clave (alta + modificación/baja): cada uno lleva su marca
        # en observaciones o descripcion.
        if len(filas) > 1:
            filas = [f for f in filas if caso in (f.get('observaciones') or '', f.get('descripcion') or '')]
        fila = filas[0] if filas else None
        debe = esperado if ETAPA_DE[t] <= etapa else 'pendiente'
        estado = fila['estado'] if fila else '(no está)'
        ok = estado == debe and (debe != 'error' or not texto or texto.lower() in (fila['error_mensaje'] or '').lower())
        fallas += not ok
        detalle = f" | {fila['error_mensaje'][:110]}" if fila and fila.get('error_mensaje') else ''
        print(f"  {'OK   ' if ok else 'FALLA'} {caso} {tabla[12:]:<18} {_codigo(t):<14} "
              f"esperado {debe:<10} quedó {estado}{detalle}")
    inter.close()

    if etapa >= 2:
        fallas += _verificar_wms(ids)
    print(f'\n{"Todo OK" if not fallas else f"{fallas} chequeo(s) con FALLA"}')
    sys.exit(1 if fallas else 0)


def _verificar_wms(ids):
    """Lo aplicado quedó en la empresa correcta y sin pisar a la otra."""
    wms = get_db_connection()
    cw = wms.cursor()
    fallas = 0

    def chequeo(nombre, condicion, detalle=''):
        nonlocal fallas
        fallas += not condicion
        print(f"  {'OK   ' if condicion else 'FALLA'} {nombre}{(' | ' + detalle) if detalle else ''}")

    print('Datos del WMS')
    cw.execute("SELECT tenant_id, nombre FROM materiales WHERE codigo = 'QA-MAT-001' AND tenant_id IN (%s, %s)",
               (ids['A'], ids['B']))
    nombres = {f['tenant_id']: f['nombre'] for f in cw.fetchall()}
    chequeo('W-01 QA-MAT-001 existe en A y en B por separado', len(nombres) == 2, str(nombres))
    chequeo('W-02 la modificación de A no tocó el material de B',
            nombres.get(ids['A']) == 'Tornillo de A (modificado)' and nombres.get(ids['B']) == 'Tornillo de B')
    cw.execute("""SELECT p.tenant_id, c.tenant_id AS tenant_cliente, c.razonsocial
                  FROM pedidos_cabecera p JOIN clientes c ON c.id_cliente = p.id_cliente
                  WHERE p.nro_pedido = 'QA-PED-1' AND p.tenant_id IN (%s, %s)""", (ids['A'], ids['B']))
    pedidos = cw.fetchall()
    chequeo('W-03 QA-PED-1 existe en A y en B, cada uno con el cliente de su empresa',
            len(pedidos) == 2 and all(p['tenant_id'] == p['tenant_cliente'] for p in pedidos),
            ', '.join(p['razonsocial'] for p in pedidos))
    cw.execute("""SELECT r.tenant_id, r.estado, p.tenant_id AS tenant_prov, r.referencia_externa
                  FROM recepciones_cabecera r JOIN proveedores p ON p.id = r.id_proveedor
                  WHERE r.tenant_id IN (%s, %s) AND r.referencia_externa LIKE 'QA-REM-%%'""", (ids['A'], ids['B']))
    recs = cw.fetchall()
    rem1 = [r for r in recs if r['referencia_externa'] == 'QA-REM-0001']
    chequeo('W-04 QA-REM-0001 genera una recepción por empresa, con su proveedor',
            len(rem1) == 2 and all(r['tenant_id'] == r['tenant_prov'] for r in rem1))
    rem3 = [r['estado'] for r in recs if r['referencia_externa'] == 'QA-REM-0003']
    chequeo('W-05 QA-REM-0003 (alta + baja) quedó Anulada', rem3 == ['Anulada'], str(rem3))
    cw.execute("""SELECT c.tenant_id, r.tenant_id AS tenant_ruta FROM clientes c
                  LEFT JOIN rutas r ON r.id_ruta = c.id_ruta
                  WHERE c.codigo = 'QA-CLI-01' AND c.tenant_id IN (%s, %s)""", (ids['A'], ids['B']))
    clientes = cw.fetchall()
    chequeo('W-06 la ruta de QA-CLI-01 es la de su propia empresa',
            len(clientes) == 2 and all(c['tenant_id'] == c['tenant_ruta'] for c in clientes))
    cw.execute("SELECT COUNT(*) AS n FROM rutas WHERE nombre_ruta = 'QA-RUTA-X'")
    chequeo('W-07 la empresa inactiva no recibió datos (QA-RUTA-X)', cw.fetchone()['n'] == 0)
    wms.close()
    return fallas


def limpiar():
    admin = _get_admin_connection()
    ca = admin.cursor()
    ids = [i for i in _tenant_ids(ca).values() if i]
    wms = get_db_connection()
    cw = wms.cursor()
    if ids:
        marcas = ', '.join(['%s'] * len(ids))
        tablas = [t['name'] for t in WMS_TABLES if any(c['name'] == 'tenant_id' for c in t['columns'])]
        # Las tablas hijas van después de sus padres en WMS_TABLES: se borra al revés.
        for tabla in reversed(tablas):
            cw.execute(f"DELETE FROM {tabla} WHERE tenant_id IN ({marcas})", ids)
        wms.commit()
        ca.execute(f"DELETE FROM usuarios WHERE tenant_id IN ({marcas})", ids)
        ca.execute(f"DELETE FROM tenants WHERE id IN ({marcas})", ids)
        admin.commit()
    # Lo que la empresa inexistente o inactiva pudo haber creado sin tenant válido.
    cw.execute("DELETE FROM rutas WHERE nombre_ruta IN ('QA-RUTA-X', 'QA-RUTA-N')")
    wms.commit()
    wms.close()
    admin.close()
    inter = get_intercambio_connection()
    ci = inter.cursor()
    codigos = [t['codigo'] for t in TENANTS.values()] + [TENANT_INEXISTENTE]
    for tabla in sorted({c[1] for c in CASOS} | {'intercambio_log'}):
        ci.execute(f"DELETE FROM {tabla} WHERE tenant_codigo IN (%s, %s, %s, %s)", codigos)
    inter.commit()
    inter.close()
    print('Datos QAINT_* borrados (también su historial de ejecuciones).')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = parser.add_subparsers(dest='accion', required=True)
    p = sub.add_parser('cargar')
    p.add_argument('--password', default=PASSWORD_DEFECTO)
    p = sub.add_parser('verificar')
    p.add_argument('--etapa', type=int, choices=(1, 2, 3), required=True)
    sub.add_parser('limpiar')
    args = parser.parse_args()
    _no_produccion()
    if args.accion == 'cargar':
        cargar(args.password)
    elif args.accion == 'verificar':
        verificar(args.etapa)
    else:
        limpiar()


if __name__ == '__main__':
    main()
