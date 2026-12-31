"""Valida los reportes PBIP antes de desplegarlos.

Errores (detienen el despliegue):
  - Archivos de datos versionados (cache.abf, .pbix, localSettings.json).
  - JSON dañado en el reporte o en los archivos del modelo.
  - Falta .platform o definition.pbir, o el reporte apunta a un modelo que no existe.
  - Visuales, páginas o filtros que usan tablas, columnas o medidas que no existen en el modelo.
Avisos (no detienen):
  - Marcadores que usan campos que no existen.

Uso: REPORTES="Reporte_A,Reporte_B" python deploy/validar.py   (vacío o "todos" = todos)
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "reportes"
PROHIBIDOS = re.compile(r"(^|/)(cache\.abf|localSettings\.json)$|\.(pbix|abf)$", re.I)
LINEA_OBJ = re.compile(r"^(\t| {4})(column|measure|hierarchy)\s+(.*)$")
LINEA_TABLA = re.compile(r"^table\s+(.*)$")

errores, avisos = [], []


def nombre_tmdl(texto):
    """Nombre de un objeto TMDL: 'con espacios' o sin_comillas, hasta ' =' o fin de línea."""
    texto = texto.strip()
    if texto.startswith("'"):
        i, nombre = 1, ""
        while i < len(texto):
            if texto[i] == "'":
                if i + 1 < len(texto) and texto[i + 1] == "'":
                    nombre += "'"
                    i += 2
                    continue
                break
            nombre += texto[i]
            i += 1
        return nombre
    return re.split(r"\s*=", texto, maxsplit=1)[0].strip()


def leer_modelo(carpeta_modelo):
    """{tabla_minúsculas: {'columnas': set, 'medidas': set, 'jerarquias': set}} desde TMDL."""
    modelo = {}
    for archivo in sorted((carpeta_modelo / "definition" / "tables").glob("*.tmdl")):
        tabla = None
        for linea in archivo.read_text(encoding="utf-8-sig").splitlines():
            m = LINEA_TABLA.match(linea)
            if m:
                tabla = nombre_tmdl(m.group(1)).lower()
                modelo.setdefault(tabla, {"columnas": set(), "medidas": set(), "jerarquias": set()})
                continue
            m = LINEA_OBJ.match(linea)
            if m and tabla:
                clave = {"column": "columnas", "measure": "medidas", "hierarchy": "jerarquias"}[m.group(2)]
                modelo[tabla][clave].add(nombre_tmdl(m.group(3)).lower())
    return modelo


def medidas_de_reporte(carpeta_reporte, modelo):
    """Agrega las medidas definidas en el reporte (reportExtensions.json)."""
    ext = carpeta_reporte / "definition" / "reportExtensions.json"
    if not ext.exists():
        return
    datos = json.loads(ext.read_text(encoding="utf-8-sig"))
    for ent in datos.get("entities", []):
        t = modelo.setdefault(ent["name"].lower(), {"columnas": set(), "medidas": set(), "jerarquias": set()})
        for med in ent.get("measures", []):
            t["medidas"].add(med["name"].lower())


def entidad(expr, alias):
    """Tabla a la que apunta un SourceRef (directo o por alias de un 'From')."""
    ref = (expr or {}).get("SourceRef")
    if not isinstance(ref, dict):
        return None
    if "Entity" in ref:
        return ref["Entity"]
    return alias.get(ref.get("Source"))


def buscar_refs(nodo, alias, salida):
    """Recorre el JSON y junta (tipo, tabla, campo) de cada referencia al modelo."""
    if isinstance(nodo, dict):
        if isinstance(nodo.get("From"), list):
            alias = dict(alias)
            for f in nodo["From"]:
                if isinstance(f, dict) and "Name" in f and "Entity" in f:
                    alias[f["Name"]] = f["Entity"]
        for tipo in ("Column", "Measure"):
            obj = nodo.get(tipo)
            if isinstance(obj, dict) and "Property" in obj:
                t = entidad(obj.get("Expression"), alias)
                if t:
                    salida.append((tipo, t, obj["Property"]))
        pvs = nodo.get("PropertyVariationSource")
        if isinstance(pvs, dict) and "Property" in pvs:
            t = entidad(pvs.get("Expression"), alias)
            if t:
                salida.append(("Column", t, pvs["Property"]))
        jer = nodo.get("Hierarchy")
        if isinstance(jer, dict) and "Hierarchy" in jer:
            t = entidad(jer.get("Expression"), alias)
            if t:
                salida.append(("Hierarchy", t, jer["Hierarchy"]))
        for valor in nodo.values():
            buscar_refs(valor, alias, salida)
    elif isinstance(nodo, list):
        for valor in nodo:
            buscar_refs(valor, alias, salida)


def faltante(modelo, tipo, tabla, campo):
    t = modelo.get(tabla.lower())
    if t is None:
        return f"la tabla '{tabla}' no existe"
    c = campo.lower()
    if tipo == "Measure" and c not in t["medidas"]:
        return f"la medida {tabla}[{campo}] no existe"
    if tipo == "Column" and c not in t["columnas"] and c not in t["medidas"]:
        return f"la columna {tabla}[{campo}] no existe"
    if tipo == "Hierarchy" and c not in t["jerarquias"]:
        return f"la jerarquía {tabla}[{campo}] no existe"
    return None


def cargar_json(ruta, rep):
    try:
        return json.loads(ruta.read_text(encoding="utf-8-sig"))
    except Exception as e:  # noqa: BLE001
        errores.append(f"{rep}: JSON dañado en {ruta.relative_to(CARPETA)} ({e})")
        return None


def nombre_visual(datos):
    v = (datos or {}).get("visual", {})
    titulo = ""
    try:
        titulo = v["visualContainerObjects"]["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"].strip("'")
    except (KeyError, IndexError, TypeError):
        pass
    return f"{v.get('visualType', 'visual')}" + (f" '{titulo}'" if titulo else "")


def validar_reporte(rep):
    carpeta = CARPETA / f"{rep}.Report"
    previos = len(errores)
    if not carpeta.is_dir():
        errores.append(f"{rep}: no existe la carpeta reportes/{rep}.Report")
        return
    for f in (".platform", "definition.pbir"):
        if not (carpeta / f).exists():
            errores.append(f"{rep}: falta {rep}.Report/{f}")
    for ruta in carpeta.rglob("*"):
        if ruta.suffix.lower() in (".json", ".pbir", ".platform") and ruta.is_file() and ".pbi" not in ruta.parts:
            cargar_json(ruta, rep)
    if len(errores) > previos:
        return

    pbir = cargar_json(carpeta / "definition.pbir", rep) or {}
    ref = pbir.get("datasetReference", {})
    if "byPath" not in ref:
        avisos.append(f"{rep}: el reporte usa una conexión directa al servicio; no se revisan los campos")
        return
    carpeta_modelo = (carpeta / ref["byPath"]["path"]).resolve()
    if not (carpeta_modelo / "definition" / "tables").is_dir():
        errores.append(f"{rep}: el reporte apunta a '{ref['byPath']['path']}', que no existe")
        return
    for f in (".platform", "definition.pbism"):
        if (carpeta_modelo / f).exists():
            cargar_json(carpeta_modelo / f, rep)

    modelo = leer_modelo(carpeta_modelo)
    medidas_de_reporte(carpeta, modelo)
    definicion = carpeta / "definition"

    def revisar(ruta, donde, lista):
        datos = cargar_json(ruta, rep)
        refs = []
        buscar_refs(datos, {}, refs)
        for tipo, tabla, campo in sorted(set(refs)):
            motivo = faltante(modelo, tipo, tabla, campo)
            if motivo:
                lista.append(f"{rep}: {donde(datos)}: {motivo}")

    if (definicion / "report.json").exists():
        revisar(definicion / "report.json", lambda d: "filtros del reporte", errores)
    for pagina in sorted((definicion / "pages").glob("*/page.json")):
        nom_pag = (cargar_json(pagina, rep) or {}).get("displayName", pagina.parent.name)
        revisar(pagina, lambda d, n=nom_pag: f"página '{n}' (filtros)", errores)
        for visual in sorted(pagina.parent.glob("visuals/*/visual.json")):
            revisar(visual, lambda d, n=nom_pag: f"página '{n}', {nombre_visual(d)}", errores)
    for marcador in sorted((definicion / "bookmarks").glob("*.bookmark.json")):
        revisar(marcador, lambda d: f"marcador '{(d or {}).get('displayName', '?')}'", avisos)


def main():
    seleccion = os.environ.get("REPORTES", "").strip()
    todos = sorted(p.name[: -len(".Report")] for p in CARPETA.glob("*.Report") if p.is_dir())
    reportes = todos if seleccion in ("", "todos") else [r.strip() for r in seleccion.split(",") if r.strip()]

    archivos = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True).stdout.splitlines()
    for f in archivos:
        if PROHIBIDOS.search(f):
            errores.append(f"Archivo de datos en el repositorio (no debe subirse): {f}")

    for rep in reportes:
        print(f"Validando {rep}...")
        validar_reporte(rep)

    for a in avisos:
        print(f"AVISO: {a}")
    for e in errores:
        print(f"ERROR: {e}")

    resumen = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumen:
        with open(resumen, "a", encoding="utf-8") as f:
            f.write(f"### Validación: {'❌ con errores' if errores else '✅ correcta'}\n\n")
            f.write(f"Reportes: {', '.join(reportes) or '(ninguno)'}\n\n")
            for e in errores[:100]:
                f.write(f"- ❌ {e}\n")
            for a in avisos[:50]:
                f.write(f"- ⚠️ {a}\n")
    salida = os.environ.get("GITHUB_OUTPUT")
    if salida:
        with open(salida, "a", encoding="utf-8") as f:
            f.write("errores<<FIN_ERRORES\n" + "\n".join(errores[:40]) + "\nFIN_ERRORES\n")

    print(f"Resultado: {len(errores)} errores, {len(avisos)} avisos en {len(reportes)} reporte(s)")
    sys.exit(1 if errores else 0)


if __name__ == "__main__":
    main()
