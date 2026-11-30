# Arma docs/entrega/Informe_Final.pdf
#
# El informe empieza con el documento de P1 (portada, anomalías,
# normalización, DER y respaldos) y le agrega al final las partes de
# seguridad, lógica de negocio y pruebas, que se escriben en Markdown.
# También vuelve a generar los PDF de docs/p3-logica.
#
# Necesita: pip install markdown pypdf
# y Microsoft Edge o Google Chrome instalado (se usa para pasar HTML a PDF).
#
# Uso:  python scripts/armar-informe.py

import os
import re
import subprocess
import tempfile

import markdown
from pypdf import PdfReader, PdfWriter

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(RAIZ, "docs")

# Lo que se agrega después del documento de P1. P1 llega hasta la sección 4.
SECCIONES = [
    (5, "p2-seguridad/matriz-rbac.md", "Control de acceso basado en roles (RBAC)"),
    (6, "p2-seguridad/arquitectura-rls.md", "Seguridad a nivel de fila (RLS)"),
    (7, "p3-logica/reportes.md", "Reportes"),
    (8, "p3-logica/transacciones.md", "Gestión de transacciones"),
    (9, "entrega/pruebas.md", "Pruebas funcionales"),
]

ESTILO = """
@page { size: Letter; margin: 2.5cm 2.5cm 2.2cm 2.5cm; }
body { font-family: Calibri, Arial, sans-serif; font-size: 11pt; line-height: 1.4; color: #111; }
h1 { font-size: 16pt; margin: 0 0 10px 0; }
h1.nueva { page-break-before: always; }
h2 { font-size: 13pt; margin-top: 18px; }
h3 { font-size: 11.5pt; }
table { border-collapse: collapse; margin: 8px 0 12px 0; font-size: 9.5pt; width: 100%; }
th, td { border: 1px solid #999; padding: 4px 6px; text-align: left; vertical-align: top; }
td:first-child { white-space: nowrap; }
th { background: #e8e8e8; }
tr { page-break-inside: avoid; }
code { font-family: Consolas, monospace; font-size: 9pt; background: #f3f3f3; padding: 0 2px; }
pre { background: #f3f3f3; border: 1px solid #ddd; padding: 8px; font-size: 9pt; white-space: pre-wrap; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
"""


def buscar_navegador():
    opciones = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for ruta in opciones:
        if os.path.exists(ruta):
            return ruta
    raise SystemExit("No se encontró Edge ni Chrome para generar el PDF.")


def md_a_html(texto):
    return markdown.markdown(texto, extensions=["tables", "fenced_code"])


def numerar(texto, numero, titulo):
    """Cambia el título del archivo por 'N. titulo' y numera los ## como N.1, N.2..."""
    lineas = texto.splitlines()
    salida = ["# %d. %s" % (numero, titulo)]
    sub = 0
    for linea in lineas:
        if linea.startswith("# "):
            continue
        if linea.startswith("## "):
            sub += 1
            linea = "## %d.%d %s" % (numero, sub, linea[3:])
        salida.append(linea)
    return "\n".join(salida)


def html_a_pdf(html, destino, navegador):
    with tempfile.TemporaryDirectory() as tmp:
        archivo = os.path.join(tmp, "pagina.html")
        with open(archivo, "w", encoding="utf-8") as f:
            f.write(html)
        subprocess.run([
            navegador, "--headless", "--disable-gpu", "--no-pdf-header-footer",
            "--print-to-pdf=" + destino, "file:///" + archivo.replace("\\", "/"),
        ], check=True, capture_output=True)


def pagina(cuerpo, titulo):
    return ("<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><title>%s</title>"
            "<style>%s</style></head><body>%s</body></html>") % (titulo, ESTILO, cuerpo)


def poner_numeros(ruta_pdf, desde):
    """Escribe 'Pág. N' abajo a la derecha, igual que el documento de P1."""
    from pypdf.generic import ContentStream, DictionaryObject, NameObject
    escritor = PdfWriter(clone_from=ruta_pdf)
    for i, hoja in enumerate(escritor.pages):
        texto = "Pág. %d" % (desde + i)
        x = float(hoja.mediabox.width) - 72 - 30
        y = 40
        # Se agrega la fuente Helvetica (viene en todo lector de PDF)
        recursos = hoja["/Resources"].get_object()
        if "/Font" not in recursos:
            recursos[NameObject("/Font")] = DictionaryObject()
        recursos["/Font"].get_object()[NameObject("/FNum")] = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
            NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
        })
        datos = ("q BT /FNum 10 Tf %.1f %.1f Td (%s) Tj ET Q" % (x, y, texto)).encode("cp1252")
        anterior = hoja.get_contents()
        nuevo = ContentStream(None, escritor)
        # Lo de antes va entre q y Q para que su escala no afecte el número
        nuevo.set_data(b"q\n" + (anterior.get_data() if anterior is not None else b"") + b"\nQ\n" + datos + b"\n")
        hoja.replace_contents(nuevo)
    return escritor


def main():
    navegador = buscar_navegador()
    salida_dir = os.path.join(DOCS, "entrega")
    os.makedirs(salida_dir, exist_ok=True)

    # 1) PDF de cada documento de P3, sueltos
    for nombre in ("reportes", "transacciones"):
        ruta_md = os.path.join(DOCS, "p3-logica", nombre + ".md")
        with open(ruta_md, encoding="utf-8") as f:
            cuerpo = md_a_html(f.read())
        html_a_pdf(pagina(cuerpo, nombre), os.path.join(DOCS, "p3-logica", nombre + ".pdf"), navegador)

    # 2) Las secciones 5 a 9 en un solo PDF
    partes = []
    for numero, ruta, titulo in SECCIONES:
        with open(os.path.join(DOCS, ruta), encoding="utf-8") as f:
            html = md_a_html(numerar(f.read(), numero, titulo))
        partes.append(html.replace("<h1>", "<h1 class='nueva'>", 1) if partes else html)
    with tempfile.TemporaryDirectory() as tmp:
        ruta_partes = os.path.join(tmp, "partes.pdf")
        html_a_pdf(pagina("\n".join(partes), "Informe"), ruta_partes, navegador)

        # 3) Se une con el documento de P1 y se numeran las páginas nuevas
        p1 = PdfReader(os.path.join(DOCS, "p1-modelo", "Modelo_y_respaldos_PIII.pdf"))
        numeradas = poner_numeros(ruta_partes, len(p1.pages) + 1)
        final = PdfWriter()
        for hoja in p1.pages:
            final.add_page(hoja)
        for hoja in numeradas.pages:
            final.add_page(hoja)
        destino = os.path.join(salida_dir, "Informe_Final.pdf")
        with open(destino, "wb") as f:
            final.write(f)
    print("Listo:", destino)


if __name__ == "__main__":
    main()
