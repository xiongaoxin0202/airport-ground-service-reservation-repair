"""Build the editable M21 single-document table workbook."""
from __future__ import annotations

import json
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / "04_投稿包_SIMPAT" / "Tables_M21.xlsx"
MAIN = json.loads((ROOT / "M21_tables.json").read_text(encoding="utf8"))
APPENDIX = json.loads((ROOT / "M21_appendix_tables.json").read_text(encoding="utf8"))
TABLES = MAIN + APPENDIX


def numeric(value):
    if not isinstance(value, str):
        return value
    text = value.strip().replace(",", "")
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", text):
        return float(text) if "." in text else int(text)
    return value


def main():
    workbook = Workbook()
    workbook.remove(workbook.active)
    thin = Side(style="thin", color="000000")
    thick = Side(style="thick", color="000000")
    for index, item in enumerate(TABLES, 1):
        name = f"Table_{index}" if index <= len(MAIN) else f"Table_S{index - len(MAIN)}"
        sheet = workbook.create_sheet(name)
        headers, rows = item["headers"], item["rows"]
        ncols = len(headers)
        sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
        if index <= len(MAIN):
            title_text = f"Table {index}. {item['caption']}"
        else:
            title_text = item["caption"] if item["caption"].startswith("Table S") else f"Table S{index-len(MAIN)}. {item['caption']}"
        title = sheet.cell(1, 1, title_text)
        title.font = Font(name="Times New Roman", size=11, bold=True, color="000000")
        title.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        sheet.row_dimensions[1].height = 34
        for column, header in enumerate(headers, 1):
            cell = sheet.cell(2, column, header)
            cell.font = Font(name="Times New Roman", size=10, bold=True, color="000000")
            cell.fill = PatternFill("solid", fgColor="E7E6E6")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = Border(top=thick, bottom=thin)
        sheet.row_dimensions[2].height = 26
        for rindex, row in enumerate(rows, 3):
            for column, value in enumerate(row, 1):
                cell = sheet.cell(rindex, column, numeric(value))
                cell.font = Font(name="Times New Roman", size=10, color="000000")
                cell.alignment = Alignment(horizontal="right" if isinstance(cell.value, (int, float)) else "left",
                                           vertical="center", wrap_text=True)
                if rindex == len(rows) + 2:
                    cell.border = Border(bottom=thick)
            sheet.row_dimensions[rindex].height = 22
        for column in range(1, ncols + 1):
            lengths = [len(str(headers[column - 1]))] + [len(str(row[column - 1])) for row in rows]
            width = max(10, min(52, max(lengths) * 0.9 + 2))
            sheet.column_dimensions[get_column_letter(column)].width = width
        sheet.freeze_panes = "A3"
        sheet.sheet_view.showGridLines = False
        sheet.print_area = f"A1:{get_column_letter(ncols)}{len(rows) + 2}"
        sheet.print_title_rows = "1:2"
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_margins = PageMargins(left=.25, right=.25, top=.4, bottom=.4, header=.2, footer=.2)
        sheet.oddFooter.center.text = "Page &P of &N"
        sheet.oddFooter.center.size = 8
        sheet.oddFooter.center.font = "Times New Roman"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(OUT)
    print(json.dumps({"workbook": str(OUT), "sheets": len(workbook.sheetnames),
                      "main": len(MAIN), "appendix": len(APPENDIX)}, indent=2))


if __name__ == "__main__":
    main()
