$(document).ready(function() {
    var tablaTipos = $('#tablaTipos').DataTable({
        "pageLength": 10,
        "scrollX": true,
        "autoWidth": false,
        "language": DataTablesEs
    });

    // En m?vil el ancho cambia (rotaci?n / barra de direcciones): reajustar columnas.
    $(window).on('resize orientationchange', function() {
        tablaTipos.columns.adjust();
    });
    setTimeout(function() { tablaTipos.columns.adjust(); }, 0);
});

function openModal() {
    $('#formTipos')[0].reset();
    $('#form_id').val('');
    $('#form_soporte_picking').prop('checked', false);
    $('#form_operacion').val('');
    $('#modalTitle').text('Nuevo Tipo');
    $('#modalTipos').css('display', 'flex').hide().fadeIn(150);
}

function closeModal() {
    $('#modalTipos').fadeOut(150);
}

function editTipo(data) {
    openModal();
    $('#modalTitle').text('Editar: ' + data.descripcion);
    $('#form_id').val(data.id);
    $('#form_descipcion').val(data.descripcion);
    $('#form_soporte_picking').prop('checked', data.soporte_picking == 1);
    $('#form_operacion').val(data.operacion || '');
}
