"""Despliega a Power BI solo los reportes indicados en REPORTES.

Variables de entorno (en GitHub van como Secrets):
  AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET, WORKSPACE_ID
  REPORTES     nombres separados por coma (los deja cambios.py); vacío = nada que desplegar
  ITEM_TYPES   opcional: "Report" (por defecto) o "Report,SemanticModel"
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

PERMITIDOS = {"Report", "SemanticModel"}
CARPETA = Path(__file__).resolve().parent.parent / "reportes"


def requerida(nombre):
    valor = os.environ.get(nombre, "").strip()
    if not valor:
        sys.exit(f"ERROR: falta la variable {nombre}")
    return valor


def preparar(reportes, destino):
    """Copia cada <rep>.Report y el modelo al que apunta (el reporte lo necesita para enlazarse)."""
    for rep in reportes:
        origen = CARPETA / f"{rep}.Report"
        if not origen.is_dir():
            sys.exit(f"ERROR: no existe reportes/{rep}.Report")
        shutil.copytree(origen, destino / origen.name, ignore=shutil.ignore_patterns(".pbi"))
        pbir = json.loads((origen / "definition.pbir").read_text(encoding="utf-8-sig"))
        ruta = pbir.get("datasetReference", {}).get("byPath", {}).get("path")
        if ruta:
            modelo = (origen / ruta).resolve()
            if not (destino / modelo.name).exists():
                shutil.copytree(modelo, destino / modelo.name, ignore=shutil.ignore_patterns(".pbi"))


def main():
    reportes = [r.strip() for r in os.environ.get("REPORTES", "").split(",") if r.strip()]
    if not reportes:
        print("No hay reportes que desplegar")
        return
    tipos = [t.strip() for t in os.environ.get("ITEM_TYPES", "Report").split(",") if t.strip()]
    if not tipos or set(tipos) - PERMITIDOS:
        sys.exit(f"ERROR: ITEM_TYPES no valido: {tipos}. Use Report o Report,SemanticModel")

    from azure.identity import ClientSecretCredential
    from fabric_cicd import FabricWorkspace, publish_all_items

    credencial = ClientSecretCredential(
        tenant_id=requerida("AZURE_TENANT_ID"),
        client_id=requerida("AZURE_CLIENT_ID"),
        client_secret=requerida("AZURE_CLIENT_SECRET"),
    )
    with tempfile.TemporaryDirectory() as tmp:
        destino = Path(tmp)
        preparar(reportes, destino)
        print(f"Desplegando {tipos}: {', '.join(reportes)}")
        area = FabricWorkspace(
            workspace_id=requerida("WORKSPACE_ID"),
            repository_directory=str(destino),
            item_type_in_scope=tipos,
            token_credential=credencial,
        )
        # Solo publica/actualiza. NO se usa unpublish_all_orphan_items:
        # borraría del área de trabajo todo lo que no esté en esta carpeta.
        publish_all_items(area)
    print("Despliegue terminado")


if __name__ == "__main__":
    main()
