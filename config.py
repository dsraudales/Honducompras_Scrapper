# ============================================================
#  HONDUCOMPRAS BOT - Configuración
# ============================================================

# --- URL del portal ---
HONDUCOMPRAS_URL = "http://sicc.honducompras.gob.hn/HC/procesos/busquedahistorico.aspx"

# --- Horarios de escaneo (formato HH:MM, hora Honduras) ---
SCAN_TIMES = ["08:00", "12:00", "17:00"]

# --- Palabras clave farmacológicas ---
# El bot alertará si el título/descripción del proceso contiene alguna de estas palabras
PHARMA_KEYWORDS = [
    # Términos generales
    "farmac", "medicamentos", "fármaco", "farmaco",
    "medicin", "pharmaceutical", "droga", "drogas",
    # Tipos de productos
    "antibiótico", "antibiotico", "vacuna", "vacunas",
    "insulin", "analgés", "analgesi", "antiinflamator",
    "anticancer", "oncológ", "oncologi", "quimioterapi",
    "suero", "sueros", "solución salina", "solucion salina",
    "reactivo", "reactivos", "laborator",
    "insumo médico", "insumo medico", "insumos médicos",
    "equipo médico", "equipo medico", "equipos médicos",
    "dispositivo médico", "dispositivo medico",
    "material quirúrgico", "material quirurgico",
    "hospital", "clínica", "clinica",
    "salud", "sanitario", "sanidad",
    # Instituciones típicas compradoras
    "IHSS", "secretaría de salud", "secretaria de salud",
    "UNOP", "PAHO", "OPS", "OMS",
    # Categorías de licitación frecuentes
    "licitación pública nacional", "licitacion publica nacional",
    "compra directa farmac", "CLIDIONIO", "IHSS"
]

# ============================================================
#  NOTIFICACIONES - Activa los canales que vayas a usar
# ============================================================

# --- TELEGRAM ---
TELEGRAM_ENABLED = True
TELEGRAM_BOT_TOKEN = "8787158772:AAGmAizLW5YW2A9q3ZXzxCJQoojirYuDQxE"          # @BotFather → /newbot
TELEGRAM_CHAT_IDS = [                          # IDs de chats/grupos a notificar
    "765084227"
]
# --- CORREO ELECTRÓNICO (Gmail / SMTP) ---
EMAIL_ENABLED = True
EMAIL_SMTP_HOST = "smtp.gmail.com"
EMAIL_SMTP_PORT = 587
EMAIL_SENDER = "creewebsitealerts@gmail.com"
EMAIL_PASSWORD = "ipalroxstifbkbgw"           # Gmail: usa contraseña de aplicación
EMAIL_RECIPIENTS = [
    "dsraudales8@gmail.com"
    
]
EMAIL_SUBJECT_PREFIX = "[HonduCompras Farma]"

# --- WHATSAPP vía Twilio ---
WHATSAPP_ENABLED = False
#TWILIO_ACCOUNT_SID = "TU_SID"
#TWILIO_AUTH_TOKEN = "TU_TOKEN"
#TWILIO_WHATSAPP_FROM = "whatsapp:+14155238886"  # Sandbox de Twilio
#WHATSAPP_RECIPIENTS = [
#    "whatsapp:+50498765432",
#]

# ============================================================
#  REPORTES EXCEL
# ============================================================
REPORTS_DIR = "reports"   # Carpeta donde se guardarán los .xlsx
REPORT_TIME = "17:00"     # Hora a la que se genera el reporte diario

# ============================================================
#  SCRAPING - Ajustes técnicos
# ============================================================
REQUEST_TIMEOUT = 30       # segundos
REQUEST_DELAY = 2          # pausa entre peticiones (cortesía al servidor)
MAX_RETRIES = 3

# Días hacia atrás a buscar en cada escaneo (para no perder publicaciones nuevas)
LOOKBACK_DAYS = 1

# Modalidades a buscar (dejar "(Todas)" para todas)
MODALIDAD_FILTRO = "(Todas)"

# ============================================================
#  PLAYWRIGHT - Configuración del navegador
# ============================================================
PLAYWRIGHT_HEADLESS = True   # False = ver el navegador en pantalla (útil para depurar)
PLAYWRIGHT_SLOW_MO  = 0      # ms de pausa entre acciones (usa 200 para depurar)

# Máximo de páginas de detalle a visitar por escaneo (para evitar timeouts largos)
MAX_DETAIL_PAGES = 50
