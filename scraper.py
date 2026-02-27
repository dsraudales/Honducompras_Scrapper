"""
scraper.py - Web scraper para el portal HonduCompras
Maneja el formulario ASP.NET WebForms con ViewState
"""

import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import time
import logging
import re
from typing import Optional
import unicodedata

import config

logger = logging.getLogger(__name__)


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


class HonduComprasScraper:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "es-HN,es;q=0.9,en;q=0.8",
            "Connection": "keep-alive",
        })

    def _obtener_viewstate(self, html: str) -> dict:
        """Extrae los campos hidden de ASP.NET necesarios para el POST."""
        soup = BeautifulSoup(html, "html.parser")
        campos = {}
        for campo in ["__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTVALIDATION",
                       "__EVENTTARGET", "__EVENTARGUMENT"]:
            tag = soup.find("input", {"name": campo})
            if tag:
                campos[campo] = tag.get("value", "")
            else:
                campos[campo] = ""
        return campos

    def _obtener_opciones_select(self, html: str, select_name: str) -> list[str]:
        """Extrae las opciones disponibles de un <select> del formulario."""
        soup = BeautifulSoup(html, "html.parser")
        sel = soup.find("select", {"name": select_name})
        if not sel:
            return []
        return [opt.get("value", "") for opt in sel.find_all("option")]

    def cargar_pagina_inicial(self) -> Optional[str]:
        """Carga la página de búsqueda y devuelve el HTML."""
        for intento in range(config.MAX_RETRIES):
            try:
                resp = self.session.get(
                    config.HONDUCOMPRAS_URL,
                    timeout=config.REQUEST_TIMEOUT
                )
                resp.raise_for_status()
                resp.encoding = resp.apparent_encoding or "utf-8"
                logger.info("Página inicial cargada correctamente.")
                return resp.text
            except requests.RequestException as e:
                logger.warning(f"Intento {intento+1}/{config.MAX_RETRIES} fallido: {e}")
                time.sleep(config.REQUEST_DELAY * (intento + 1))
        logger.error("No se pudo cargar la página inicial de HonduCompras.")
        return None

    def buscar_procesos(
        self,
        fecha_inicio: Optional[str] = None,
        fecha_fin: Optional[str] = None,
        descripcion: str = "",
    ) -> list[dict]:
        """
        Realiza la búsqueda en el portal y retorna lista de procesos encontrados.
        fecha_inicio / fecha_fin formato: "DD/MM/YYYY"
        """
        html_inicial = self.cargar_pagina_inicial()
        if not html_inicial:
            return []

        viewstate = self._obtener_viewstate(html_inicial)
        time.sleep(config.REQUEST_DELAY)

        # Construir fecha por defecto (hoy)
        hoy = datetime.now()
        if not fecha_inicio:
            fecha_inicio = (hoy - timedelta(days=config.LOOKBACK_DAYS)).strftime("%d/%m/%Y")
        if not fecha_fin:
            fecha_fin = hoy.strftime("%d/%m/%Y")

        # Datos del formulario ASP.NET
        # Los nombres reales de los campos los obtenemos del HTML
        soup = BeautifulSoup(html_inicial, "html.parser")

        # Mapeo dinámico de los IDs de los controles
        form_data = {
            "__EVENTTARGET": "",
            "__EVENTARGUMENT": "",
            "__VIEWSTATE": viewstate.get("__VIEWSTATE", ""),
            "__VIEWSTATEGENERATOR": viewstate.get("__VIEWSTATEGENERATOR", ""),
            "__EVENTVALIDATION": viewstate.get("__EVENTVALIDATION", ""),
        }

        # Agregar todos los campos del formulario con sus valores por defecto
        form = soup.find("form")
        if form:
            for inp in form.find_all(["input", "select", "textarea"]):
                name = inp.get("name", "")
                if not name or name.startswith("__"):
                    continue
                tag = inp.name
                if tag == "input":
                    itype = inp.get("type", "text").lower()
                    if itype in ("text", "hidden", "password"):
                        form_data[name] = inp.get("value", "")
                    elif itype == "checkbox":
                        if inp.get("checked"):
                            form_data[name] = "on"
                    elif itype == "radio":
                        if inp.get("checked"):
                            form_data[name] = inp.get("value", "")
                elif tag == "select":
                    # Valor seleccionado por defecto (primera opción)
                    selected = inp.find("option", selected=True)
                    form_data[name] = selected.get("value", "") if selected else ""
                elif tag == "textarea":
                    form_data[name] = inp.get_text()

        # Ahora sobreescribir con nuestros parámetros de búsqueda
        # Buscar los nombres de campo para fechas y descripción
        # HonduCompras usa IDs ASP.NET del tipo ctl00$ContentPlaceHolder1$ddl...
        self._set_campo(form_data, soup, "FechaInicio", fecha_inicio)
        self._set_campo(form_data, soup, "FechaFin", fecha_fin)
        self._set_campo(form_data, soup, "txtDescripcion", descripcion)

        # Botón de búsqueda
        btn = soup.find("input", {"type": "submit"}) or soup.find("input", {"id": re.compile("btnBuscar", re.I)})
        if btn:
            form_data[btn.get("name", "btnBuscar")] = btn.get("value", "Buscar")

        logger.info(f"Buscando procesos del {fecha_inicio} al {fecha_fin}...")

        try:
            resp = self.session.post(
                config.HONDUCOMPRAS_URL,
                data=form_data,
                timeout=config.REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or "utf-8"
            return self._parsear_resultados(resp.text)
        except requests.RequestException as e:
            logger.error(f"Error en la búsqueda: {e}")
            return []

    def _set_campo(self, form_data: dict, soup, keyword: str, valor: str):
        """Busca un campo por palabra clave en su name/id y lo establece."""
        for inp in soup.find_all(["input", "select", "textarea"]):
            name = inp.get("name", "") or ""
            iid = inp.get("id", "") or ""
            if keyword.lower() in name.lower() or keyword.lower() in iid.lower():
                form_data[name] = valor
                return

    def _parsear_resultados(self, html: str) -> list[dict]:
        """Parsea la tabla de resultados y retorna lista de procesos."""
        soup = BeautifulSoup(html, "html.parser")
        procesos = []

        # La tabla de resultados suele ser la principal en la página
        tablas = soup.find_all("table")
        tabla_datos = None

        for t in tablas:
            headers = [th.get_text(strip=True) for th in t.find_all("th")]
            # Buscar tabla con columnas típicas de HonduCompras
            headers_str = " ".join(headers).lower()
            if any(kw in headers_str for kw in ["expediente", "descripción", "descripcion",
                                                  "modalidad", "institución", "institucion"]):
                tabla_datos = t
                break

        if not tabla_datos:
            # Intentar con la primera tabla con muchas filas
            for t in tablas:
                filas = t.find_all("tr")
                if len(filas) > 3:
                    tabla_datos = t
                    break

        if not tabla_datos:
            logger.warning("No se encontró tabla de resultados.")
            return []

        # Extraer encabezados
        headers = []
        header_row = tabla_datos.find("tr")
        if header_row:
            headers = [th.get_text(strip=True) for th in header_row.find_all(["th", "td"])]

        # Extraer filas de datos
        rows = tabla_datos.find_all("tr")[1:]  # Saltar encabezado

        for row in rows:
            celdas = row.find_all(["td", "th"])
            if len(celdas) < 2:
                continue

            # Construir dict con headers como claves
            proceso = {}
            for i, celda in enumerate(celdas):
                key = headers[i] if i < len(headers) else f"col_{i}"
                # Extraer texto y enlace si existe
                enlace = celda.find("a")
                texto = celda.get_text(strip=True)
                proceso[key] = texto
                if enlace and enlace.get("href"):
                    href = enlace["href"]
                    if not href.startswith("http"):
                        href = "http://sicc.honducompras.gob.hn" + href
                    proceso["URL"] = href

            # Campos normalizados para uso interno
            proceso["_texto_busqueda"] = " ".join(str(v) for v in proceso.values())
            proceso["_fecha_scraping"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            if proceso.get("_texto_busqueda", "").strip():
                procesos.append(proceso)

        logger.info(f"Se encontraron {len(procesos)} procesos en total.")
        return procesos

    def extraer_span_por_clase(self, html: str, class_pattern: str) -> Optional[str]:
        """Extrae el primer texto de un <span> cuyo atributo class coincide con el regex.

        class_pattern: patrón regex para buscar en el atributo class (p. ej. r"igtab_THText").
        Retorna el texto limpio o None si no se encuentra.
        """
        soup = BeautifulSoup(html, "html.parser")
        tag = soup.find("span", {"class": re.compile(class_pattern)})
        if tag:
            return tag.get_text(strip=True)
        return None

    def obtener_detalle_proceso(self, url: str) -> dict:
        """Solicita la página de detalle de un proceso y extrae información útil.

        - Busca spans con clases que empiecen por "igtab_THText" (cabeceras de pestañas)
        - Intenta localizar el bloque que contiene "Productos y/o Servicios Solicitados"
          y devuelve el texto de la tabla o contenedor siguiente cuando sea posible.
        """
        detalle = {}
        try:
            resp = self.session.get(url, timeout=config.REQUEST_TIMEOUT)
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or "utf-8"
            html = resp.text
        except requests.RequestException as e:
            logger.warning(f"No se pudo cargar detalle {url}: {e}")
            return detalle

        # Extraer primera cabecera de pestaña que coincida con el patrón
        titulo_span = self.extraer_span_por_clase(html, r"igtab_THText")
        if titulo_span:
            detalle["titulo_span"] = titulo_span

        soup = BeautifulSoup(html, "html.parser")

        # Buscar el span que contiene el texto de la pestaña concreta
        header_span = soup.find("span", string=re.compile(r"Productos\s*y/o\s*Servicios", re.I))
        if header_span:
            # Intentar encontrar la tabla o div que sigue a esa cabecera
            content_text = None
            # Primero buscar la siguiente tabla en el DOM
            next_table = header_span.find_parent()
            if next_table:
                tbl = next_table.find_next("table")
                if tbl:
                    content_text = tbl.get_text(separator=" ", strip=True)

            # Si no hay tabla, buscar el siguiente div con contenido
            if not content_text:
                div = header_span.find_next("div")
                if div:
                    content_text = div.get_text(separator=" ", strip=True)

            if content_text:
                detalle["productos_servicios"] = content_text

        return detalle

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

    def escanear(self) -> list[dict]:
        """
        Punto de entrada principal. Realiza el escaneo completo y
        retorna solo los procesos farmacéuticos.
        """
        logger.info(f"[{datetime.now().strftime('%H:%M:%S')}] Iniciando escaneo HonduCompras...")

        hoy = datetime.now()
        fecha_inicio = (hoy - timedelta(days=config.LOOKBACK_DAYS)).strftime("%d/%m/%Y")
        fecha_fin = hoy.strftime("%d/%m/%Y")

        todos = self.buscar_procesos(fecha_inicio=fecha_inicio, fecha_fin=fecha_fin)
        farmaceuticos = self.filtrar_farmaceuticos(todos)

        return farmaceuticos
