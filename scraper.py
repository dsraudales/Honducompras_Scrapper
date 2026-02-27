"""
scraper.py - Web scraper para el portal HonduCompras
Usa Playwright (navegador real) para manejar el formulario ASP.NET / Infragistics.
"""

import logging
import time
import unicodedata
from datetime import datetime, timedelta
from typing import Optional

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, Page, Browser, TimeoutError as PWTimeoutError

import config

logger = logging.getLogger(__name__)


# ============================================================
#  Utilidades de texto
# ============================================================
def normalizar_texto(texto: str) -> str:
    """Normaliza texto eliminando tildes y pasando a minúsculas para comparación."""
    nfkd = unicodedata.normalize("NFKD", texto)
    ascii_str = nfkd.encode("ascii", "ignore").decode("ascii")
    return ascii_str.lower()


def contiene_keyword_farma(texto: str) -> tuple[bool, list[str]]:
    """
    Verifica si el texto contiene alguna palabra clave farmacológica.
    Retorna (encontrado: bool, keywords_encontradas: list)
    """
    texto_norm = normalizar_texto(texto)
    encontradas = []
    for kw in config.PHARMA_KEYWORDS:
        kw_norm = normalizar_texto(kw)
        if kw_norm in texto_norm:
            encontradas.append(kw)
    return (len(encontradas) > 0, encontradas)


