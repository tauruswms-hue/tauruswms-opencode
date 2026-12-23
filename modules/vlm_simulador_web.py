"""VLM virtual: el simulador del PLC (modules/vlm_simulador.py) visto y operado desde el navegador.

    python vlm_simulador.py --puerto 5020 --boca1 1,2 --web 8020 [--equipo VLM1]

Muestra el almacén (reposo, movimiento con su progreso, alarma), cada boca con sus estaciones y la
bandeja que tiene cada una, los LED de origen (con --equipo, el compartimento encendido de la bandeja,
por ubicaciones.indicador) y de destino (cajón), el historial y los 23 registros; los botones hacen lo
que el operario en el equipo: Validar, alarma, modo PLC / PC. Solo la librería estándar.

Rutas: GET / (la página), GET /estado (JSON, la página lo consulta cada medio segundo) y
POST /accion (JSON {accion: validar | alarma | reponer | modo, boca, activo}). POST /accion exige
Content-Type application/json: un formulario de otro sitio no puede mandarlo sin una consulta previa
que este servidor no contesta. Herramienta de desarrollo y QA, nunca de producción.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from modules import vlm
from modules import vlm_plc as plc


def cargar_compartimentos(cursor, codigo, tenant_id=None):
    """{bandeja: [{numero, codigo, indicador}]} de los compartimentos activos del equipo `codigo`.

    Sin tenant_id, el equipo tiene que existir en una sola empresa (si no, ValueError)."""
    cursor.execute(f"""
        SELECT u.tenant_id, u.codigo, u.estante, u.posicion, u.indicador
        FROM ubicaciones u {vlm._JOIN_COMPARTIMENTO}
        WHERE {vlm._ES_COMPARTIMENTO} AND u.pasillo = %s AND (%s IS NULL OR u.tenant_id = %s)
        ORDER BY u.codigo
    """, (codigo, tenant_id, tenant_id))
    filas = cursor.fetchall()
    if not filas:
        raise ValueError(f'No hay compartimentos del equipo {codigo}' + (f' en la empresa {tenant_id}' if tenant_id else ''))
    empresas = sorted({f['tenant_id'] for f in filas})
    if len(empresas) > 1:
        raise ValueError(f'El equipo {codigo} existe en varias empresas ({", ".join(map(str, empresas))}): indicar --tenant')
    mapa = {}
    for f in filas:
        bandeja = vlm.numero_bandeja(f['estante'])
        if bandeja is None:
            continue
        mapa.setdefault(bandeja, []).append({'numero': vlm.numero_bandeja(f['posicion']), 'codigo': f['codigo'],
                                             'indicador': f['indicador'] or 0})
    for comps in mapa.values():
        comps.sort(key=lambda c: (c['numero'] or 0, c['codigo']))
    return mapa


def estado(simulador, compartimentos=None, titulo=''):
    """La foto del simulador más, por estación, los compartimentos de su bandeja con el encendido marcado."""
    foto = simulador.foto()
    compartimentos = compartimentos or {}
    for boca in foto['bocas']:
        for est in boca['estaciones']:
            comps = compartimentos.get(est['bandeja'], []) if est['bandeja'] is not None else []
            est['compartimentos'] = [{**c, 'encendido': bool(est['led_origen']) and c['indicador'] == est['led_origen']}
                                     for c in comps]
            est['led_origen_codigo'] = next((c['codigo'] for c in est['compartimentos'] if c['encendido']), None)
    foto['titulo'] = titulo
    foto['con_mapa'] = bool(compartimentos)
    foto['nombres_registros'] = NOMBRES_REGISTROS
    return foto


def aplicar(simulador, datos):
    """Ejecuta una acción del operario; devuelve None o el error."""
    accion = (datos or {}).get('accion')
    try:
        boca = int((datos or {}).get('boca') or 1)
    except (TypeError, ValueError):
        return 'Boca inválida'
    if accion in ('validar', 'modo') and boca not in simulador.estaciones:
        return f'El simulador no tiene la boca {boca}'
    if accion == 'validar':
        simulador.validar(boca)
    elif accion == 'modo':
        simulador.modo_pc(boca, bool(datos.get('activo')))
    elif accion == 'alarma':
        simulador.alarma()
    elif accion == 'reponer':
        simulador.reponer()
    else:
        return 'Acción desconocida'
    return None


def _nombres():
    nombres = {plc.ESTADO_ALMACEN: 'Estado del almacén'}
    for boca in (1, 2):
        nombres[plc.BANDEJA[boca]] = f'N° de bandeja boca {boca}'
        nombres[plc.ORDEN[boca]] = f'Orden boca {boca}'
        nombres[plc.VALIDACION[boca]] = f'Validación boca {boca}'
        nombres[plc.GUARDAR[boca]] = f'Guardar boca {boca}'
        nombres[plc.MODO_PC[boca]] = f'Modo PC boca {boca}'
    for est in (1, 2, 3, 4):
        nombres[plc.LED_ORIGEN[est]] = f'LED origen estación {est}'
        nombres[plc.LED_DESTINO[est]] = f'LED destino estación {est}'
        nombres[plc.ESTADO_ESTACION[est]] = f'Estado estación {est}'
    return [nombres.get(i, f'Registro {i}') for i in range(plc.CANTIDAD_REGISTROS)]


NOMBRES_REGISTROS = _nombres()


class _Pagina(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def _responder(self, codigo, cuerpo, tipo='application/json; charset=utf-8'):
        datos = cuerpo.encode('utf-8') if isinstance(cuerpo, str) else cuerpo
        self.send_response(codigo)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(datos)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(datos)

    def _json(self, codigo, datos):
        self._responder(codigo, json.dumps(datos, ensure_ascii=False))

    def do_GET(self):
        ruta = self.path.split('?')[0]
        if ruta == '/':
            self._responder(200, PAGINA, 'text/html; charset=utf-8')
        elif ruta == '/estado':
            s = self.server
            self._json(200, estado(s.simulador, s.compartimentos, s.titulo))
        else:
            self._json(404, {'ok': False, 'error': 'No existe'})

    def do_POST(self):
        if self.path.split('?')[0] != '/accion':
            return self._json(404, {'ok': False, 'error': 'No existe'})
        if not (self.headers.get('Content-Type') or '').startswith('application/json'):
            return self._json(415, {'ok': False, 'error': 'Se espera JSON'})
        try:
            largo = min(int(self.headers.get('Content-Length') or 0), 10_000)
            datos = json.loads(self.rfile.read(largo) or b'{}')
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {'ok': False, 'error': 'JSON inválido'})
        error = aplicar(self.server.simulador, datos if isinstance(datos, dict) else {})
        if error:
            return self._json(400, {'ok': False, 'error': error})
        s = self.server
        self._json(200, {'ok': True, 'estado': estado(s.simulador, s.compartimentos, s.titulo)})


class ServidorWeb(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, simulador, host='127.0.0.1', puerto=0, compartimentos=None, titulo=''):
        self.simulador = simulador
        self.compartimentos = compartimentos or {}
        self.titulo = titulo
        super().__init__((host, puerto), _Pagina)

    @property
    def puerto(self):
        return self.server_address[1]

    def iniciar(self):
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self.puerto

    def detener(self):
        self.shutdown()
        self.server_close()


PAGINA = r"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VLM virtual</title>
<style>
:root {
  --fondo: #eef1f5; --panel: #ffffff; --borde: #d5dbe3; --texto: #1c2530; --suave: #5d6b7a;
  --acento: #1f6feb; --ok: #1a7f37; --mov: #b06a00; --alarma: #cf222e; --led: #ffd23f; --led-borde: #c99a00;
  --destino: #2da44e; --bandeja: #f6f8fa; --comp: #ffffff;
}
@media (prefers-color-scheme: dark) {
  :root {
    --fondo: #0f1419; --panel: #171e26; --borde: #2c3642; --texto: #e3e8ee; --suave: #93a1b0;
    --acento: #4c9aff; --ok: #3fb950; --mov: #e3a33b; --alarma: #ff6b6b; --led: #ffd23f; --led-borde: #ffe57a;
    --destino: #3fb950; --bandeja: #1d252f; --comp: #232d38;
  }
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
body { margin: 0; background: var(--fondo); color: var(--texto); font: 15px/1.4 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
header { display: flex; flex-wrap: wrap; gap: 10px 16px; align-items: center; justify-content: space-between;
  padding: 14px 16px; background: var(--panel); border-bottom: 1px solid var(--borde); }
h1 { font-size: 18px; margin: 0; }
h1 small { color: var(--suave); font-weight: 400; }
main { max-width: 1200px; margin: 0 auto; padding: 16px; display: grid; gap: 16px; }
.panel { background: var(--panel); border: 1px solid var(--borde); border-radius: 10px; padding: 14px 16px; }
.fila { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.entre { justify-content: space-between; }
.chip { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; font-size: 13px;
  border: 1px solid var(--borde); color: var(--suave); white-space: nowrap; }
.chip.si { color: var(--acento); border-color: var(--acento); }
.almacen { font-weight: 600; padding: 6px 14px; border-radius: 999px; color: #fff; background: #1a7f37; }
.almacen.mov { background: #9a5b00; } .almacen.alarma { background: #cf222e; }
.progreso { flex: 1 1 260px; min-width: 0; }
.progreso p { margin: 0 0 4px; font-size: 14px; color: var(--suave); }
.barra { height: 8px; border-radius: 4px; background: var(--bandeja); border: 1px solid var(--borde); overflow: hidden; }
.barra i { display: block; height: 100%; width: 0; background: var(--mov); transition: width .4s linear; }
button { font: inherit; border-radius: 8px; border: 1px solid var(--borde); background: var(--panel); color: var(--texto);
  padding: 8px 14px; cursor: pointer; min-height: 40px; }
button:hover { border-color: var(--acento); }
button:focus-visible { outline: 3px solid var(--acento); outline-offset: 2px; }
button.validar { background: #1a7f37; border-color: #1a7f37; color: #fff; font-weight: 600; padding: 10px 22px; font-size: 16px; }
button.alarma { color: var(--alarma); border-color: var(--alarma); }
.bocas { display: grid; gap: 16px; }
.boca h2 { margin: 0; font-size: 17px; }
.estaciones { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; margin-top: 12px; }
.estacion { border: 1px solid var(--borde); border-radius: 8px; padding: 12px; background: var(--bandeja); min-width: 0; }
.estacion h3 { margin: 0; font-size: 14px; color: var(--suave); font-weight: 600; }
.bandeja-num { font-size: 26px; font-weight: 700; margin: 4px 0 8px; }
.libre { color: var(--suave); font-size: 18px; font-weight: 500; }
.comps { display: grid; grid-template-columns: repeat(auto-fill, minmax(64px, 1fr)); gap: 6px; }
.comp { border: 1px solid var(--borde); border-radius: 6px; padding: 6px 4px; text-align: center; background: var(--comp); font-size: 12px; }
.comp b { display: block; font-size: 14px; }
.comp.on { background: var(--led); border-color: var(--led-borde); color: #1c2530; box-shadow: 0 0 0 3px rgba(255, 210, 63, .45), 0 0 14px rgba(255, 210, 63, .8); }
.leds { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.led { display: inline-flex; align-items: center; gap: 8px; padding: 4px 10px; border-radius: 6px; border: 1px solid var(--borde); font-size: 13px; }
.led::before { content: ""; width: 12px; height: 12px; border-radius: 50%; background: var(--borde); }
.led.on-origen::before { background: var(--led); box-shadow: 0 0 8px var(--led); }
.led.on-destino { border-color: var(--destino); font-weight: 600; }
.led.on-destino::before { background: var(--destino); box-shadow: 0 0 8px var(--destino); }
.dos { display: grid; grid-template-columns: minmax(0, 3fr) minmax(0, 2fr); gap: 16px; }
@media (max-width: 860px) { .dos { grid-template-columns: minmax(0, 1fr); } }
.historial { list-style: none; margin: 8px 0 0; padding: 0; max-height: 360px; overflow-y: auto; font-size: 13px; }
.historial li { display: grid; grid-template-columns: auto auto minmax(0, 1fr); gap: 8px; padding: 5px 0; border-top: 1px solid var(--borde); align-items: baseline; }
.historial time { color: var(--suave); font-variant-numeric: tabular-nums; }
.quien { font-size: 11px; padding: 1px 6px; border-radius: 4px; border: 1px solid var(--borde); }
.quien.taurus { color: var(--acento); border-color: var(--acento); }
.quien.operario { color: var(--ok); border-color: var(--ok); }
.quien.equipo { color: var(--mov); border-color: var(--mov); }
h2.seccion { font-size: 15px; margin: 0; }
.tabla { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 8px; }
.tabla th, .tabla td { padding: 4px 6px; border-top: 1px solid var(--borde); text-align: left; }
.tabla td:last-child { text-align: right; font-variant-numeric: tabular-nums; }
.tabla tr.nz td { font-weight: 600; }
details summary { cursor: pointer; font-weight: 600; }
.error { color: var(--alarma); margin: 0; font-size: 14px; }
.error:empty { display: none; }
.aviso { color: var(--suave); font-size: 13px; margin: 8px 0 0; }
</style>
</head>
<body>
<header>
  <h1>VLM virtual <small id="titulo"></small></h1>
  <div class="fila">
    <span id="almacen" class="almacen">…</span>
    <button type="button" class="alarma" id="btn-alarma">Poner alarma</button>
  </div>
</header>
<main>
  <section class="panel fila" id="movimiento" hidden>
    <div class="progreso"><p id="mov-texto"></p><div class="barra"><i id="mov-barra"></i></div></div>
  </section>
  <p class="error" id="error" role="alert"></p>
  <div id="bocas" class="bocas"></div>
  <div class="dos">
    <section class="panel">
      <h2 class="seccion">Historial</h2>
      <ul class="historial" id="historial" aria-live="polite"></ul>
    </section>
    <section class="panel">
      <details>
        <summary>Registros del PLC</summary>
        <table class="tabla"><thead><tr><th scope="col">N°</th><th scope="col">Registro</th><th scope="col">Valor</th></tr></thead>
          <tbody id="registros"></tbody></table>
      </details>
    </section>
  </div>
</main>
<script>
(function () {
  'use strict';
  var esc = function (t) { return String(t == null ? '' : t).replace(/[&<>"']/g, function (c) {
    return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); };
  var $ = function (id) { return document.getElementById(id); };
  var ultimo = null;

  function accion(datos) {
    return fetch('/accion', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(datos)})
      .then(function (r) { return r.json(); })
      .then(function (r) { $('error').textContent = r.ok ? '' : (r.error || 'Error'); if (r.ok) pintar(r.estado); })
      .catch(function () { $('error').textContent = 'No se pudo hablar con el simulador.'; });
  }

  function estacionHtml(est, conMapa) {
    var h = '<div class="estacion"><h3>Estación ' + est.estacion + '</h3>';
    if (est.bandeja == null) {
      h += '<div class="bandeja-num libre">Libre</div>';
    } else {
      h += '<div class="bandeja-num">Bandeja ' + esc(est.bandeja) + '</div>';
      if (est.compartimentos.length) {
        h += '<div class="comps">' + est.compartimentos.map(function (c) {
          return '<div class="comp' + (c.encendido ? ' on' : '') + '" title="' + esc(c.codigo) + '"><b>C' +
            String(c.numero || '?').padStart(2, '0') + '</b>LED ' + esc(c.indicador || '—') + '</div>';
        }).join('') + '</div>';
      } else if (conMapa) {
        h += '<p class="aviso">La bandeja no tiene compartimentos cargados.</p>';
      }
    }
    h += '<div class="leds"><span class="led' + (est.led_origen ? ' on-origen' : '') + '">Origen: ' +
      (est.led_origen ? 'LED ' + esc(est.led_origen) + (est.led_origen_codigo ? ' · ' + esc(est.led_origen_codigo) : '') : 'apagado') +
      '</span><span class="led' + (est.led_destino ? ' on-destino' : '') + '">Destino: ' +
      (est.led_destino ? 'cajón ' + esc(est.led_destino) : 'apagado') + '</span></div></div>';
    return h;
  }

  function pintar(e) {
    ultimo = e;
    $('titulo').textContent = e.titulo ? '· ' + e.titulo : '';
    var a = $('almacen');
    a.textContent = e.almacen_texto;
    a.className = 'almacen' + (e.almacen === 1 ? ' mov' : e.almacen === 2 ? ' alarma' : '');
    $('btn-alarma').textContent = e.almacen === 2 ? 'Reponer la alarma' : 'Poner alarma';
    if (e.accion) {
      $('movimiento').hidden = false;
      $('mov-texto').textContent = (e.accion.tipo === 'traer' ? 'Trayendo la bandeja ' : 'Guardando la bandeja ') +
        (e.accion.bandeja == null ? '' : e.accion.bandeja + ' ') + (e.accion.tipo === 'traer' ? 'a' : 'de') + ' la boca ' + e.accion.boca +
        ' (' + Math.round(e.accion.progreso * 100) + ' %)';
      $('mov-barra').style.width = Math.round(e.accion.progreso * 100) + '%';
    } else {
      $('movimiento').hidden = true;
    }
    var activo = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.foco : null;
    poner('bocas', e.bocas.map(function (b) {
      var chips = [
        ['Modo ' + (b.modo_pc ? 'PC' : 'PLC'), b.modo_pc],
        ['Orden pendiente' + (b.orden_pendiente ? ' (bandeja ' + b.bandeja_pedida + ')' : ''), b.orden_pendiente],
        ['Guardado pendiente', b.guardado_pendiente],
        ['Validar sin leer', b.validacion]
      ].map(function (c) { return '<span class="chip' + (c[1] ? ' si' : '') + '">' + esc(c[0]) + '</span>'; }).join('');
      return '<section class="panel boca"><div class="fila entre"><div class="fila"><h2>Boca ' + b.boca +
        '</h2>' + chips + '</div><div class="fila"><button type="button" data-foco="modo' + b.boca + '" data-accion="modo" data-boca="' + b.boca +
        '" data-activo="' + (b.modo_pc ? 0 : 1) + '">Pasar a modo ' + (b.modo_pc ? 'PLC' : 'PC') +
        '</button><button type="button" class="validar" data-foco="validar' + b.boca + '" data-accion="validar" data-boca="' + b.boca +
        '">Validar</button></div></div><div class="estaciones">' +
        b.estaciones.map(function (est) { return estacionHtml(est, e.con_mapa); }).join('') + '</div>' +
        (e.con_mapa ? '' : '<p class="aviso">Sin mapa de compartimentos: correr el simulador con --equipo &lt;código&gt; para ver cuál se enciende.</p>') +
        '</section>';
    }).join(''), activo);
    poner('historial', e.historial.map(function (h) {
      return '<li><time>' + esc(h.hora) + '</time><span class="quien ' + esc(h.quien) + '">' + esc(h.quien) + '</span><span>' + esc(h.texto) + '</span></li>';
    }).join('') || '<li><span></span><span></span><span class="aviso">Todavía no pasó nada.</span></li>');
    poner('registros', e.registros.map(function (v, i) {
      return '<tr' + (v ? ' class="nz"' : '') + '><td>' + i + '</td><td>' + esc(e.nombres_registros[i]) + '</td><td>' + v + '</td></tr>';
    }).join(''));
  }

  // Solo reemplaza lo que cambió: así un clic no cae en un botón recién reemplazado y se conserva el foco.
  var previo = {};
  function poner(id, html, foco) {
    if (previo[id] === html) return;
    previo[id] = html;
    $(id).innerHTML = html;
    if (foco) { var b = document.querySelector('[data-foco="' + foco + '"]'); if (b) b.focus(); }
  }

  document.addEventListener('click', function (ev) {
    var b = ev.target.closest('button');
    if (!b) return;
    if (b.id === 'btn-alarma') return accion({accion: ultimo && ultimo.almacen === 2 ? 'reponer' : 'alarma'});
    if (b.dataset.accion) accion({accion: b.dataset.accion, boca: Number(b.dataset.boca), activo: b.dataset.activo === '1'});
  });

  function consultar() {
    fetch('/estado').then(function (r) { return r.json(); })
      .then(function (e) { pintar(e); if ($('error').textContent === 'Se cortó el simulador.') $('error').textContent = ''; })
      .catch(function () { $('error').textContent = 'Se cortó el simulador.'; })
      .finally(function () { setTimeout(consultar, 500); });
  }
  consultar();
})();
</script>
</body>
</html>
"""
