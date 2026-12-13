"""Fichas de materiales en PDF con código de barras Code 128.

Una ficha por material (tres por hoja A4) con los datos maestros y el código
de barras impreso con barras reales, para leer con cualquier lector. Si el
material tiene código de barras propio se imprime ese; si no, su código.

El PDF se arma con reportlab, sin servicios externos: la aplicación sigue
funcionando en una LAN sin internet.
"""

from datetime import datetime
from io import BytesIO

from reportlab.graphics.barcode import createBarcodeDrawing
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# Medidas en puntos (72 por pulgada). A4 = 595,28 x 841,89.
ANCHO, ALTO = A4
MARGEN = 36
ANCHO_UTIL = ANCHO - 2 * MARGEN

ALTO_FICHA = 222
SEPARACION_FICHAS = 14
ALTO_ENCABEZADO = 34
ALTO_CABECERA = 46
FICHAS_POR_HOJA = 3

AZUL = HexColor('#1a365d')
AZUL_CLARO = HexColor('#eaf1fa')
BORDE = HexColor('#c9d6e4')
GRIS = HexColor('#6b7280')
GRIS_CLARO = HexColor('#9aa4b2')
NEGRO = HexColor('#111827')
VERDE = HexColor('#15803d')
ROJO = HexColor('#b91c1c')

FUENTE = 'Helvetica'
FUENTE_NEGRITA = 'Helvetica-Bold'
FUENTE_MONO = 'Courier'

LARGO_MAXIMO_BARCODE = 40


def valor_barcode(material):
    """Qué se imprime como código de barras: el del material o, si no tiene, su código.

    Code 128 sólo puede representar ASCII imprimible: un valor con otros
    caracteres (una eñe, un guión largo) no se puede imprimir como barras.
    """
    for valor in (material.get('codigo_barras'), material.get('codigo')):
        valor = (valor or '').strip()
        if valor and len(valor) <= LARGO_MAXIMO_BARCODE and all(32 <= ord(c) <= 126 for c in valor):
            return valor
    return None


def _texto(valor):
    """reportlab escribe con WinAnsi: lo que no entra (íconos, emojis) se reemplaza."""
    return str(valor if valor is not None else '').encode('cp1252', 'replace').decode('cp1252')


def _recortar(c, texto, fuente, tam, ancho):
    texto = _texto(texto)
    if c.stringWidth(texto, fuente, tam) <= ancho:
        return texto
    while texto and c.stringWidth(texto + '...', fuente, tam) > ancho:
        texto = texto[:-1]
    return texto.rstrip() + '...'


def _lineas(c, texto, fuente, tam, ancho, maximo=2):
    """Corta un texto en las líneas que entren en el ancho, como máximo `maximo`."""
    palabras = _texto(texto).split()
    lineas, actual = [], ''
    for palabra in palabras:
        prueba = (actual + ' ' + palabra).strip()
        if actual and c.stringWidth(prueba, fuente, tam) > ancho:
            lineas.append(actual)
            actual = palabra
        else:
            actual = prueba
    if actual:
        lineas.append(actual)
    if len(lineas) > maximo:
        lineas = lineas[:maximo]
        lineas[-1] = _recortar(c, lineas[-1] + '...', fuente, tam, ancho)
    return lineas


def _numero(valor, sufijo=''):
    if valor is None or valor == '':
        return '—'
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return _texto(valor)
    texto = f'{numero:.3f}'.rstrip('0').rstrip('.')
    return (texto or '0') + sufijo


def _trazabilidad(valor):
    valor = str(valor or 'ninguna').lower()
    return {'lote': 'Lote', 'serie': 'Serie'}.get(valor, 'No')


def _picking(valor, etiquetas):
    valor = (valor or 'libre').lower()
    etiqueta = (etiquetas or {}).get(valor, valor)
    return _texto(etiqueta).split(' (')[0] or valor


def _estado(material):
    valor = material.get('activo')
    if isinstance(valor, str):
        return valor.strip().lower() not in ('0', 'false', 'no', '')
    return bool(valor)


def _dibujar_barcode(c, valor, x, y, ancho_max, alto):
    """Dibuja el código de barras centrado; devuelve el ancho que ocupó."""
    try:
        dibujo = createBarcodeDrawing('Code128', value=valor, barWidth=1.0, barHeight=alto,
                                      humanReadable=True, fontSize=5.5, quiet=True)
    except Exception:  # un valor que Code 128 no puede representar
        return 0
    factor = min(1.0, ancho_max / dibujo.width)
    c.saveState()
    c.translate(x + max(0.0, (ancho_max - dibujo.width * factor) / 2), y)
    c.scale(factor, 1)
    dibujo.drawOn(c, 0, 0)
    c.restoreState()
    return dibujo.width * factor


