$(document).ready(function() {
    $('#tablaUbicaciones').DataTable({
        scrollY: "calc(100vh - 490px)",
        scrollX: true,
        scrollCollapse: true,
        pageLength: 15,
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

    // Antes de enviar: los campos deshabilitados no se postean; para recepción
    // forzamos entrada=on y valores vacíos/0 en picking/coordenadas.
    $('#formUbicaciones').on('submit', function() {
        if (esTipoRecepcion()) {
            $('#form_entrada').prop('disabled', false).prop('checked', true);
            $('#form_salida').prop('disabled', false).prop('checked', false);
            $('#form_orden_picking').prop('disabled', false).val(0);
            ['#form_coorA', '#form_coorB', '#form_coorC', '#form_coorD'].forEach(function(sel) {
                $(sel).prop('disabled', false).val('');
            });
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

// Un tipo "Recepción" (operacion R) siempre es de entrada y no usa picking ni coordenadas.
function esTipoRecepcion() {
    var op = $('#form_tipo option:selected').data('operacion');
    return String(op || '').toUpperCase() === 'R';
}

function aplicarReglasTipoUbicacion() {
    var recepcion = esTipoRecepcion();

    // Entrada/Salida: recepción => siempre Entrada, Salida desmarcada y deshabilitada.
    if (recepcion) {
        $('#form_entrada').prop('checked', true).prop('disabled', true);
        $('#form_salida').prop('checked', false).prop('disabled', true);
    } else {
        $('#form_entrada').prop('disabled', false);
        $('#form_salida').prop('disabled', false);
    }

    // Orden de picking y coordenadas: no aplican a recepción (se deshabilitan).
    $('#form_orden_picking').prop('disabled', recepcion);
    if (recepcion) $('#form_orden_picking').val(0);
    ['#form_coorA', '#form_coorB', '#form_coorC', '#form_coorD'].forEach(function(sel) {
        $(sel).prop('disabled', recepcion);
        if (recepcion) $(sel).val('');
    });

    // Feedback visual de los campos que no aplican.
    $('#form_orden_picking').closest('.form-group').toggleClass('campos-deshabilitados', recepcion);
    $('#grupo-picking-coordenadas').toggleClass('campos-deshabilitados', recepcion);
}

function openModal() {
    $('#formUbicaciones')[0].reset();
    $('#form_id').val('');
    $('#form_activo').val('1');   // una ubicación nueva se propone Activa
    mostrarZonasInactivas(null);
    $('#modalTitle').text('Nueva ubicación');
    $('#form_codigo').prop('readonly', false);
    $('#form_entrada').prop('checked', true).prop('disabled', false);
    $('#form_salida').prop('checked', true).prop('disabled', false);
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
    $('#form_activo').val(data.activo ? '1' : '0');
    $('#form_orden_picking').val(data.orden_picking ?? 0);
    $('#form_coorA').val(data.coordenadaA);
    $('#form_coorB').val(data.coordenadaB);
    $('#form_coorC').val(data.coordenadaC);
    $('#form_coorD').val(data.coordenadaD);
    $('#form_capacidad').val(data.capacidad_maxima);
    $('#form_entrada').prop('checked', data.disponible_entrada == 1);
    $('#form_salida').prop('checked', data.disponible_salida == 1);
    aplicarReglasTipoUbicacion();
}
