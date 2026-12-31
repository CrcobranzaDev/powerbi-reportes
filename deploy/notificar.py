"""Envía un correo con el resultado del despliegue.

Secrets: SMTP_USUARIO, SMTP_CLAVE, CORREO_DESTINO (varios separados por coma)
Opcionales: SMTP_SERVIDOR (por defecto smtp.gmail.com), SMTP_PUERTO (por defecto 587)
Si faltan los secrets, solo muestra un aviso y no falla.
"""
import os
import smtplib
from email.message import EmailMessage
from html import escape


def env(nombre, defecto=""):
    return os.environ.get(nombre, "").strip() or defecto


def main():
    validar, desplegar = env("RES_VALIDAR"), env("RES_DESPLEGAR")
    reportes = [r for r in env("REPORTES").split(",") if r]
    errores = env("ERRORES_VALIDACION")

    if validar == "success" and not reportes:
        print("No cambió ningún reporte: no se envía correo")
        return
    if validar != "success":
        estado, color = "❌ Falló la validación (no se desplegó nada)", "#c62828"
    elif desplegar == "success":
        estado, color = "✅ Desplegado en Power BI", "#2e7d32"
    elif desplegar in ("cancelled", "skipped"):
        estado, color = f"⚠️ Despliegue {desplegar}", "#ef6c00"
    else:
        estado, color = "❌ Falló el despliegue", "#c62828"

    usuario, clave, destino = env("SMTP_USUARIO"), env("SMTP_CLAVE"), env("CORREO_DESTINO")
    if not (usuario and clave and destino):
        print("AVISO: faltan los secrets SMTP_USUARIO, SMTP_CLAVE o CORREO_DESTINO; no se envía correo")
        return

    commit = env("COMMIT_MSG").splitlines()[0] if env("COMMIT_MSG") else "(ejecución manual)"
    filas = "".join(f"<li>{escape(r)}</li>" for r in reportes) or "<li>(ninguno)</li>"
    bloque_err = ""
    if errores:
        bloque_err = "<h3>Errores de validación</h3><pre style='background:#f5f5f5;padding:8px'>" + escape(errores) + "</pre>"
    html = f"""
    <div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px">
      <h2 style="color:{color};margin:0 0 8px">{escape(estado)}</h2>
      <p><b>Cambio:</b> {escape(commit)}<br>
         <b>Autor:</b> {escape(env('AUTOR'))}<br>
         <b>Commit:</b> {escape(env('SHA')[:7])}</p>
      <h3>Reportes</h3><ul>{filas}</ul>
      {bloque_err}
      <p><a href="{escape(env('URL'))}">Ver el detalle en GitHub Actions</a></p>
    </div>"""

    msg = EmailMessage()
    msg["Subject"] = f"[Power BI] {estado} - {', '.join(reportes) or 'sin reportes'}"
    msg["From"] = usuario
    msg["To"] = destino
    msg.set_content(f"{estado}\nCambio: {commit}\nReportes: {', '.join(reportes)}\n{errores}\nDetalle: {env('URL')}")
    msg.add_alternative(html, subtype="html")

    with smtplib.SMTP(env("SMTP_SERVIDOR", "smtp.gmail.com"), int(env("SMTP_PUERTO", "587")), timeout=30) as s:
        s.starttls()
        s.login(usuario, clave)
        s.send_message(msg)
    print(f"Correo enviado a {destino}")


if __name__ == "__main__":
    main()
