$(document).ready(function() {
    $('#tablaUbicaciones').DataTable({
        scrollY: "calc(100vh - 490px)",
        scrollX: true,
        scrollCollapse: true,
        pageLength: 15,
        lengthMenu: [15, 25, 50, 100],
        language: {
            sProcessing:   "Procesando...",
            sLengthMenu:   "Mostrar _MENU_ registros",
            sZeroRecords:  "No se encontraron resultados",
            sEmptyTable:   "Ningún dato disponible",
            sInfo:         "Mostrando _START_ a _END_ de _TOTAL_ registros",
            sInfoEmpty:    "Mostrando 0 a 0 de 0 registros",
            sInfoFiltered: "(filtrado de _MAX_ registros totales)",
            sSearch:       "Buscar:",
            sLoadingRecords: "Cargando...",
            oPaginate: {
                sFirst:    "Primero",
                sLast:     "Último",
                sNext:     "Siguiente",
                sPrevious: "Anterior"
            }
        }
    });
    $('#form_tipo').on('change', function() {
        aplicarReglasTipoUbicacion();
    });

    $('#form_capacidad_ilimitada').on('change', function() {
        aplicarCapacidadIlimitada();
    });

    // Antes de enviar: los campos deshabilitados no se postean; para recepción (R)
    // y muelle (S) fijamos Entrada/Salida y vaciamos picking/coordenadas.
    $('#formUbicaciones').on('submit', function() {
        var op = operacionTipo();
        if (op === 'R' || op === 'S') {
            $('#form_entrada').prop('disabled', false).prop('checked', op === 'R');
            $('#form_salida').prop('disabled', false).prop('checked', op === 'S');
            $('#form_orden_picking').prop('disabled', false).val(0);
            ['#form_coorA', '#form_coorB', '#form_coorC', '#form_coorD'].forEach(function(sel) {
                $(sel).prop('disabled', false).val('');
            });
        }
        // Capacidad ilimitada se guarda como 0 (el campo deshabilitado no se postea).
        if ($('#form_capacidad_ilimitada').is(':checked')) {
            $('#form_capacidad').prop('disabled', false).val(0);
        }
    });
});

// Las zonas inactivas no se ofrecen, salvo la que la ubicación ya tiene (para no quitársela al editar)
function mostrarZonasInactivas(idZonaDeLaUbicacion) {
    $('#form_zona option[data-inactiva]').each(function() {
        var oculta = this.value != idZonaDeLaUbicacion;
        $(this).prop('hidden', oculta).prop('disabled', oculta);
    });
}

// Igual con los tipos de almacenamiento inactivos: solo se conserva el que la ubicación ya tiene
function mostrarTiposAlmacenamientoInactivos(idTipoDeLaUbicacion) {
    $('#form_tipo_almacenamiento option[data-inactivo]').each(function() {
        var oculta = this.value != idTipoDeLaUbicacion;
        $(this).prop('hidden', oculta).prop('disabled', oculta);
    });
}

// Operación del tipo elegido: R = recepción, S = muelle (salida), vacío = almacenamiento.
function operacionTipo() {
    var op = $('#form_tipo option:selected').data('operacion');
    return String(op || '').toUpperCase();
}

function aplicarReglasTipoUbicacion() {
    var op = operacionTipo();
    var esRecepcion = (op === 'R');
    var esMuelle = (op === 'S');
    var sinPicking = esRecepcion || esMuelle;

    // Recepción => siempre Entrada; muelle => siempre Salida. El otro queda fijo en No.
    if (esRecepcion) {
        $('#form_entrada').prop('checked', true).prop('disabled', true);
        $('#form_salida').prop('checked', false).prop('disabled', true);
    } else if (esMuelle) {
        $('#form_entrada').prop('checked', false).prop('disabled', true);
        $('#form_salida').prop('checked', true).prop('disabled', true);
    } else {
        $('#form_entrada').prop('disabled', false);
        $('#form_salida').prop('disabled', false);
    }

    // Orden de picking y coordenadas: no aplican a recepción ni a muelle (se deshabilitan).
    $('#form_orden_picking').prop('disabled', sinPicking);
    if (sinPicking) $('#form_orden_picking').val(0);
    ['#form_coorA', '#form_coorB', '#form_coorC', '#form_coorD'].forEach(function(sel) {
        $(sel).prop('disabled', sinPicking);
        if (sinPicking) $(sel).val('');
    });

    // Feedback visual de los campos que no aplican.
    $('#form_orden_picking').closest('.form-group').toggleClass('campos-deshabilitados', sinPicking);
    $('#grupo-picking-coordenadas').toggleClass('campos-deshabilitados', sinPicking);
}

// Capacidad ilimitada: 0 en la base. El campo numérico queda deshabilitado.
function aplicarCapacidadIlimitada() {
    var ilimitada = $('#form_capacidad_ilimitada').is(':checked');
    if (ilimitada) $('#form_capacidad').val(0);
    $('#form_capacidad').prop('disabled', ilimitada).toggleClass('campos-deshabilitados', ilimitada);
}

function openModal() {
    $('#formUbicaciones')[0].reset();
    $('#form_id').val('');
    $('#form_activo').val('1');   // una ubicación nueva se propone Activa
    mostrarZonasInactivas(null);
    mostrarTiposAlmacenamientoInactivos(null);
    $('#modalTitle').text('Nueva ubicación');
    $('#form_codigo').prop('readonly', false);
    $('#form_entrada').prop('checked', true).prop('disabled', false);
    $('#form_salida').prop('checked', true).prop('disabled', false);
    $('#form_capacidad_ilimitada').prop('checked', false);
    $('#form_capacidad').prop('disabled', false).val(0);
    aplicarCapacidadIlimitada();
    aplicarReglasTipoUbicacion();
    $('#modalUbicaciones').css('display', 'flex').hide().fadeIn(150);
}

function closeModal() {
    $('#modalUbicaciones').fadeOut(150);
}

function editUbicacion(data) {
    openModal();
    $('#modalTitle').text('Editar: ' + data.codigo);
    $('#form_id').val(data.id);
    $('#form_codigo').val(data.codigo).prop('readonly', true);
    $('#form_descipcion').val(data.descipcion);
    $('#form_tipo').val(data.tipoubicacion);
    mostrarZonasInactivas(data.id_zona);
    $('#form_zona').val(data.id_zona || '');
    mostrarTiposAlmacenamientoInactivos(data.id_tipo_almacenamiento);
    $('#form_tipo_almacenamiento').val(data.id_tipo_almacenamiento || '');
    $('#form_activo').val(data.activo ? '1' : '0');
    $('#form_orden_picking').val(data.orden_picking ?? 0);
    $('#form_coorA').val(data.coordenadaA);
    $('#form_coorB').val(data.coordenadaB);
    $('#form_coorC').val(data.coordenadaC);
    $('#form_coorD').val(data.coordenadaD);
    // Capacidad 0 = ilimitada: se muestra el tilde y el campo numérico deshabilitado.
    var ilimitada = !data.capacidad_maxima;
    $('#form_capacidad_ilimitada').prop('checked', ilimitada);
    $('#form_capacidad').val(ilimitada ? 0 : data.capacidad_maxima);
    aplicarCapacidadIlimitada();
    $('#form_peso_maximo').val(parseFloat(data.peso_maximo) || 0);
    $('#form_volumen_maximo').val(parseFloat(data.volumen_maximo) || 0);
    $('#form_entrada').prop('checked', data.disponible_entrada == 1);
    $('#form_salida').prop('checked', data.disponible_salida == 1);
    aplicarReglasTipoUbicacion();
}
