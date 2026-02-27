"""
notifier.py - Módulo de notificaciones
Soporta: Telegram, Correo electrónico (SMTP), WhatsApp (Twilio)
"""

import smtplib
import logging
import requests
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime
from typing import Optional
import os

import config

logger = logging.getLogger(__name__)


def formatear_proceso(proceso: dict, numero: int) -> str:
    """Formatea un proceso en texto legible para notificaciones."""
    lineas = [f"📋 *Proceso #{numero}*"]

    # Campos más importantes primero
    campos_priority = [
        "Expediente", "No. Expediente", "Descripción", "Descripcion",
        "Institución", "Institucion", "Modalidad", "Etapa", "Fecha"
    ]

    mostrados = set()
    for cp in campos_priority:
        for k, v in proceso.items():
            if k.startswith("_"):
                continue
            if cp.lower() in k.lower() and k not in mostrados:
                lineas.append(f"  • *{k}*: {v}")
                mostrados.add(k)

    # Resto de campos
    for k, v in proceso.items():
        if k.startswith("_") or k in mostrados or k == "URL":
            continue
        if v and str(v).strip():
            lineas.append(f"  • {k}: {v}")

    if proceso.get("URL"):
        lineas.append(f"  🔗 [Ver proceso]({proceso['URL']})")

    keywords = proceso.get("_keywords_encontradas", [])
    if keywords:
        lineas.append(f"  🏷️ Keywords: {', '.join(keywords[:5])}")

    return "\n".join(lineas)


# ============================================================
#  TELEGRAM
# ============================================================
def enviar_telegram(mensaje: str, parse_mode: str = "Markdown") -> bool:
    """Envía un mensaje de Telegram a todos los chats configurados."""
    if not config.TELEGRAM_ENABLED:
        return True

    if config.TELEGRAM_BOT_TOKEN == "TU_TOKEN_AQUI":
        logger.warning("Telegram no configurado. Actualiza TELEGRAM_BOT_TOKEN en config.py")
        return False

    exito = True
    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"

    for chat_id in config.TELEGRAM_CHAT_IDS:
        # Telegram tiene límite de 4096 chars por mensaje
        partes = _dividir_mensaje(mensaje, 4000)
        for parte in partes:
            try:
                resp = requests.post(url, json={
                    "chat_id": chat_id,
                    "text": parte,
                    "parse_mode": parse_mode,
                    "disable_web_page_preview": True,
                }, timeout=15)
                if not resp.ok:
                    logger.error(f"Error Telegram chat {chat_id}: {resp.text}")
                    exito = False
                else:
                    logger.info(f" Telegram enviado a chat {chat_id}")
            except Exception as e:
                logger.error(f"Excepción Telegram: {e}")
                exito = False
    return exito


def enviar_documento_telegram(filepath: str, caption: str = "") -> bool:
    """Envía un archivo (Excel) por Telegram."""
    if not config.TELEGRAM_ENABLED or config.TELEGRAM_BOT_TOKEN == "TU_TOKEN_AQUI":
        return False

    url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendDocument"
    exito = True

    for chat_id in config.TELEGRAM_CHAT_IDS:
        try:
            with open(filepath, "rb") as f:
                resp = requests.post(url, data={
                    "chat_id": chat_id,
                    "caption": caption[:1024],
                }, files={"document": f}, timeout=60)
            if resp.ok:
                logger.info(f" Documento enviado por Telegram a {chat_id}")
            else:
                logger.error(f"Error enviando documento Telegram: {resp.text}")
                exito = False
        except Exception as e:
            logger.error(f"Excepción enviando documento Telegram: {e}")
            exito = False
    return exito


