"""

    python main.py              → Inicia el bot con scheduler automático
    python main.py --test       → Ejecuta un escaneo de prueba ahora mismo
    python main.py --reporte    → Genera el reporte Excel con datos actuales
"""

import sys
import logging
import schedule
import time
from datetime import datetime

import config
from scraper import HonduComprasScraper
from notifier import notificar_nuevos_procesos, notificar_sin_resultados, enviar_documento_telegram
from reporter import registrar_procesos, generar_reporte_excel, limpiar_registro_diario, obtener_procesos_del_dia

# ============================================================
#  Logging
# ============================================================
def configurar_logging():
    import os
    os.makedirs("logs", exist_ok=True)
    log_file = f"logs/bot_{datetime.now().strftime('%Y%m%d')}.log"

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    handlers = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding="utf-8"),
    ]

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for h in handlers:
        h.setFormatter(fmt)
        root.addHandler(h)

    return logging.getLogger("main")


logger = None


# ============================================================
#  Tareas programadas
# ============================================================
def tarea_escaneo(es_reporte_final: bool = False):
    """Tarea de escaneo y notificación."""
    hora_actual = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    logger.info(f"{'='*50}")
    logger.info(f"INICIO DE ESCANEO — {hora_actual}")
    logger.info(f"{'='*50}")

    scraper = HonduComprasScraper()
    procesos = scraper.escanear()

    if procesos:
        registrar_procesos(procesos)
        notificar_nuevos_procesos(procesos, hora_actual)
        logger.info(f"✅ {len(procesos)} proceso(s) farmacéutico(s) detectados y notificados.")
    else:
        notificar_sin_resultados(hora_actual)
        logger.info("ℹ️  Sin nuevos procesos farmacéuticos en este escaneo.")

    # Reporte final a las 5PM
    if es_reporte_final:
        tarea_reporte_final()

    logger.info(f"{'='*50}\n")


def tarea_escaneo_manana():
    logger.info("--- Escaneo 8:00 AM ---")
    tarea_escaneo(es_reporte_final=False)


def tarea_escaneo_mediodia():
    logger.info("--- Escaneo 12:00 PM ---")
    tarea_escaneo(es_reporte_final=False)


def tarea_escaneo_tarde():
    logger.info("--- Escaneo 5:00 PM + Reporte Final ---")
    tarea_escaneo(es_reporte_final=True)


def tarea_reporte_final():
    """Genera el reporte Excel del día y lo envía."""
    hora_actual = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    logger.info(f" Generando reporte final del día — {hora_actual}")

    procesos_dia = obtener_procesos_del_dia()

    if not procesos_dia:
        logger.info("Sin procesos del día. Reporte vacío.")
        if config.TELEGRAM_ENABLED:
            from notifier import enviar_telegram
            enviar_telegram(
                f" *Reporte HonduCompras*\n"
                f" {hora_actual}\n"
                f"ℹ No se encontraron procesos farmacéuticos el día de hoy."
            )
        return

    ruta_excel = generar_reporte_excel(config.REPORTS_DIR)

    if ruta_excel:
        caption = (
            f"Reporte Diario HonduCompras Farma\n"
            f" {hora_actual}\n"
            f" Total del día: {len(procesos_dia)} proceso(s)"
        )

        # Enviar Excel por Telegram
        if config.TELEGRAM_ENABLED:
            enviar_documento_telegram(ruta_excel, caption)

        # Enviar Excel por email
        if config.EMAIL_ENABLED:
            from notifier import enviar_email, construir_email_html
            html, texto = construir_email_html(procesos_dia, hora_actual)
            enviar_email(
                f"Reporte Final del Día — {len(procesos_dia)} proceso(s)",
                html, texto,
                adjuntos=[ruta_excel]
            )

    # Limpiar para el siguiente día
    limpiar_registro_diario()


def tarea_limpiar_diario():
    """Limpia el registro a medianoche por si no se ejecutó el reporte."""
    logger.info("🌙 Limpieza de medianoche: reiniciando registro diario.")
    limpiar_registro_diario()


