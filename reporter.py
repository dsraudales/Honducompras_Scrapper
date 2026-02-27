"""
reporter.py - Generador de reportes Excel diarios
Recopila todos los procesos farmacéuticos encontrados en el día
"""

import os
import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

# Almacén en memoria de procesos del día
_procesos_del_dia: list[dict] = []
_expedientes_vistos: set[str] = set()


def registrar_procesos(procesos: list[dict]):
    """Agrega nuevos procesos al registro del día (sin duplicados)."""
    nuevos = 0
    for p in procesos:
        # Usar expediente + descripción como ID único
        clave = _generar_clave(p)
        if clave not in _expedientes_vistos:
            _expedientes_vistos.add(clave)
            _procesos_del_dia.append(p)
            nuevos += 1
    logger.info(f"Registrados {nuevos} proceso(s) nuevos. Total del día: {len(_procesos_del_dia)}")


def _generar_clave(proceso: dict) -> str:
    expediente = next((v for k, v in proceso.items()
                       if "expediente" in k.lower() and not k.startswith("_")), "")
    descripcion = next((v for k, v in proceso.items()
                        if "descripci" in k.lower() and not k.startswith("_")), "")
    return f"{expediente}|{descripcion[:50]}".strip()


def obtener_procesos_del_dia() -> list[dict]:
    return list(_procesos_del_dia)


def limpiar_registro_diario():
    """Limpia el registro para el nuevo día."""
    global _procesos_del_dia, _expedientes_vistos
    _procesos_del_dia = []
    _expedientes_vistos = set()
    logger.info("Registro diario limpiado.")