# ============================================================
#  CORREO ELECTRÓNICO
# ============================================================
def enviar_email(asunto: str, cuerpo_html: str, cuerpo_texto: str = "",
                 adjuntos: Optional[list] = None) -> bool:
    """Envía un email a todos los destinatarios configurados."""
    if not config.EMAIL_ENABLED:
        return True

    if config.EMAIL_SENDER == "tu_correo@gmail.com":
        logger.warning("Email no configurado. Actualiza EMAIL_SENDER en config.py")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = config.EMAIL_SENDER
        msg["To"] = ", ".join(config.EMAIL_RECIPIENTS)
        msg["Subject"] = f"{config.EMAIL_SUBJECT_PREFIX} {asunto}"

        if cuerpo_texto:
            msg.attach(MIMEText(cuerpo_texto, "plain", "utf-8"))
        msg.attach(MIMEText(cuerpo_html, "html", "utf-8"))

        # Adjuntar archivos
        if adjuntos:
            msg_mixed = MIMEMultipart("mixed")
            msg_mixed["From"] = msg["From"]
            msg_mixed["To"] = msg["To"]
            msg_mixed["Subject"] = msg["Subject"]
            msg_mixed.attach(msg)

            for filepath in adjuntos:
                if os.path.exists(filepath):
                    with open(filepath, "rb") as f:
                        part = MIMEBase("application", "octet-stream")
                        part.set_payload(f.read())
                    encoders.encode_base64(part)
                    part.add_header(
                        "Content-Disposition",
                        f"attachment; filename={os.path.basename(filepath)}"
                    )
                    msg_mixed.attach(part)
            msg = msg_mixed

        with smtplib.SMTP(config.EMAIL_SMTP_HOST, config.EMAIL_SMTP_PORT) as server:
            server.starttls()
            server.login(config.EMAIL_SENDER, config.EMAIL_PASSWORD)
            server.sendmail(config.EMAIL_SENDER, config.EMAIL_RECIPIENTS, msg.as_string())

        logger.info(f" Email enviado a {len(config.EMAIL_RECIPIENTS)} destinatario(s)")
        return True

    except Exception as e:
        logger.error(f"Error enviando email: {e}")
        return False


def construir_email_html(procesos: list[dict], hora_escaneo: str) -> tuple[str, str]:
    """Construye el cuerpo HTML y texto plano del email."""
    filas_html = ""
    for i, p in enumerate(procesos, 1):
        expediente = next((v for k, v in p.items() if "expediente" in k.lower() and not k.startswith("_")), "N/A")
        descripcion = next((v for k, v in p.items() if "descripci" in k.lower() and not k.startswith("_")), "N/A")
        institucion = next((v for k, v in p.items() if "instituci" in k.lower() and not k.startswith("_")), "N/A")
        modalidad = next((v for k, v in p.items() if "modalidad" in k.lower() and not k.startswith("_")), "N/A")
        url = p.get("URL", "#")
        keywords = ", ".join(p.get("_keywords_encontradas", [])[:4])

        filas_html += f"""
        <tr style="background:{'#f9f9f9' if i % 2 == 0 else 'white'}">
            <td style="padding:8px;border:1px solid #ddd">{i}</td>
            <td style="padding:8px;border:1px solid #ddd"><a href="{url}">{expediente}</a></td>
            <td style="padding:8px;border:1px solid #ddd">{descripcion[:100]}...</td>
            <td style="padding:8px;border:1px solid #ddd">{institucion}</td>
            <td style="padding:8px;border:1px solid #ddd">{modalidad}</td>
            <td style="padding:8px;border:1px solid #ddd"><span style="color:#1a7abf">{keywords}</span></td>
        </tr>"""

    html = f"""
    <html><body style="font-family:Arial,sans-serif;color:#333">
    <div style="max-width:900px;margin:auto">
        <div style="background:#1a3f6f;color:white;padding:16px;border-radius:6px 6px 0 0">
            <h2 style="margin:0">🏥 HonduCompras - Alertas Farmacéuticas</h2>
            <p style="margin:4px 0;font-size:14px">Escaneo del {hora_escaneo} · {len(procesos)} proceso(s) encontrado(s)</p>
        </div>
        <table style="width:100%;border-collapse:collapse;margin-top:0">
            <thead>
                <tr style="background:#2d6fad;color:white">
                    <th style="padding:10px;border:1px solid #ddd">#</th>
                    <th style="padding:10px;border:1px solid #ddd">Expediente</th>
                    <th style="padding:10px;border:1px solid #ddd">Descripción</th>
                    <th style="padding:10px;border:1px solid #ddd">Institución</th>
                    <th style="padding:10px;border:1px solid #ddd">Modalidad</th>
                    <th style="padding:10px;border:1px solid #ddd">Keywords</th>
                </tr>
            </thead>
            <tbody>{filas_html}</tbody>
        </table>
        <p style="font-size:12px;color:#888;margin-top:12px">
            Bot HonduCompras · Generado automáticamente · {hora_escaneo}
        </p>
    </div>
    </body></html>"""

    texto = f"HonduCompras Alertas Farmacéuticas - {hora_escaneo}\n"
    texto += f"{len(procesos)} proceso(s) encontrado(s)\n\n"
    for i, p in enumerate(procesos, 1):
        texto += f"{i}. {p.get('_texto_busqueda', '')[:200]}\n\n"

    return html, texto


