# Piloto: despliegue de Power BI desde GitHub (BFBT1)

Al hacer `git push` a `main` con cambios en un reporte, una GitHub Action publica el reporte en el área de trabajo de Power BI (Premium) con un service principal, sin abrir Desktop ni publicar a mano.

## Qué se despliega y qué no

| Elemento | Push a main | Manual (Actions → Run workflow) |
|---|---|---|
| Reporte (`*.Report`: páginas, visuales, marcadores) | Sí, automático | Sí |
| Modelo (`*.SemanticModel`: tablas, medidas, M) | **No** | Solo con la opción `Report,SemanticModel` |

El modelo de BFBT1 usa **actualización incremental** (RangeStart/RangeEnd en Asignacion_Cab_SP, Asignacion_Det_SP, Fotogestion_General_SP y Pagos_General_SP). Si se reemplaza el modelo, se pueden perder las particiones y habría que recargar todo el histórico. Hasta probarlo en el área de prueba, los cambios de modelo se publican como hoy, desde Desktop.

## Estructura

```
PILOTO_GIT_BFBT1/
├── .github/workflows/deploy-pbi.yml   la Action
├── deploy/cambios.py                  decide qué reportes cambiaron en el push
├── deploy/validar.py                  revisa que los reportes no estén rotos
├── deploy/deploy.py                   publica solo esos reportes con fabric-cicd
├── deploy/notificar.py                envía el correo con el resultado
├── deploy/requirements.txt
├── reportes/
│   ├── Reporte_BFBT1.Report/          (lo genera Desktop al guardar como .pbip)
│   ├── Reporte_BFBT1.SemanticModel/
│   └── Reporte_BFBT1.pbip
└── .gitignore                         excluye datos (cache.abf) y .pbix
```

## Paso 1. Administrador (una sola vez)

1. **portal.azure.com → Microsoft Entra ID → Registros de aplicaciones → Nuevo registro** (ej. `github-deploy-pbi`).
   - Anotar el **Id. de aplicación (cliente)** y el **Id. de directorio (inquilino)**.
   - **Certificados y secretos → Nuevo secreto de cliente** → copiar el **Valor** (solo se muestra una vez).
   - Crear un **grupo de seguridad** (ej. `SG-PowerBI-Deploy`) y agregar la aplicación como miembro.
2. **app.powerbi.com → Configuración → Portal de administración → Configuración de inquilinos**:
   - "Las entidades de servicio pueden usar las API de Fabric" → habilitado para el grupo `SG-PowerBI-Deploy`.
3. **Portal de administración → Configuración de capacidad** → la capacidad Premium → **Punto de conexión XMLA: Lectura y escritura** (para desplegar el modelo más adelante).
4. **Gateway**: en *Administrar conexiones y puertas de enlace*, agregar la aplicación como usuario de las conexiones de BFBT1:
   - SQL Server `192.168.1.15` / `BD_CR_MAESTRA`
   - Carpeta compartida `\\192.168.1.9\supervisores\...` (Excel de METAS)

## Paso 2. Área de trabajo: CR Cobranzas (producción)

1. En **CR Cobranzas → Administrar acceso** → agregar la aplicación `github-deploy-pbi` como **Miembro**.
2. WORKSPACE_ID = GUID de la URL: `https://app.powerbi.com/groups/<WORKSPACE_ID>/...`
3. **Antes del primer despliegue**: descargar el reporte actual `Reporte_BFBT1` desde el servicio (Archivo → Descargar este archivo) como respaldo.
4. Desde el primer push, el repo es la fuente oficial de BFBT1: no volver a publicar BFBT1 desde un .pbix antiguo.

## Paso 3. Convertir BFBT1 a PBIP

1. En Desktop: **Archivo → Opciones → Características en versión preliminar**, revisar que estén activas (si aparecen):
   - "Guardar como proyecto de Power BI (.pbip)"
   - "Almacenar el modelo semántico con formato TMDL"
   - "Almacenar reportes con formato PBIR"
