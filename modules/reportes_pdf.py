"""Reportes en PDF: el mismo listado que el CSV/XLSX, como tabla imprimible.

A4 apaisado, con el título, la empresa, los criterios y la fecha de emisión arriba, la fila
de títulos repetida en cada hoja y "Página N de M" abajo. Se arma con reportlab (platypus),
sin servicios externos, como las fichas de materiales.
"""

import datetime
from decimal import Decimal
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as canvas_mod
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from modules.materiales_pdf import _texto

MAXIMO_FILAS = 5000
AZUL = colors.HexColor('#1a365d')
GRIS = colors.HexColor('#6b7280')

_CELDA = ParagraphStyle('celda', fontName='Helvetica', fontSize=7, leading=8.5)
_CELDA_NUM = ParagraphStyle('celda_num', parent=_CELDA, alignment=TA_RIGHT)
_TITULO_COL = ParagraphStyle('titulo_col', parent=_CELDA, fontName='Helvetica-Bold', textColor=colors.white)
_TITULO_COL_NUM = ParagraphStyle('titulo_col_num', parent=_TITULO_COL, alignment=TA_RIGHT)
_TITULO = ParagraphStyle('titulo', fontName='Helvetica-Bold', fontSize=14, leading=17, textColor=AZUL)
_SUB = ParagraphStyle('sub', fontName='Helvetica', fontSize=8, leading=10, textColor=GRIS)


def _escape(texto):
    return _texto(texto).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _valor(valor):
    """Texto de una celda: fechas dd/mm/aaaa, números con coma decimal y sin ceros de más."""
    if valor is None:
        return ''
    if isinstance(valor, datetime.datetime):
        return valor.strftime('%d/%m/%Y %H:%M')
    if isinstance(valor, datetime.date):
        return valor.strftime('%d/%m/%Y')
    if isinstance(valor, bool):
        return 'Sí' if valor else 'No'
    if isinstance(valor, (int, float, Decimal)):
        texto = f'{valor:,.4f}'.rstrip('0').rstrip('.') if not isinstance(valor, int) else f'{valor:,}'
        return texto.replace(',', 'X').replace('.', ',').replace('X', '.')
    return str(valor)


class _ConPaginas(canvas_mod.Canvas):
    """Canvas que escribe "Página N de M" al final, cuando ya sabe cuántas hay."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._paginas = []

    def showPage(self):
        self._paginas.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._paginas)
        for estado in self._paginas:
            self.__dict__.update(estado)
            self.setFont('Helvetica', 7)
            self.setFillColor(GRIS)
            ancho, _ = self._pagesize
            self.drawRightString(ancho - 12 * mm, 7 * mm, f'Página {self._pageNumber} de {total}')
            self.drawString(12 * mm, 7 * mm, 'Taurus WMS')
            super().showPage()
        super().save()


def generar_tabla_pdf(titulo, columnas, filas, empresa='', criterios=''):
    """PDF con `filas` (dicts) en las `columnas` [(clave, rótulo, ancho relativo, numérica)]."""
    buffer = BytesIO()
    pagina = landscape(A4)
    doc = SimpleDocTemplate(buffer, pagesize=pagina, leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=14 * mm, title=_texto(titulo), author='Taurus WMS')
    ancho_util = pagina[0] - 24 * mm
    total_rel = sum(c[2] for c in columnas) or 1
    anchos = [ancho_util * c[2] / total_rel for c in columnas]

    emitido = datetime.datetime.now().strftime('%d/%m/%Y %H:%M')
    recortadas = filas[:MAXIMO_FILAS]
    detalle = ' · '.join(x for x in (empresa, criterios, f'Emitido el {emitido}',
                                     f'{len(filas)} fila(s)' + (f', se muestran las primeras {MAXIMO_FILAS}'
                                                                if len(filas) > MAXIMO_FILAS else '')) if x)
    historia = [Paragraph(_escape(titulo), _TITULO), Paragraph(_escape(detalle), _SUB), Spacer(1, 4 * mm)]

    datos = [[Paragraph(_escape(c[1]), _TITULO_COL_NUM if c[3] else _TITULO_COL) for c in columnas]]
    for fila in recortadas:
        datos.append([Paragraph(_escape(_valor(fila.get(c[0]))), _CELDA_NUM if c[3] else _CELDA) for c in columnas])
    if not recortadas:
        datos.append([Paragraph('Sin datos para los criterios elegidos.', _CELDA)] + [''] * (len(columnas) - 1))
    tabla = LongTable(datos, colWidths=anchos, repeatRows=1)
    estilo = [
        ('BACKGROUND', (0, 0), (-1, 0), AZUL),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LINEBELOW', (0, 0), (-1, -1), 0.25, colors.HexColor('#d1d5db')),
        ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3),
    ]
    for i in range(2, len(datos), 2):
        estilo.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f5f7fa')))
    if not recortadas:
        estilo.append(('SPAN', (0, 1), (-1, 1)))
    tabla.setStyle(TableStyle(estilo))
    historia.append(tabla)
    doc.build(historia, canvasmaker=_ConPaginas)
    return buffer.getvalue()
