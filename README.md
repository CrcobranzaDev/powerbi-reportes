# Reportes Power BI: despliegue automático desde GitHub

Cada `git push` a `main` valida los reportes que cambiaron y, si están bien, los publica en el área de trabajo **CR Cobranzas** de Power BI (Premium). No hace falta abrir el servicio ni publicar a mano desde Desktop.

## Qué se despliega y qué no

| Elemento | En cada push | Manual (Actions → Run workflow) |
|---|---|---|
| Reporte (`*.Report`: páginas, visuales, marcadores) | Sí, solo los que cambiaron | Sí, los que se indiquen o `todos` |
| Modelo (`*.SemanticModel`: tablas, medidas, Power Query) | **No** | Solo con la opción `Report,SemanticModel` |

Los modelos **no** se despliegan porque usan **actualización incremental** (RangeStart/RangeEnd): reemplazar el modelo puede borrar las particiones y obligar a recargar todo el histórico. Los cambios de modelo se siguen publicando desde Desktop. La actualización programada, el gateway y los datos del servicio no se tocan.

## Estructura del repositorio

```
powerbi-reportes/
├── .github/workflows/deploy-pbi.yml   la Action (Validar → Desplegar)
├── deploy/
│   ├── cambios.py                     decide qué reportes cambiaron en el push
│   ├── validar.py                     revisa que los reportes no estén rotos
│   ├── deploy.py                      publica esos reportes con fabric-cicd
│   └── requirements.txt
├── reportes/
│   ├── Reporte_BFBT1.Report/          reporte (PBIR)
│   ├── Reporte_BFBT1.SemanticModel/   modelo (TMDL)
│   ├── Reporte_BFBT1.pbip             el archivo que se abre en Desktop
│   └── ...                            un trío de estos por reporte
└── .gitignore                         excluye datos (cache.abf) y .pbix
```

## Cómo funciona la Action

| Paso | Qué hace |
|---|---|
| **Validar** | 1. Detecta qué carpetas `*.Report` cambiaron respecto al push anterior.<br>2. Revisa que no se suban datos (`cache.abf`, `.pbix`, `localSettings.json`).<br>3. Revisa que ningún archivo JSON esté dañado y que el reporte apunte a su modelo.<br>4. Revisa que ningún visual, página o filtro use tablas, columnas o medidas que no existan en el modelo.<br>Si hay errores, **no se despliega nada**. Los campos inexistentes en marcadores salen solo como aviso. |
| **Desplegar** | Publica **solo los reportes que cambiaron**, en el mismo lugar (mismo ID, enlace, permisos y aplicación). Si el push no cambió ningún reporte (solo README, scripts o modelo), se omite. |

El resultado y los errores se ven en la pestaña **Actions**: al abrir una ejecución, el resumen muestra los reportes desplegados y, si falló la validación, la página y el visual con el problema. Si una ejecución falla, GitHub envía un correo a la cuenta que hizo el push.

## Uso diario

1. Abrir `reportes\<Reporte>.pbip` en Desktop, hacer los cambios y guardar (Ctrl+S).
2. En la terminal (Git Bash), desde la carpeta del repositorio:
   ```bash
   git add .
   git commit -m "qué cambió"
   git push
   ```
3. Revisar en **Actions** que termine en verde (1 a 2 minutos).

## Agregar un reporte nuevo

1. Abrir el `.pbix` en Desktop → **Archivo → Guardar como** → tipo **Proyecto de Power BI (*.pbip)** → carpeta `reportes\`, con **el mismo nombre que tiene en CR Cobranzas** (la Action busca el reporte y su modelo por nombre).
2. Confirmar que el modelo de ese reporte ya está publicado en CR Cobranzas con ese nombre.
3. Cerrar Desktop y revisar con `git status` que no aparezcan `cache.abf` ni `.pbix`.
4. `git add .` → `git commit -m "Agrega <Reporte>"` → `git push`. Solo se valida y despliega ese reporte.

Si en Desktop no aparece el tipo `.pbip`: **Archivo → Opciones → Características en versión preliminar** → activar "Guardar como proyecto de Power BI", "Almacenar el modelo semántico con formato TMDL" y "Almacenar reportes con formato PBIR".

## Despliegue manual

**Actions → Desplegar reportes Power BI → Run workflow**:
- **Reportes**: nombres separados por coma (ej. `Reporte_BFBT1,Reporte_SANT`) o `todos`.
- **Qué desplegar**: `Report` (normal). `Report,SemanticModel` solo para modelos **sin** actualización incremental y después de probarlo.

Sirve para republicar sin hacer cambios, o después de modificar los scripts de `deploy/`.

## Configuración (ya realizada)

Referencia por si hay que rehacerla o revisarla:

| Dónde | Qué está configurado |
|---|---|
| Microsoft Entra ID → Registros de aplicaciones | Aplicación **`github-deploy-pbi`** con un secreto de cliente (vence a los 12 meses) |
| Power BI → Portal de administración → Configuración de inquilinos | "Las entidades de servicio pueden llamar a las API públicas de Fabric": habilitado |
| Power BI → CR Cobranzas → Administrar acceso | `github-deploy-pbi` como **Miembro** |
| GitHub → Settings → Secrets and variables → Actions | `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `WORKSPACE_ID` |
| GitHub → Settings → Collaborators | Cuentas con permiso para hacer push |

### Renovar el secreto (cada 12 meses)

1. Entra ID → Registros de aplicaciones → `github-deploy-pbi` → **Certificados y secretos → Nuevo secreto de cliente**.
2. Copiar la columna **Valor** (no el "Id. de secreto").
3. GitHub → Settings → Secrets → `AZURE_CLIENT_SECRET` → **Update** → pegar.
4. Borrar el secreto antiguo en Entra.

## Solución de problemas

| Error en Actions | Causa | Solución |
|---|---|---|
| Validar: `la medida/columna ... no existe` | Un visual usa un campo que se borró o renombró en el modelo | Corregir el visual en Desktop o restaurar el campo |
| Validar: `Archivo de datos en el repositorio` | Se subió `cache.abf`, un `.pbix` o `localSettings.json` | `git rm --cached <archivo>` y volver a hacer push |
| Validar: `no existen en reportes/` | Nombre mal escrito en el despliegue manual | Usar el nombre exacto de la carpeta sin `.Report` |
| Desplegar: `AADSTS7000215` / `invalid client secret` | Secreto vencido o mal copiado | Renovar el secreto (ver arriba) |
| Desplegar: `401` / `403` / `Unauthorized` | La aplicación perdió acceso al área de trabajo o la opción del portal se desactivó | Revisar la tabla de configuración |
| `Permission ... denied` al hacer push | La cuenta de GitHub no es colaboradora del repositorio | Agregarla en Settings → Collaborators |

## Reglas

- **El repositorio es la fuente oficial** de los reportes que están en él. No publicar esos reportes desde un `.pbix` antiguo: se pisarían los cambios.
- **No subir datos**: el `.gitignore` excluye `cache.abf` y `.pbix`; revisar `git status` antes de cada commit.
- **Los secretos** solo van en GitHub Secrets. Nunca en archivos, commits ni chats.
- **No se borra nada**: los scripts solo publican y actualizan; un reporte quitado del repositorio sigue en el servicio.
- **Renombrar** un reporte o modelo en el servicio o en el PBIP crea uno nuevo; si se hace, cambiar ambos al mismo nombre.
- **Respaldo**: antes de un cambio grande, descargar el reporte desde el servicio (Archivo → Descargar este archivo).
