"""Decide qué reportes desplegar y lo deja en la salida 'reportes' (separados por coma).

- push: solo los reportes cuya carpeta <Nombre>.Report cambió entre el commit anterior y el actual.
  Si no se puede comparar (primer push o historial reescrito), toma todos.
- workflow_dispatch: lo que se escriba en la entrada (nombres separados por coma, o "todos").
Los cambios solo en <Nombre>.SemanticModel, deploy/ o README no despliegan nada.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CARPETA = RAIZ / "reportes"
CERO = re.compile(r"^0*$")


def git(*args):
    r = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True)
    return r.returncode, r.stdout


def main():
    existentes = sorted(p.name[: -len(".Report")] for p in CARPETA.glob("*.Report") if p.is_dir())
    evento = os.environ.get("EVENTO", "")
    antes = os.environ.get("ANTES", "").strip()
    despues = os.environ.get("DESPUES", "HEAD").strip()

    if evento == "workflow_dispatch":
        entrada = os.environ.get("ENTRADA", "todos").strip()
        if entrada.lower() in ("", "todos"):
            elegidos = existentes
        else:
            elegidos = [r.strip() for r in entrada.split(",") if r.strip()]
            desconocidos = [r for r in elegidos if r not in existentes]
            if desconocidos:
                sys.exit(f"ERROR: no existen en reportes/: {', '.join(desconocidos)}. Disponibles: {', '.join(existentes)}")
    elif not antes or CERO.match(antes) or git("cat-file", "-e", f"{antes}^{{commit}}")[0] != 0:
        print("No hay commit anterior con qué comparar: se toman todos los reportes")
        elegidos = existentes
    else:
        codigo, salida = git("diff", "--name-only", antes, despues, "--", "reportes/")
        if codigo != 0:
            sys.exit("ERROR: no se pudo comparar con el commit anterior")
        cambiados = set()
        for ruta in salida.splitlines():
            m = re.match(r"^reportes/([^/]+)\.Report/", ruta)
            if m:
                cambiados.add(m.group(1))
        elegidos = [r for r in existentes if r in cambiados]  # los borrados no se despliegan

    lista = ",".join(elegidos)
    print(f"Reportes a desplegar: {lista or '(ninguno)'}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"reportes={lista}\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(f"### Reportes a desplegar\n\n{lista.replace(',', ', ') or '(ninguno: no cambió ningún reporte)'}\n\n")


if __name__ == "__main__":
    main()