def _cabecera(c, titulo, empresa, criterios, total, emitido):
    tope = ALTO - MARGEN
    c.setFillColor(AZUL)
    c.setFont(FUENTE_NEGRITA, 14)
    c.drawString(MARGEN, tope - 12, _texto(titulo))
    if empresa:
        c.setFillColor(GRIS)
        c.setFont(FUENTE, 9)
        c.drawRightString(ANCHO - MARGEN, tope - 12, _recortar(c, empresa, FUENTE, 9, ANCHO_UTIL / 2))
    c.setFillColor(GRIS)
    c.setFont(FUENTE, 8)
    c.drawString(MARGEN, tope - 26, _texto(f'{emitido:%d/%m/%Y %H:%M} · {total} material(es)'))
    if criterios:
        c.drawString(MARGEN + 150, tope - 26, _recortar(c, criterios, FUENTE, 8, ANCHO_UTIL - 150))
    c.setStrokeColor(BORDE)
    c.setLineWidth(0.6)
    c.line(MARGEN, tope - ALTO_CABECERA + 8, ANCHO - MARGEN, tope - ALTO_CABECERA + 8)


def _campo(c, x, y, ancho, etiqueta, valor):
    c.setFont(FUENTE, 6.2)
    c.setFillColor(GRIS_CLARO)
    c.drawString(x, y, _texto(etiqueta).upper())
    c.setFont(FUENTE, 8.4)
    c.setFillColor(NEGRO)
    c.drawString(x, y - 10, _recortar(c, valor if valor not in (None, '') else '—', FUENTE, 8.4, ancho))


def _descripcion(c, x, y, ancho, texto):
    c.setFont(FUENTE, 6.2)
    c.setFillColor(GRIS_CLARO)
    c.drawString(x, y, 'DESCRIPCIÓN')
    if not texto:
        return
    c.setFont(FUENTE, 7.6)
    c.setFillColor(NEGRO)
    for i, linea in enumerate(_lineas(c, texto, FUENTE, 7.6, ancho, maximo=2)):
        c.drawString(x, y - 10 - i * 9, linea)


def _ficha(c, material, x, y, etiquetas_picking):
    ancho, alto = ANCHO_UTIL, ALTO_FICHA
    y_tope = y + alto

    # Encabezado: código, estado y nombre
    c.setFillColor(AZUL_CLARO)
    c.rect(x, y_tope - ALTO_ENCABEZADO, ancho, ALTO_ENCABEZADO, stroke=0, fill=1)
    c.setFillColor(AZUL)
    c.setFont(FUENTE_MONO, 13)
    c.drawString(x + 10, y_tope - 14, _recortar(c, material.get('codigo'), FUENTE_MONO, 13, ancho - 130))
    activo = _estado(material)
    c.setFillColor(VERDE if activo else GRIS)
    c.setFont(FUENTE_NEGRITA, 7.5)
    c.drawRightString(x + ancho - 10, y_tope - 14, 'ACTIVO' if activo else 'INACTIVO')
    c.setFillColor(NEGRO)
    c.setFont(FUENTE_NEGRITA, 9.2)
    c.drawString(x + 10, y_tope - 27, _recortar(c, material.get('nombre'), FUENTE_NEGRITA, 9.2, ancho - 20))

    # Datos maestros en dos columnas
    columna = (ancho - 32) / 2
    unidad = material.get('unidad_simbolo') or material.get('unidad_nombre') or ''
    peso_bruto = _numero(material.get('peso_bruto'), ' kg')
    peso_neto = _numero(material.get('peso_neto'), ' kg')
    filas = [
        (('Categoría', material.get('categoria_nombre')),
         ('Unidad de medida', unidad)),
        (('Código alternativo', material.get('codigo_alternativo')),
         ('Código del proveedor', material.get('codigo_proveedor'))),
        (('Proveedor habitual', material.get('proveedor_habitual')),
         ('Referencia del proveedor', material.get('codigo_referencia_prov'))),
        (('Trazabilidad', _trazabilidad(material.get('trazabilidad'))),
         ('Picking', _picking(material.get('metodo_picking'), etiquetas_picking))),
        (('Stock mín / rep / máx',
          f"{_numero(material.get('stock_minimo'))} / {_numero(material.get('stock_reposicion'))} / "
          f"{_numero(material.get('stock_maximo'))}"),
         ('Peso bruto / neto', f'{peso_bruto} / {peso_neto}')),
    ]
    tope_datos = y_tope - ALTO_ENCABEZADO
    for i, (izquierda, derecha) in enumerate(filas):
        fila_y = tope_datos - 10 - i * 19
        _campo(c, x + 10, fila_y, columna, *izquierda)
        _campo(c, x + 22 + columna, fila_y, columna, *derecha)

    _descripcion(c, x + 10, y + 80, ancho - 20, material.get('descripcion'))

    # Banda del código de barras
    c.setStrokeColor(BORDE)
    c.setLineWidth(0.6)
    c.line(x, y + 58, x + ancho, y + 58)
    c.setFont(FUENTE, 6.2)
    c.setFillColor(GRIS_CLARO)
    c.drawString(x + 10, y + 49, 'CÓDIGO DE BARRAS')
    valor = valor_barcode(material)
    c.setFillColor(NEGRO)
    c.setFont(FUENTE_MONO, 8.5)
    if valor:
        c.drawString(x + 10, y + 40, _recortar(c, valor, FUENTE_MONO, 8.5, ancho - 20))
        if not _dibujar_barcode(c, valor, x + 10, y + 6, ancho - 20, 21):
            c.setFont(FUENTE, 8)
            c.setFillColor(ROJO)
            c.drawString(x + 10, y + 24, 'No se pudo dibujar el código de barras.')
    else:
        c.setFont(FUENTE, 8)
        c.setFillColor(GRIS)
        c.drawString(x + 10, y + 26,
                     'Sin código de barras imprimible: el código del material tiene caracteres no admitidos.')

    c.setStrokeColor(BORDE)
    c.setLineWidth(0.8)
    c.rect(x, y, ancho, alto, stroke=1, fill=0)