# ============================================================
#  Scraper principal
# ============================================================
class HonduComprasScraper:

    # ----------------------------------------------------------
    #  Búsqueda y extracción de resultados
    # ----------------------------------------------------------
    def _buscar_procesos(self, page: Page, fecha_inicio: str, fecha_fin: str) -> list[dict]:
        """
        Navega al formulario, rellena el rango de fechas y devuelve
        la lista de procesos encontrados (de todas las páginas).
        """
        logger.info(f"Navegando a {config.HONDUCOMPRAS_URL} ...")
        page.goto(config.HONDUCOMPRAS_URL, wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_load_state("networkidle", timeout=30_000)

        # --- Rellenar fecha inicio ---
        self._set_fecha(page, "FechaInicio", fecha_inicio)
        # --- Rellenar fecha fin ---
        self._set_fecha(page, "FechaFin", fecha_fin)

        # --- Hacer clic en el botón de búsqueda ---
        btn = (
            page.locator("input[type='submit']").first
            or page.get_by_role("button", name="Buscar")
        )
        btn.click()
        page.wait_for_load_state("networkidle", timeout=60_000)
        logger.info(f"Búsqueda ejecutada: {fecha_inicio} → {fecha_fin}")

        # --- Recoger resultados (con paginación) ---
        todos: list[dict] = []
        pagina = 1
        while True:
            resultados_pagina = self._parsear_resultados(page)
            todos.extend(resultados_pagina)
            logger.info(f"  Página {pagina}: {len(resultados_pagina)} filas")

            # Intentar ir a la página siguiente
            siguiente = self._siguiente_pagina(page)
            if not siguiente:
                break
            pagina += 1

        logger.info(f"Se encontraron {len(todos)} procesos en total.")
        return todos

    def _set_fecha(self, page: Page, keyword: str, valor: str):
        """Rellena un campo de fecha buscándolo por keyword en el id/name."""
        # Playwright acepta selectores CSS con *=  (substring match)
        selector = f"input[id*='{keyword}'], input[name*='{keyword}']"
        try:
            loc = page.locator(selector).first
            if loc.count() == 0:
                # fallback: buscar en minúsculas
                keyword_lower = keyword.lower()
                selector = (
                    f"input[id*='{keyword_lower}'], "
                    f"input[name*='{keyword_lower}']"
                )
                loc = page.locator(selector).first
            loc.fill("")
            loc.type(valor, delay=30)
        except Exception as e:
            logger.warning(f"No se pudo rellenar campo '{keyword}': {e}")

    def _parsear_resultados(self, page: Page) -> list[dict]:
        """Extrae las filas de la tabla de resultados de la página actual."""
        html = page.content()
        soup = BeautifulSoup(html, "html.parser")
        procesos: list[dict] = []

        # Buscar tabla con columnas típicas de HonduCompras
        tabla_datos = None
        for t in soup.find_all("table"):
            headers_str = " ".join(
                th.get_text(strip=True) for th in t.find_all("th")
            ).lower()
            if any(kw in headers_str for kw in [
                "expediente", "descripci", "modalidad", "instituci"
            ]):
                tabla_datos = t
                break

        if not tabla_datos:
            # Fallback: primera tabla con suficientes filas
            for t in soup.find_all("table"):
                if len(t.find_all("tr")) > 3:
                    tabla_datos = t
                    break

        if not tabla_datos:
            logger.warning("No se encontró tabla de resultados en la página.")
            return []

        # Encabezados
        header_row = tabla_datos.find("tr")
        headers = []
        if header_row:
            headers = [
                c.get_text(strip=True)
                for c in header_row.find_all(["th", "td"])
            ]

        # Filas de datos
        base_url = "http://sicc.honducompras.gob.hn"
        for row in tabla_datos.find_all("tr")[1:]:
            celdas = row.find_all(["td", "th"])
            if len(celdas) < 2:
                continue

            proceso: dict = {}
            for i, celda in enumerate(celdas):
                key = headers[i] if i < len(headers) else f"col_{i}"
                texto = celda.get_text(strip=True)
                proceso[key] = texto
                enlace = celda.find("a")
                if enlace and enlace.get("href"):
                    href = enlace["href"]
                    if not href.startswith("http"):
                        href = base_url + ("" if href.startswith("/") else "/") + href
                    proceso["URL"] = href

            proceso["_texto_busqueda"] = " ".join(str(v) for v in proceso.values())
            proceso["_fecha_scraping"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            if proceso.get("_texto_busqueda", "").strip():
                procesos.append(proceso)

        return procesos

    def _siguiente_pagina(self, page: Page) -> bool:
        """
        Intenta hacer clic en el enlace/botón 'Siguiente' de paginación.
        Retorna True si navegó a la siguiente página, False si no hay más.
        """
        # Estrategias comunes para el botón "siguiente" en grids ASP.NET
        selectores_siguiente = [
            "a:has-text('Siguiente')",
            "a:has-text('>')",
            "a[id*='Next']",
            "a[title*='siguiente']",
            "a[title*='Next']",
        ]
        for sel in selectores_siguiente:
            try:
                loc = page.locator(sel).first
                if loc.is_visible() and loc.is_enabled():
                    loc.click()
                    page.wait_for_load_state("networkidle", timeout=30_000)
                    return True
            except Exception:
                continue
        return False

    # ----------------------------------------------------------
    #  Detalle: tab "Productos y/o Servicios Solicitados"
    # ----------------------------------------------------------
    def _extraer_productos_servicios(self, page: Page, url: str) -> str:
        """
        Navega a la página de detalle del proceso, hace clic en la
        pestaña 'Productos y/o Servicios Solicitados' y devuelve el
        texto de la tabla de productos como una sola cadena.
        """
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45_000)
            page.wait_for_load_state("networkidle", timeout=20_000)
        except PWTimeoutError:
            logger.warning(f"Timeout cargando detalle: {url}")
            return ""
        except Exception as e:
            logger.warning(f"Error al cargar detalle {url}: {e}")
            return ""

        # Localizar la pestaña por su texto (clase igtab_THText del Infragistics)
        tab_selectors = [
            "span.igtab_THText:has-text('Productos')",
            "span[class*='igtab_THText']:has-text('Productos')",
            "a:has-text('Productos y/o Servicios')",
            "td:has-text('Productos y/o Servicios')",
            "li:has-text('Productos y/o Servicios')",
        ]

        tab_clicked = False
        for sel in tab_selectors:
            try:
                loc = page.locator(sel).first
                if loc.count() > 0:
                    loc.click()
                    page.wait_for_load_state("networkidle", timeout=15_000)
                    tab_clicked = True
                    logger.debug(f"Tab 'Productos' clickeada con selector: {sel}")
                    break
            except PWTimeoutError:
                continue
            except Exception:
                continue

        if not tab_clicked:
            logger.debug(f"No se encontró la pestaña 'Productos/Servicios' en {url}")
            # Intentar extraer igualmente del HTML visible

        # Extraer contenido del HTML actual
        return self._extraer_tabla_productos(page)

    def _extraer_tabla_productos(self, page: Page) -> str:
        """
        Del HTML actual busca la tabla de productos/servicios.
        Devuelve el texto combinado de todas las celdas.
        """
        html = page.content()
        soup = BeautifulSoup(html, "html.parser")

        # 1. Buscar el span de la cabecera de la pestaña
        header_span = soup.find(
            "span",
            string=lambda s: s and "Productos" in s and "Servicios" in s
        )
        if not header_span:
            # Buscar por clase igtab_THText con texto parcial
            for span in soup.find_all("span", class_=lambda c: c and "igtab_THText" in " ".join(c)):
                if "Productos" in span.get_text():
                    header_span = span
                    break

        if header_span:
            # Buscar la primera tabla después del span
            tbl = header_span.find_next("table")
            if tbl:
                return tbl.get_text(separator=" ", strip=True)
            div = header_span.find_next("div")
            if div:
                return div.get_text(separator=" ", strip=True)

        # Fallback: buscar la tabla que contenga columnas típicas de productos
        for tbl in soup.find_all("table"):
            headers_str = " ".join(
                th.get_text(strip=True) for th in tbl.find_all("th")
            ).lower()
            if any(k in headers_str for k in [
                "descripci", "cantidad", "unidad", "producto", "servicio"
            ]):
                return tbl.get_text(separator=" ", strip=True)

        return ""

    # ----------------------------------------------------------
    #  Enriquecimiento y filtrado
    # ----------------------------------------------------------
    def _enriquecer_con_productos(self, page: Page, procesos: list[dict]):
        """
        Para cada proceso con URL, visita la página de detalle y agrega
        el texto de la pestaña 'Productos y/o Servicios' al texto de búsqueda.
        Respeta el límite MAX_DETAIL_PAGES para no exceder tiempos.
        """
        total = min(len(procesos), config.MAX_DETAIL_PAGES)
        if len(procesos) > config.MAX_DETAIL_PAGES:
            logger.warning(
                f"Se encontraron {len(procesos)} procesos; "
                f"solo se verificarán los primeros {config.MAX_DETAIL_PAGES} en detalle."
            )

        for i, proceso in enumerate(procesos[:total]):
            url = proceso.get("URL")
            if not url:
                continue
            logger.info(f"  Detalle {i+1}/{total}: {url[:80]}")
            productos_texto = self._extraer_productos_servicios(page, url)
            if productos_texto:
                proceso["Productos/Servicios"] = productos_texto[:500]  # guardar extracto
                proceso["_texto_busqueda"] += " " + productos_texto

    def filtrar_farmaceuticos(self, procesos: list[dict]) -> list[dict]:
        """Filtra solo los procesos relacionados con el sector farmacéutico."""
        resultados = []
        for p in procesos:
            texto = p.get("_texto_busqueda", "")
            encontrado, keywords = contiene_keyword_farma(texto)
            if encontrado:
                p["_keywords_encontradas"] = keywords
                resultados.append(p)

        logger.info(f"Procesos farmacológicos encontrados: {len(resultados)}")
        return resultados

    # ----------------------------------------------------------
    #  Punto de entrada principal
    # ----------------------------------------------------------
    def escanear(self) -> list[dict]:
        """
        Realiza el escaneo completo y retorna solo los procesos farmacéuticos.
        Interfaz pública — compatible con main.py sin cambios.
        """
        logger.info(f"[{datetime.now().strftime('%H:%M:%S')}] Iniciando escaneo HonduCompras (Playwright)...")

        hoy = datetime.now()
        fecha_inicio = (hoy - timedelta(days=config.LOOKBACK_DAYS)).strftime("%d/%m/%Y")
        fecha_fin = hoy.strftime("%d/%m/%Y")

        with sync_playwright() as pw:
            browser: Browser = pw.chromium.launch(
                headless=config.PLAYWRIGHT_HEADLESS,
                slow_mo=config.PLAYWRIGHT_SLOW_MO,
            )
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                locale="es-HN",
                timezone_id="America/Tegucigalpa",
            )
            page = context.new_page()
            page.set_default_timeout(45_000)

            try:
                todos = self._buscar_procesos(page, fecha_inicio, fecha_fin)
                self._enriquecer_con_productos(page, todos)
                farmaceuticos = self.filtrar_farmaceuticos(todos)
            except Exception as e:
                logger.error(f"Error durante el escaneo: {e}", exc_info=True)
                farmaceuticos = []
            finally:
                browser.close()

        return farmaceuticos