# ============================================================
#  Modo de prueba
# ============================================================
def ejecutar_prueba():
    """Ejecuta un escaneo inmediato para verificar que todo funciona."""
    print("\n" + "="*60)
    print("  MODO DE PRUEBA — HonduCompras Bot")
    print("="*60)
    print(f"  URL: {config.HONDUCOMPRAS_URL}")
    print(f"  Keywords farma: {len(config.PHARMA_KEYWORDS)} configuradas")
    print(f"  Telegram: {' Activo' if config.TELEGRAM_ENABLED else '❌ Inactivo'}")
    print(f"  Email:    {' Activo' if config.EMAIL_ENABLED else '❌ Inactivo'}")
    print(f"  WhatsApp: {' Activo' if config.WHATSAPP_ENABLED else '❌ Inactivo'}")
    print("="*60 + "\n")

    hora = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    print(f"Iniciando escaneo de prueba... ({hora})\n")

    scraper = HonduComprasScraper()
    procesos = scraper.escanear()

    print(f"\nResultados:")
    print(f"  ✔ Procesos farmacéuticos encontrados: {len(procesos)}")

    if procesos:
        print("\nPrimeros 3 procesos:\n")
        for i, p in enumerate(procesos[:3], 1):
            print(f"  [{i}] {p.get('_texto_busqueda', '')[:150]}...")
            print(f"       Keywords: {p.get('_keywords_encontradas', [])}")
            print()

        registrar_procesos(procesos)
        print("Enviando notificaciones de prueba...")
        notificar_nuevos_procesos(procesos, hora)
        print(" Notificaciones enviadas\n")

        print("Generando reporte Excel de prueba...")
        ruta = generar_reporte_excel(config.REPORTS_DIR)
        if ruta:
            print(f" Reporte guardado en: {ruta}\n")
    else:
        print("  ℹ  No se encontraron procesos farmacéuticos hoy.")
        print("     El bot está funcionando correctamente; simplemente no hay coincidencias.\n")

    print("="*60)
    print("  Prueba completada.")
    print("="*60 + "\n")


# ============================================================
#  Scheduler principal
# ============================================================
def iniciar_scheduler():
    """Configura y arranca el scheduler de tareas."""
    logger.info(" HonduCompras Bot iniciando...")
    logger.info(f"   Horarios: {', '.join(config.SCAN_TIMES)}")
    logger.info(f"   Reporte final: {config.REPORT_TIME}")
    logger.info(f"   Telegram: {'Activo' if config.TELEGRAM_ENABLED else 'Inactivo'}")
    logger.info(f"   Email: {'Activo' if config.EMAIL_ENABLED else 'Inactivo'}")

    # Programar escaneos
    hora_manana = config.SCAN_TIMES[0] if len(config.SCAN_TIMES) > 0 else "08:00"
    hora_mediodia = config.SCAN_TIMES[1] if len(config.SCAN_TIMES) > 1 else "12:00"
    hora_tarde = config.SCAN_TIMES[2] if len(config.SCAN_TIMES) > 2 else "17:00"

    schedule.every().day.at(hora_manana).do(tarea_escaneo_manana)
    schedule.every().day.at(hora_mediodia).do(tarea_escaneo_mediodia)
    schedule.every().day.at(hora_tarde).do(tarea_escaneo_tarde)

    # Limpieza de medianoche por seguridad
    schedule.every().day.at("00:01").do(tarea_limpiar_diario)

    logger.info(f"\n  Próximas ejecuciones:")
    for job in schedule.jobs:
        logger.info(f"   ▸ {job}")

    logger.info("\n  Bot en ejecución. Ctrl+C para detener.\n")

    try:
        while True:
            schedule.run_pending()
            time.sleep(30)  # Revisar cada 30 segundos
    except KeyboardInterrupt:
        logger.info("\n Bot detenido por el usuario.")


# ============================================================
#  Entry point
# ============================================================
if __name__ == "__main__":
    logger = configurar_logging()

    if "--test" in sys.argv:
        ejecutar_prueba()
    elif "--reporte" in sys.argv:
        ruta = generar_reporte_excel(config.REPORTS_DIR)
        if ruta:
            print(f" Reporte generado: {ruta}")
    else:
        iniciar_scheduler()