class _CanvasFichas(canvas.Canvas):
    """Canvas que numera las páginas al final, cuando ya sabe cuántas son."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._estados = []

    def showPage(self):
        self._estados.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        # La última página todavía no se cerró: hay que guardarla antes de
        # recorrer los estados, o su contenido se pierde.
        if self._code:
            self.showPage()
        total = len(self._estados)
        for numero, estado in enumerate(self._estados, start=1):
            self.__dict__.update(estado)
            self.setStrokeColor(BORDE)
            self.setLineWidth(0.5)
            self.line(MARGEN, MARGEN - 8, ANCHO - MARGEN, MARGEN - 8)
            self.setFont(FUENTE, 7)
            self.setFillColor(GRIS)
            self.drawString(MARGEN, MARGEN - 18, 'Taurus WMS · Fichas de materiales')
            self.drawRightString(ANCHO - MARGEN, MARGEN - 18, f'Página {numero} de {total}')
            super().showPage()
        super().save()


def generar_fichas_pdf(materiales, *, titulo='Fichas de materiales', empresa='', criterios='',
                       emitido=None, etiquetas_picking=None):
    """Devuelve el PDF (bytes) con una ficha por material."""
    emitido = emitido or datetime.now()
    materiales = list(materiales)
    salida = BytesIO()
    c = _CanvasFichas(salida, pagesize=A4, pageCompression=0)
    c.setTitle(_texto(titulo))
    c.setAuthor('Taurus WMS')
    c.setSubject('Datos maestros de materiales con código de barras')

    if not materiales:
        _cabecera(c, titulo, empresa, criterios, 0, emitido)
        c.setFont(FUENTE, 11)
        c.setFillColor(GRIS)
        c.drawString(MARGEN, ALTO - MARGEN - ALTO_CABECERA - 40,
                     'No hay materiales que cumplan los criterios de selección.')
        c.save()
        return salida.getvalue()

    for i, material in enumerate(materiales):
        if i % FICHAS_POR_HOJA == 0:
            if i:
                c.showPage()
            _cabecera(c, titulo, empresa, criterios, len(materiales), emitido)
        y = (ALTO - MARGEN - ALTO_CABECERA - ALTO_FICHA
             - (i % FICHAS_POR_HOJA) * (ALTO_FICHA + SEPARACION_FICHAS))
        _ficha(c, material, MARGEN, y, etiquetas_picking)

    c.save()
    return salida.getvalue()
