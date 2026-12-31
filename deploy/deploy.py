"""Despliega los elementos PBIP de la carpeta reportes/ a un área de trabajo de Power BI.

Variables de entorno (en GitHub van como Secrets):
  AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET, WORKSPACE_ID
  ITEM_TYPES   opcional: "Report" (por defecto) o "Report,SemanticModel"
"""
import os
import sys

from azure.identity import ClientSecretCredential
from fabric_cicd import FabricWorkspace, publish_all_items

PERMITIDOS = {"Report", "SemanticModel"}


def requerida(nombre):
    valor = os.environ.get(nombre, "").strip()
    if not valor:
        sys.exit(f"ERROR: falta la variable {nombre}")
    return valor


def main():
    tipos = [t.strip() for t in os.environ.get("ITEM_TYPES", "Report").split(",") if t.strip()]
    invalidos = set(tipos) - PERMITIDOS
    if not tipos or invalidos:
        sys.exit(f"ERROR: ITEM_TYPES no valido: {tipos}. Use Report o Report,SemanticModel")

    credencial = ClientSecretCredential(
        tenant_id=requerida("AZURE_TENANT_ID"),
        client_id=requerida("AZURE_CLIENT_ID"),
        client_secret=requerida("AZURE_CLIENT_SECRET"),
    )
    carpeta = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "reportes"))
    print(f"Desplegando {tipos} desde {carpeta}")

    area = FabricWorkspace(
        workspace_id=requerida("WORKSPACE_ID"),
        repository_directory=carpeta,
        item_type_in_scope=tipos,
        token_credential=credencial,
    )
    # Solo publica/actualiza. NO se usa unpublish_all_orphan_items:
    # borraría del área de trabajo todo lo que no esté en el repo.
    publish_all_items(area)
    print("Despliegue terminado")


if __name__ == "__main__":
    main()