def generar_reporte_excel(output_dir: str = "reports") -> Optional[str]:
    """
    Genera el reporte Excel del día con todos los procesos encontrados.
    Retorna la ruta del archivo generado.
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import (Font, PatternFill, Alignment,
                                      Border, Side, GradientFill)
        from openpyxl.utils import get_column_letter
        from openpyxl.chart import BarChart, Reference
    except ImportError:
        logger.error("openpyxl no instalado. Ejecuta: pip install openpyxl")
        return None

    os.makedirs(output_dir, exist_ok=True)

    hoy = datetime.now()
    nombre_archivo = f"honducompras_farma_{hoy.strftime('%Y%m%d')}.xlsx"
    ruta = os.path.join(output_dir, nombre_archivo)

    wb = Workbook()

    # ---- Hoja 1: Listado completo ----
    ws = wb.active
    ws.title = "Procesos Farmacéuticos"

    # Colores institucionales HonduCompras
    AZUL_HEADER = "1A3F6F"
    AZUL_CLARO = "2D6FAD"
    GRIS_FILA_PAR = "EBF3FB"
    AMARILLO_ACENTO = "FBB040"

    # --- Encabezado del reporte ---
    ws.merge_cells("A1:I1")
    titulo = ws["A1"]
    titulo.value = "REPORTE DIARIO — HONDUCOMPRAS SECTOR FARMACÉUTICO"
    titulo.font = Font(name="Calibri", bold=True, size=14, color="FFFFFF")
    titulo.fill = PatternFill("solid", fgColor=AZUL_HEADER)
    titulo.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 30

    ws.merge_cells("A2:I2")
    subtitulo = ws["A2"]
    subtitulo.value = (
        f"Fecha: {hoy.strftime('%d/%m/%Y')}  |  "
        f"Total procesos encontrados: {len(_procesos_del_dia)}  |  "
        f"Generado: {hoy.strftime('%H:%M:%S')}"
    )
    subtitulo.font = Font(name="Calibri", size=10, color="FFFFFF", italic=True)
    subtitulo.fill = PatternFill("solid", fgColor=AZUL_CLARO)
    subtitulo.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 18

    # --- Columnas fijas del reporte ---
    columnas_fijas = [
        ("N°", 5),
        ("Expediente", 18),
        ("Descripción del Proceso", 45),
        ("Institución", 25),
        ("Modalidad", 18),
        ("Etapa", 18),
        ("Fecha Publicación", 16),
        ("Keywords Detectadas", 25),
        ("URL / Enlace", 40),
    ]

    # Estilos de encabezado de columnas
    borde = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin")
    )
    header_font = Font(name="Calibri", bold=True, size=10, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1D4E89")
    header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

    HEADER_ROW = 4
    for col_idx, (col_nombre, col_ancho) in enumerate(columnas_fijas, 1):
        cell = ws.cell(row=HEADER_ROW, column=col_idx, value=col_nombre)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_align
        cell.border = borde
        ws.column_dimensions[get_column_letter(col_idx)].width = col_ancho
    ws.row_dimensions[HEADER_ROW].height = 20

    # --- Filas de datos ---
    fuente_dato = Font(name="Calibri", size=9)
    alinear_izq = Alignment(vertical="top", wrap_text=True)
    alinear_centro = Alignment(horizontal="center", vertical="top")
    fill_par = PatternFill("solid", fgColor=GRIS_FILA_PAR)
    fill_impar = PatternFill("solid", fgColor="FFFFFF")

    for i, proceso in enumerate(_procesos_del_dia, 1):
        fila = HEADER_ROW + i
        fill = fill_par if i % 2 == 0 else fill_impar
        ws.row_dimensions[fila].height = 30

        def _extraer(keyword: str, default: str = "—") -> str:
            for k, v in proceso.items():
                if k.startswith("_"):
                    continue
                if keyword.lower() in k.lower():
                    return str(v)[:200] if v else default
            return default

        expediente = _extraer("expediente")
        descripcion = _extraer("descripci")
        institucion = _extraer("instituci")
        modalidad = _extraer("modalidad")
        etapa = _extraer("etapa")
        fecha_pub = _extraer("fecha")
        keywords = ", ".join(proceso.get("_keywords_encontradas", [])[:6])
        url = proceso.get("URL", "")
        fecha_scraping = proceso.get("_fecha_scraping", "")

        valores = [i, expediente, descripcion, institucion,
                   modalidad, etapa, fecha_pub or fecha_scraping, keywords, url]

        for col_idx, valor in enumerate(valores, 1):
            cell = ws.cell(row=fila, column=col_idx, value=valor)
            cell.font = fuente_dato
            cell.fill = fill
            cell.border = borde
            if col_idx == 1:
                cell.alignment = alinear_centro
            else:
                cell.alignment = alinear_izq

        # Hipervínculo en la URL
        if url:
            url_cell = ws.cell(row=fila, column=9)
            url_cell.value = "Ver proceso"
            url_cell.hyperlink = url
            url_cell.font = Font(name="Calibri", size=9, color="0563C1", underline="single")

    # Fila de totales
    total_row = HEADER_ROW + len(_procesos_del_dia) + 1
    ws.merge_cells(f"A{total_row}:B{total_row}")
    total_cell = ws[f"A{total_row}"]
    total_cell.value = f"TOTAL: {len(_procesos_del_dia)} proceso(s)"
    total_cell.font = Font(name="Calibri", bold=True, size=10, color="FFFFFF")
    total_cell.fill = PatternFill("solid", fgColor=AZUL_HEADER)
    total_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[total_row].height = 18

    # Congelar paneles
    ws.freeze_panes = f"A{HEADER_ROW + 1}"

    # ---- Hoja 2: Resumen por institución ----
    ws2 = wb.create_sheet("Resumen por Institución")
    ws2.merge_cells("A1:D1")
    ws2["A1"].value = "Resumen por Institución"
    ws2["A1"].font = Font(bold=True, size=12, color="FFFFFF")
    ws2["A1"].fill = PatternFill("solid", fgColor=AZUL_HEADER)
    ws2["A1"].alignment = Alignment(horizontal="center")

    # Contar por institución
    conteo_inst: dict[str, int] = {}
    for p in _procesos_del_dia:
        inst = next((v for k, v in p.items()
                     if "instituci" in k.lower() and not k.startswith("_")), "Desconocida")
        conteo_inst[inst] = conteo_inst.get(inst, 0) + 1

    headers_res = ["Institución", "Cantidad", "% del Total"]
    for col, h in enumerate(headers_res, 1):
        c = ws2.cell(row=2, column=col, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=AZUL_CLARO)
        c.alignment = Alignment(horizontal="center")
        ws2.column_dimensions[get_column_letter(col)].width = [40, 12, 14][col - 1]

    for i, (inst, cnt) in enumerate(sorted(conteo_inst.items(),
                                            key=lambda x: -x[1]), 3):
        pct = (cnt / len(_procesos_del_dia) * 100) if _procesos_del_dia else 0
        ws2.cell(row=i, column=1, value=inst)
        ws2.cell(row=i, column=2, value=cnt)
        ws2.cell(row=i, column=3, value=round(pct, 1))
        fill = fill_par if (i % 2 == 0) else fill_impar
        for c in range(1, 4):
            ws2.cell(row=i, column=c).fill = fill
            ws2.cell(row=i, column=c).border = borde

    # ---- Hoja 3: Resumen por modalidad ----
    ws3 = wb.create_sheet("Resumen por Modalidad")
    ws3.merge_cells("A1:C1")
    ws3["A1"].value = "Resumen por Modalidad de Compra"
    ws3["A1"].font = Font(bold=True, size=12, color="FFFFFF")
    ws3["A1"].fill = PatternFill("solid", fgColor=AZUL_HEADER)
    ws3["A1"].alignment = Alignment(horizontal="center")

    conteo_mod: dict[str, int] = {}
    for p in _procesos_del_dia:
        mod = next((v for k, v in p.items()
                    if "modalidad" in k.lower() and not k.startswith("_")), "Desconocida")
        conteo_mod[mod] = conteo_mod.get(mod, 0) + 1

    for col, h in enumerate(["Modalidad", "Cantidad"], 1):
        c = ws3.cell(row=2, column=col, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=AZUL_CLARO)
        ws3.column_dimensions[get_column_letter(col)].width = 35 if col == 1 else 12

    for i, (mod, cnt) in enumerate(sorted(conteo_mod.items(),
                                           key=lambda x: -x[1]), 3):
        ws3.cell(row=i, column=1, value=mod)
        ws3.cell(row=i, column=2, value=cnt)
        fill = fill_par if (i % 2 == 0) else fill_impar
        for c in range(1, 3):
            ws3.cell(row=i, column=c).fill = fill
            ws3.cell(row=i, column=c).border = borde

    wb.save(ruta)
    logger.info(f"✅ Reporte Excel generado: {ruta}")
    return ruta
