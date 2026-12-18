"""Etiquetas con código de barras Code 128 para ubicaciones y contenedores.

Hoja A4 de 3 x 8 etiquetas de 70 x 37 mm (el formato de las hojas autoadhesivas más
comunes); si se imprime en papel común, las líneas punteadas marcan dónde cortar. Cada
etiqueta lleva el código grande, el código de barras y una línea de detalle (por ejemplo,
la descripción de la ubicación o dónde está el contenedor).

Como las fichas de materiales (modules/materiales_pdf.py), se arma con reportlab sin
servicios externos.
"""

from io import BytesIO

from reportlab.graphics.barcode import createBarcodeDrawing
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from modules.materiales_pdf import _recortar, _texto

ANCHO, ALTO = A4
COLUMNAS, FILAS = 3, 8
ANCHO_ETIQUETA = 70 * mm
ALTO_ETIQUETA = 37 * mm
MARGEN_X = (ANCHO - COLUMNAS * ANCHO_ETIQUETA) / 2
MARGEN_Y = (ALTO - FILAS * ALTO_ETIQUETA) / 2
POR_HOJA = COLUMNAS * FILAS
MAXIMO = 2000          # etiquetas por PDF

NEGRO = HexColor('#111827')
GRIS = HexColor('#6b7280')
GUIA = HexColor('#d1d5db')


def codigo_imprimible(valor):
    """True si Code 128 puede representar el valor (ASCII imprimible, hasta 40 caracteres)."""
    valor = valor or ''
    return 0 < len(valor) <= 40 and all(32 <= ord(ch) <= 126 for ch in valor)


def _barras(c, valor, x, y, ancho_max, alto):
    try:
        dibujo = createBarcodeDrawing('Code128', value=valor, barWidth=1.1, barHeight=alto,
                                      humanReadable=False, quiet=False)
    except Exception:
        return False
    factor = min(1.0, ancho_max / dibujo.width)
    c.saveState()
    c.translate(x + (ancho_max - dibujo.width * factor) / 2, y)
    c.scale(factor, 1)
    dibujo.drawOn(c, 0, 0)
    c.restoreState()
    return True


def _etiqueta(c, etiqueta, x, y):
    c.setStrokeColor(GUIA)
    c.setDash(2, 2)
    c.setLineWidth(0.4)
    c.rect(x, y, ANCHO_ETIQUETA, ALTO_ETIQUETA)
    c.setDash()
    pad = 3 * mm
    ancho = ANCHO_ETIQUETA - 2 * pad
    codigo = etiqueta['codigo']

    # Encabezado chico: qué es (Ubicación / Contenedor)
    c.setFillColor(GRIS)
    c.setFont('Helvetica', 6.5)
    c.drawString(x + pad, y + ALTO_ETIQUETA - pad - 6, _recortar(c, etiqueta.get('titulo', ''), 'Helvetica', 6.5, ancho))

    # Código grande, achicando la letra hasta que entre
    tam = 20
    while tam > 9 and c.stringWidth(_texto(codigo), 'Helvetica-Bold', tam) > ancho:
        tam -= 1
    c.setFillColor(NEGRO)
    c.setFont('Helvetica-Bold', tam)
    c.drawCentredString(x + ANCHO_ETIQUETA / 2, y + ALTO_ETIQUETA - pad - 8 - tam,
                        _recortar(c, codigo, 'Helvetica-Bold', tam, ancho))

    # Código de barras
    alto_barras = 12 * mm
    y_barras = y + pad + 7
    if not (codigo_imprimible(codigo) and _barras(c, codigo, x + pad, y_barras, ancho, alto_barras)):
        c.setFillColor(GRIS)
        c.setFont('Helvetica-Oblique', 7)
        c.drawCentredString(x + ANCHO_ETIQUETA / 2, y_barras + alto_barras / 2,
                            'Sin código de barras: el código tiene caracteres no válidos')

    # Detalle
    c.setFillColor(GRIS)
    c.setFont('Helvetica', 6.5)
    c.drawCentredString(x + ANCHO_ETIQUETA / 2, y + pad,
                        _recortar(c, etiqueta.get('detalle') or '', 'Helvetica', 6.5, ancho))


def generar_etiquetas_pdf(etiquetas, titulo='Etiquetas'):
    """PDF con las etiquetas [{codigo, titulo, detalle}], de a 24 por hoja A4."""
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    c.setTitle(_texto(titulo))
    c.setAuthor('Taurus WMS')
    if not etiquetas:
        c.setFont('Helvetica', 11)
        c.drawCentredString(ANCHO / 2, ALTO / 2, 'No hay etiquetas para imprimir con los criterios elegidos.')
    for i, etiqueta in enumerate(etiquetas[:MAXIMO]):
        if i and i % POR_HOJA == 0:
            c.showPage()
        pos = i % POR_HOJA
        fila, col = divmod(pos, COLUMNAS)
        x = MARGEN_X + col * ANCHO_ETIQUETA
        y = ALTO - MARGEN_Y - (fila + 1) * ALTO_ETIQUETA
        _etiqueta(c, etiqueta, x, y)
    c.showPage()
    c.save()
    return buffer.getvalue()
