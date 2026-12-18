"""Listados de maestros paginados y filtrados en el servidor (materiales, clientes, ubicaciones).

La pantalla trae solo una página (por defecto 50 filas) con la búsqueda, los filtros y el
orden en la URL (`?q=&pagina=&por_pagina=&orden=&dir=` más los filtros propios), así el
peso de la página no crece con el maestro. Cada módulo arma su FROM/WHERE y llama a
`paginar()`; la plantilla usa las macros de `partials/_paginado.html`.
"""

import math
from urllib.parse import urlsplit

from flask import redirect, request, url_for

from modules.sql_dialect import limit_sql

POR_PAGINA = (25, 50, 100, 200)
POR_PAGINA_DEFAULT = 50
# Parámetros que maneja la paginación (los demás de la URL se conservan al cambiar de página)
PROPIOS = ('pagina', 'por_pagina', 'orden', 'dir')


def _entero(valor, por_defecto):
    try:
        return int(str(valor).strip())
    except (TypeError, ValueError):
        return por_defecto


class Pagina:
    """Estado del listado: lo que se pidió en la URL y, tras `paginar()`, el total y las filas."""

    def __init__(self, args, ordenes, orden_default, dir_default='asc'):
        self.args = args
        self.q = (args.get('q') or '').strip()[:100]
        self.por_pagina = _entero(args.get('por_pagina'), POR_PAGINA_DEFAULT)
        if self.por_pagina not in POR_PAGINA:
            self.por_pagina = POR_PAGINA_DEFAULT
        self.pagina = max(_entero(args.get('pagina'), 1), 1)
        self.ordenes = ordenes
        self.orden = args.get('orden') if args.get('orden') in ordenes else orden_default
        if args.get('dir'):
            self.dir = 'desc' if str(args.get('dir')).lower() == 'desc' else 'asc'
        else:   # sin sentido elegido: el del orden por defecto (p. ej. los más nuevos primero)
            self.dir = dir_default if self.orden == orden_default else 'asc'
        self.orden_default = orden_default
        self.total = 0
        self.filas = []

    # ── SQL ──────────────────────────────────────────────────────────────
    def order_by(self):
        """ORDER BY de la columna elegida; `ordenes[clave]` es una lista de expresiones SQL."""
        expresiones = self.ordenes[self.orden]
        sentido = 'DESC' if self.dir == 'desc' else 'ASC'
        return ', '.join(f'{e} {sentido}' for e in expresiones)

    @property
    def paginas(self):
        return max(math.ceil(self.total / self.por_pagina), 1)

    @property
    def desde(self):
        return 0 if not self.total else (self.pagina - 1) * self.por_pagina + 1

    @property
    def hasta(self):
        return min(self.pagina * self.por_pagina, self.total)

    # ── URL ──────────────────────────────────────────────────────────────
    def url(self, **cambios):
        """La URL del listado con los mismos parámetros salvo `cambios` (None quita el parámetro)."""
        params = self.args.to_dict(flat=False)
        for clave, valor in cambios.items():
            if valor is None or valor == '':
                params.pop(clave, None)
            else:
                params[clave] = valor
        return url_for(request.endpoint, **params)

    def url_orden(self, clave):
        """Ordenar por `clave`: la primera vez ascendente; si ya lo está, invierte el sentido."""
        sentido = 'desc' if self.orden == clave and self.dir == 'asc' else 'asc'
        return self.url(orden=clave, dir=sentido, pagina=None)

    def numeros(self):
        """Páginas a mostrar en la barra: la primera, la última y dos a cada lado de la actual."""
        visibles = sorted({1, self.paginas, *range(self.pagina - 2, self.pagina + 3)})
        resultado, previa = [], 0
        for n in visibles:
            if 1 <= n <= self.paginas:
                if n - previa > 1:
                    resultado.append(None)          # salto: "…"
                resultado.append(n)
                previa = n
        return resultado

    def ocultos(self, excluir=()):
        """(nombre, valor) de los parámetros a conservar en un formulario GET de filtros."""
        excluir = set(excluir) | {'pagina'}
        return [(k, v) for k, valores in self.args.to_dict(flat=False).items() if k not in excluir for v in valores]


def condicion_texto(q, columnas):
    """WHERE de la búsqueda: cada palabra de `q` tiene que aparecer en alguna de las `columnas`."""
    sql, params = [], []
    for palabra in q.split()[:6]:
        patron = '%' + palabra.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        sql.append('(' + ' OR '.join(f'{c} LIKE %s' for c in columnas) + ')')
        params.extend([patron] * len(columnas))
    return (' AND ' + ' AND '.join(sql)) if sql else '', params


def condicion_estado(valor, columna):
    """Filtro Activos / Inactivos (vacío = todos)."""
    if valor == 'activos':
        return f' AND {columna} = 1'
    if valor == 'inactivos':
        return f' AND ({columna} = 0 OR {columna} IS NULL)'
    return ''


def ids_elegidos(args, nombre):
    """Ids de un filtro de selección múltiple (`?tipo=1&tipo=4`); los inválidos se descartan."""
    ids = []
    for valor in args.getlist(nombre):
        numero = _entero(valor, None)
        if numero is not None and numero not in ids:
            ids.append(numero)
    return ids


def paginar(cursor, pag, select, desde_where, params):
    """Cuenta y trae la página pedida. `desde_where` es el FROM ... WHERE ... sin ORDER BY.

    Si la página pedida quedó fuera de rango (se filtró o se borraron filas), trae la última.
    """
    cursor.execute(f'SELECT COUNT(*) AS total {desde_where}', params)
    pag.total = int((cursor.fetchone() or {}).get('total') or 0)
    pag.pagina = min(pag.pagina, pag.paginas)
    offset = (pag.pagina - 1) * pag.por_pagina
    cursor.execute(f'{select} {desde_where} ORDER BY {pag.order_by()} {limit_sql(pag.por_pagina, offset)}', params)
    pag.filas = [dict(f) for f in cursor.fetchall()]
    return pag.filas


def volver_al_listado(endpoint, **params):
    """Redirect al listado: a la misma página y filtros de donde vino el formulario, si se puede.

    Usa el Referer solo cuando apunta a la ruta del listado en este mismo servidor.
    """
    destino = url_for(endpoint)
    ref = urlsplit(request.referrer or '')
    if not params and ref.path == destino and (not ref.netloc or ref.netloc == request.host):
        return redirect(destino + ('?' + ref.query if ref.query else ''))
    return redirect(url_for(endpoint, **params))