# ============================================================
#  WHATSAPP (Twilio)
# ============================================================
def enviar_whatsapp(mensaje: str) -> bool:
    """Envía mensaje de WhatsApp via Twilio."""
    if not config.WHATSAPP_ENABLED:
        return True

    try:
        from twilio.rest import Client
        client = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
        for dest in config.WHATSAPP_RECIPIENTS:
            client.messages.create(
                body=mensaje[:1600],
                from_=config.TWILIO_WHATSAPP_FROM,
                to=dest
            )
            logger.info(f" WhatsApp enviado a {dest}")
        return True
    except ImportError:
        logger.warning("Twilio no instalado. Ejecuta: pip install twilio")
        return False
    except Exception as e:
        logger.error(f"Error WhatsApp: {e}")
        return False


# ============================================================
#  DISPATCHER PRINCIPAL
# ============================================================
def notificar_nuevos_procesos(procesos: list[dict], hora_escaneo: str):
    """Envía notificaciones por todos los canales configurados."""
    if not procesos:
        logger.info("Sin procesos farmacéuticos nuevos. No se envían notificaciones.")
        return

    logger.info(f"Enviando notificaciones para {len(procesos)} proceso(s)...")

    # --- Telegram ---
    if config.TELEGRAM_ENABLED:
        cabecera = (
            f" *HONDUCOMPRAS - Alertas Farmacéuticas*\n"
            f" Escaneo: {hora_escaneo}\n"
            f" Procesos encontrados: *{len(procesos)}*\n"
            f"{'─'*35}\n\n"
        )
        cuerpo = cabecera
        for i, p in enumerate(procesos, 1):
            cuerpo += formatear_proceso(p, i) + "\n\n"
        enviar_telegram(cuerpo)

    # --- Email ---
    if config.EMAIL_ENABLED:
        html, texto = construir_email_html(procesos, hora_escaneo)
        asunto = f"Nuevos procesos farmacéuticos – {len(procesos)} resultado(s) – {hora_escaneo}"
        enviar_email(asunto, html, texto)

    # --- WhatsApp ---
    if config.WHATSAPP_ENABLED:
        msg = (
            f" HonduCompras Farma\n"
            f" {hora_escaneo}\n"
            f" {len(procesos)} proceso(s) encontrado(s)\n\n"
        )
        for i, p in enumerate(procesos[:5], 1):  # Máx 5 en WhatsApp
            exp = next((v for k, v in p.items() if "expediente" in k.lower() and not k.startswith("_")), "")
            desc = next((v for k, v in p.items() if "descripci" in k.lower() and not k.startswith("_")), "")
            msg += f"{i}. {exp} - {desc[:80]}\n"
        enviar_whatsapp(msg)


def _dividir_mensaje(texto: str, max_len: int) -> list[str]:
    """Divide un mensaje largo en partes."""
    if len(texto) <= max_len:
        return [texto]
    partes = []
    while texto:
        parte = texto[:max_len]
        # Intentar cortar en salto de línea
        ultimo_nl = parte.rfind("\n")
        if ultimo_nl > max_len // 2:
            parte = texto[:ultimo_nl]
        partes.append(parte)
        texto = texto[len(parte):]
    return partes


def notificar_sin_resultados(hora_escaneo: str):
    """Notificación opcional cuando no hay resultados."""
    logger.info(f"Escaneo {hora_escaneo}: sin resultados farmacéuticos.")
    # Descomenta si quieres recibir confirmación de escaneos vacíos:
    # enviar_telegram(f"ℹ *HonduCompras* — Escaneo {hora_escaneo}: sin nuevos procesos farmacéuticos.")