2. Abrir `D:\BI\V6\Term_Parciales\Reporte_BFBT1_FINAL.pbix`.
3. **Archivo → Guardar como** → tipo **Proyecto de Power BI (*.pbip)** → carpeta `D:\PBI EN CURSO\PILOTO_GIT_BFBT1\reportes\` → nombre **`Reporte_BFBT1`**.
   (El .pbix original no cambia.)
4. El modelo `Reporte_BFBT1` ya existe en CR Cobranzas (con su gateway y actualización programada), así que no hay que publicarlo.
   La Action busca el modelo y el reporte **por nombre** (`Reporte_BFBT1`): si se renombra en el servicio o en el PBIP, hay que cambiar ambos.

## Paso 4. Repositorio en GitHub

1. Crear un repositorio **privado** en GitHub (sin README).
2. **Settings → Secrets and variables → Actions → New repository secret**, uno por cada uno:
   `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `WORKSPACE_ID`
3. En la carpeta del piloto:
   ```
   git init -b main
   git add .
   git commit -m "Piloto BFBT1 en PBIP"
   git remote add origin https://github.com/<usuario>/<repo>.git
   git push -u origin main
   ```
4. Ver el resultado en la pestaña **Actions** del repositorio.

## Uso diario

1. Abrir `reportes\Reporte_BFBT1.pbip` en Desktop, hacer cambios y guardar (Ctrl+S).
2. `git add .` → `git commit -m "qué cambió"` → `git push`.
3. La Action publica el reporte en uno o dos minutos. Los datos no se tocan.

## Cómo funciona la Action (3 pasos)

| Paso | Qué hace |
|---|---|
| **Validar** | Detecta qué carpetas `*.Report` cambiaron en el push y las revisa: que no se suban datos (`cache.abf`, `.pbix`), que ningún JSON esté dañado y que ningún visual, página o filtro use tablas, columnas o medidas que no existan en el modelo. Si hay errores, **no se despliega nada**. Los campos inexistentes en marcadores salen solo como aviso. |
| **Desplegar** | Publica **solo los reportes que cambiaron**. Si el push no cambió ningún reporte (solo README, scripts o el modelo), no publica nada. |
| **Notificar por correo** | Envía el resultado (desplegado, falló la validación con la lista de errores, o falló el despliegue) con el enlace a la ejecución. Si no cambió ningún reporte, no envía nada. |

**Despliegue manual** (por ejemplo, para republicar todo): Actions → Desplegar reportes Power BI → Run workflow → escribir los nombres separados por coma, o `todos`.

## Agregar un reporte nuevo

1. En Desktop: Archivo → Guardar como → `.pbip` → carpeta `reportes\`, con **el mismo nombre que tiene en CR Cobranzas**.
2. Verificar que el modelo de ese reporte ya esté publicado en CR Cobranzas con ese nombre.
3. `git add .` → `git commit` → `git push`. Solo se valida y despliega ese reporte.

## Configurar el correo (una sola vez)

La Action envía el correo desde una cuenta de Gmail con una **contraseña de aplicación** (no la contraseña normal):

1. En la cuenta de Gmail que enviará los correos: **Cuenta de Google → Seguridad → Verificación en 2 pasos** (debe estar activa).
2. **Cuenta de Google → Seguridad → Contraseñas de aplicaciones** → crear una llamada `github-powerbi` → copiar las 16 letras.
3. En GitHub, **Settings → Secrets and variables → Actions**, crear:

| Secret | Valor |
|---|---|
| `SMTP_USUARIO` | El correo de Gmail que envía (ej. la cuenta de la empresa) |
| `SMTP_CLAVE` | La contraseña de aplicación de 16 letras (sin espacios) |
| `CORREO_DESTINO` | Quién recibe; varios separados por coma |

Opcionales, solo si se usa otro servidor distinto de Gmail: `SMTP_SERVIDOR` (por defecto `smtp.gmail.com`) y `SMTP_PUERTO` (por defecto `587`).
Mientras no existan estos secrets, la Action funciona igual y solo muestra un aviso de que no envió correo.

## Advertencias

- **El secreto** solo va en GitHub Secrets. Nunca en el código, en un commit ni en un chat. Tiene vencimiento: renovarlo antes de que expire o la Action fallará.
- **No se suben datos**: `.gitignore` excluye `cache.abf` y los `.pbix`. Antes del primer commit, revisar con `git status` que no aparezcan.
- **No se borra nada**: el script solo publica y actualiza; no elimina elementos del área de trabajo.
- **Desplegar el modelo** (`Report,SemanticModel`): probarlo solo en el área de prueba y revisar después si se mantienen las particiones incrementales y la conexión al gateway.
- Si algún día se cambia el nombre del reporte o del modelo, en el servicio se creará uno nuevo con el nombre nuevo.
