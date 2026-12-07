"""从保存的运行快照生成 Excel 工作簿。"""
from io import BytesIO
import json


def export_run_workbook(payload):
    from openpyxl import Workbook

    book = Workbook()
    events = book.active
    events.title = "事件记录"
    records = payload["records"]
    if records:
        columns = list(records[0])
        events.append(columns)
        for record in records:
            events.append([record.get(key) for key in columns])
    summary = book.create_sheet("汇总")
    for key, value in payload["summary"].items():
        summary.append([key, json.dumps(value,ensure_ascii=False) if isinstance(value,dict) else value])
    parameters = book.create_sheet("参数")
    for key, value in payload["params"].items():
        parameters.append([key,value])
    for sheet in book:
        sheet.freeze_panes = "A2"
        for cells in sheet.iter_rows():
            for cell in cells:
                if cell.data_type == "f":
                    cell.data_type = "s"
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output
