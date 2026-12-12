$(document).ready(function() {
    var tablaCategorias = $('#tablaCategorias').DataTable({
        "paging": false,                    // todas las filas en el cuerpo; el scroll lo maneja la grilla
        "scrollY": "calc(100vh - 300px)",   // cuerpo con scroll vertical; el header queda fijo
        "scrollX": true,
        "scrollCollapse": true,
        "autoWidth": false,
        "language": DataTablesEs
    });
    // En m?vil el ancho cambia (rotaci?n / barra de direcciones): reajustar columnas.
    $(window).on('resize orientationchange', function() {
        tablaCategorias.columns.adjust();
    });
    setTimeout(function() { tablaCategorias.columns.adjust(); }, 0);
});

function openModal() {
    $('#formCategorias')[0].reset();
    $('#form_id_cat').val('');
    $('#form_activo').val('1');   // una categoría nueva se propone Activa
    $('#modalTitle').text('Nueva Categoría');
    $('#modalCategorias').css('display', 'flex').hide().fadeIn(150);
}

function closeModal() { $('#modalCategorias').fadeOut(150); }

function editCategoria(data) {
    openModal();
    $('#modalTitle').text('Editar: ' + data.nombre);
    $('#form_id_cat').val(data.id_categoria);
    $('#form_codigo').val(data.codigo);
    $('#form_nombre').val(data.nombre);
    $('#form_desc').val(data.descripcion);
    $('#form_activo').val(data.activo ? '1' : '0');
}