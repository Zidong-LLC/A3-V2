/* Carga de varios informes de una vez.
 *
 * El servidor lee el paciente, el propietario y la orden de cada PDF (app/datos_informe.py), y
 * del nombre del archivo si el PDF no los trae. Al elegir más de uno, los campos para
 * escribirlos a mano se cambian por UNA FILA POR ARCHIVO (`patient_name_0`, `owner_name_0`…),
 * vacía: lo que la persona escriba ahí manda sobre lo leído.
 */
(function () {
  function celda(nombre, indice, titulo) {
    var input = document.createElement("input");
    input.type = "text";
    input.className = "cell-input";
    input.name = nombre + "_" + indice;
    input.placeholder = "Se lee del PDF";
    input.setAttribute("aria-label", titulo);
    var td = document.createElement("td");
    td.appendChild(input);
    return td;
  }

  function armarFilas(form, archivos) {
    var tabla = form.querySelector(".upload-multi");
    tabla.innerHTML = "";
    if (archivos.length < 2) {
      tabla.hidden = true;
      apagarCamposSueltos(form, false);
      return;
    }

    // Plegada: con cien informes no tiene que parecer un formulario para llenar.
    var detalle = document.createElement("details");
    detalle.className = "analisis-lista";
    var titulo = document.createElement("summary");
    titulo.textContent = archivos.length + " informes. El paciente, el propietario y la orden se leen de" +
      " cada PDF. Tocá acá solo si hay que escribir alguno a mano.";
    detalle.appendChild(titulo);

    var tablaHtml = document.createElement("table");
    tablaHtml.innerHTML =
      "<thead><tr><th>Archivo</th><th>Paciente</th><th>Propietario</th><th>Nº de orden</th></tr></thead>";
    var cuerpo = document.createElement("tbody");
    for (var i = 0; i < archivos.length; i++) {
      var fila = document.createElement("tr");
      var nombreTd = document.createElement("td");
      nombreTd.className = "muted-text";
      nombreTd.textContent = archivos[i].name;
      fila.appendChild(nombreTd);
      fila.appendChild(celda("patient_name", i, "Paciente de " + archivos[i].name));
      fila.appendChild(celda("owner_name", i, "Propietario de " + archivos[i].name));
      fila.appendChild(celda("order_number", i, "Número de orden de " + archivos[i].name));
      cuerpo.appendChild(fila);
    }
    tablaHtml.appendChild(cuerpo);

    var envoltorio = document.createElement("div");
    envoltorio.className = "table-wrap";
    envoltorio.appendChild(tablaHtml);
    detalle.appendChild(envoltorio);
    tabla.appendChild(detalle);
    tabla.hidden = false;
    apagarCamposSueltos(form, true);
  }

  function apagarCamposSueltos(form, apagar) {
    var bloque = form.querySelector("[data-datos-a-mano]");
    if (!bloque) return;
    bloque.style.display = apagar ? "none" : "";
    bloque.querySelectorAll("input").forEach(function (campo) { campo.disabled = apagar; });
  }

  document.querySelectorAll("form.portal-upload-form").forEach(function (form) {
    var entrada = form.querySelector('input[type="file"][name="pdf"]');
    if (!entrada) return;
    entrada.multiple = true;
    if (!form.querySelector(".upload-multi")) {
      var contenedor = document.createElement("div");
      contenedor.className = "upload-multi";
      contenedor.hidden = true;
      entrada.closest(".form-grid").insertAdjacentElement("afterend", contenedor);
    }
    entrada.addEventListener("change", function () {
      armarFilas(form, Array.prototype.slice.call(entrada.files || []));
    });
  });
})();
