"""根据 results 中的 SQL 输出生成可编辑的 Power BI 项目。"""

import base64
import csv
import hashlib
import json
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POWERBI = ROOT / "powerbi"
REPORT = POWERBI / "Ecommerce.Report"
MODEL = POWERBI / "Ecommerce.SemanticModel"
DEFINITION = REPORT / "definition"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"

TABLES = {
    "销售明细": ("sales_fact", [
        ("order_id", "订单编号", "string"), ("month", "销售月份", "string"),
        ("category", "销售品类", "string"), ("buyer_type", "订单类型", "string"),
        ("net_sales", "净额", "decimal"), ("positive_line", "有正净额", "int64"),
    ], [
        ("净销售额", "SUM('销售明细'[净额])", "#,##0.00"),
        ("有效订单量", "CALCULATE(DISTINCTCOUNT('销售明细'[订单编号]), '销售明细'[有正净额] = 1)", "#,##0"),
        ("客单价", "DIVIDE([净销售额], [有效订单量])", "#,##0.00"),
    ]),
    "首购队列": ("cohort_fact", [
        ("customer_id", "用户编号", "string"), ("cohort_month", "首购月份", "string"),
        ("first_category", "首购品类", "string"), ("eligible", "观察期完整", "int64"),
        ("repurchased", "已复购", "int64"),
    ], [
        ("首购用户", "COUNTROWS('首购队列')", "#,##0"),
        ("符合观察条件", "SUM('首购队列'[观察期完整])", "#,##0"),
        ("30 天内复购人数", "COALESCE(SUM('首购队列'[已复购]), 0)", "#,##0"),
        ("30 天复购率", "DIVIDE([30 天内复购人数], [符合观察条件])", "0.0%"),
    ]),
    "销售拆解": ("month_drivers", [
        ("month", "对比月份", "string"), ("sales_change", "净销售额环比变动", "decimal"),
        ("volume_effect", "订单量影响", "decimal"), ("aov_effect", "客单价影响", "decimal"),
    ], []),
    "品类拆解": ("category_drivers", [
        ("month", "品类对比月份", "string"), ("category", "品类", "string"),
        ("sales_change", "品类环比变动", "decimal"),
    ], []),
    "订单类型拆解": ("buyer_drivers", [
        ("month", "订单类型对比月份", "string"), ("buyer_type", "订单类型", "string"),
        ("sales_change", "订单类型环比变动", "decimal"),
    ], []),
}

TYPES = {
    "string": ("type text", str),
    "int64": ("Int64.Type", int),
    "decimal": ("Currency.Type", float),
}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def with_schema(path, **values):
    return {"$schema": f"{SCHEMA}{path}/schema.json", **values}


def report_schema(path, **values):
    return with_schema(f"item/report/definition/{path}", **values)


def build_table(name, source, fields, measures):
    with (ROOT / "results" / f"{source}.csv").open(encoding="utf-8-sig", newline="") as file:
        rows = [[TYPES[kind][1](row[key]) if row[key] != "" else None
                 for key, _, kind in fields] for row in csv.DictReader(file)]
    payload = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    compressor = zlib.compressobj(wbits=-15)
    compressed = base64.b64encode(compressor.compress(payload) + compressor.flush()).decode()
    names = ", ".join(f'"{column}"' for _, column, _ in fields)
    conversions = ", ".join(f'{{"{column}", {TYPES[kind][0]}}}' for _, column, kind in fields)
    m_query = [
        "let",
        f'    Data = Json.Document(Binary.Decompress(Binary.FromText("{compressed}", BinaryEncoding.Base64), Compression.Deflate)),',
        f'    Rows = Table.FromRows(Data, {{{names}}}),',
        f'    Typed = Table.TransformColumnTypes(Rows, {{{conversions}}}, "en-US")',
        "in",
        "    Typed",
    ]
    columns = []
    for _, column, kind in fields:
        metadata = {"name": column, "sourceColumn": column, "dataType": kind,
                    "summarizeBy": "none" if kind == "string" or measures else "sum"}
        if kind == "decimal":
            metadata["formatString"] = "#,##0.00"
        if column in ("净额", "有正净额", "观察期完整", "已复购"):
            metadata["isHidden"] = True
        columns.append(metadata)
    return {
        "name": name,
        "columns": columns,
        "measures": [{"name": label, "expression": formula, "formatString": display}
                     for label, formula, display in measures],
        "partitions": [{"name": name, "mode": "import",
                        "source": {"type": "m", "expression": m_query}}],
    }


def model_project():
    write_json(MODEL / "definition.pbism", with_schema(
        "item/semanticModel/definitionProperties/1.0.0", version="4.0", settings={}))
    write_json(MODEL / "model.bim", {
        "name": "Ecommerce", "compatibilityLevel": 1600,
        "model": {
            "culture": "zh-CN", "sourceQueryCulture": "en-US",
            "defaultPowerBIDataSourceVersion": "powerBI_V3",
            "tables": [build_table(name, *definition) for name, definition in TABLES.items()],
            "relationships": [
                {"name": "category_month", "fromTable": "品类拆解", "fromColumn": "品类对比月份",
                 "toTable": "销售拆解", "toColumn": "对比月份"},
                {"name": "buyer_month", "fromTable": "订单类型拆解", "fromColumn": "订单类型对比月份",
                 "toTable": "销售拆解", "toColumn": "对比月份"},
            ],
            "annotations": [{"name": "PBI_QueryOrder",
                             "value": json.dumps(list(TABLES), ensure_ascii=False)}],
        },
    })


def literal(value):
    return {"expr": {"Literal": {"Value": value}}}


def text_value(text):
    return literal("'" + text.replace("'", "''") + "'")


def settings(**properties):
    return [{"properties": properties}]


def color(hex_color):
    return {"solid": {"color": text_value(hex_color)}}


def ref(table, column, kind="Column"):
    function = {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}
    field = {kind if kind != "Sum" else "Column": function}
    display = f"{table}.{column}"
    if kind == "Sum":
        field = {"Aggregation": {"Expression": field, "Function": 0}}
        display = f"Sum({display})"
    return {"field": field, "queryRef": display, "nativeQueryRef": column}


def visual(page, index, kind, position, roles=None, *, title=None, objects=None, sort=None):
    x, y, width, height = position
    name = hashlib.sha1(f"{page}/{index}".encode()).hexdigest()[:20]
    container = {"visualType": kind}
    if roles:
        container["query"] = {"queryState": {role: {"projections": projections}
                                             for role, projections in roles.items()}}
        if sort:
            projection, direction = sort
            container["query"]["sortDefinition"] = {
                "sort": [{"field": projection["field"], "direction": direction}],
                "isDefaultSort": True,
            }
    if objects:
        container["objects"] = objects
    if title:
        container["visualContainerObjects"] = {
            "title": settings(show=literal("true"), text=text_value(title),
                              fontColor=color("#122844"), fontSize=literal("13D"))
        }
    write_json(DEFINITION / "pages" / page / "visuals" / name / "visual.json", report_schema(
        "visualContainer/2.9.0", name=name,
        position={"x": x, "y": y, "z": index * 100, "width": width, "height": height,
                  "tabOrder": index * 100},
        visual=container,
    ))


def text_box(page, index, position, text, size, hex_color="#122844"):
    visual(page, index, "textbox", position, objects={"general": [{
        "properties": {"paragraphs": [{"textRuns": [{
            "value": text,
            "textStyle": {"fontFamily": "Segoe UI", "fontSize": f"{size}px", "color": hex_color},
        }], "horizontalTextAlignment": "left"}]},
    }]})


def slicer(page, index, position, table, field):
    visual(page, index, "slicer", position, {"Values": [ref(table, field)]}, objects={
        "data": settings(mode=text_value("Dropdown")),
        "header": settings(show=literal("true"), text=text_value(field)),
    })


def chart(page, index, kind, position, title, axis, values, direction="Ascending"):
    sort_by = axis if direction == "Ascending" else values[0]
    visual(page, index, kind, position, {"Category": [axis], "Y": values},
           title=title, sort=(sort_by, direction))


def cards(page, index, position, table, *labels):
    visual(page, index, "cardVisual", position, {"Data": [ref(table, label, "Measure")
                                                          for label in labels]})


def page_setup(page, label, detail):
    write_json(DEFINITION / "pages" / page / "page.json", report_schema(
        "page/2.1.0", name=page, displayName=label, displayOption="FitToPage", width=1280, height=760))
    text_box(page, 1, (25, 14, 1175, 42), label, 29)
    text_box(page, 2, (25, 58, 1175, 30), detail, 14, "#4B637A")


def sales_page(page):
    name = "销售明细"
    page_setup(page, "销售概览", "模拟数据 · 2025 年 1–6 月 · 金额单位为元")
    for i, label in enumerate(("销售月份", "销售品类", "订单类型")):
        slicer(page, 3 + i, (25 + 230 * i, 98, 215, 76), name, label)
    cards(page, 6, (25, 188, 1230, 116), name, "净销售额", "有效订单量", "客单价")
    net = ref(name, "净销售额", "Measure")
    chart(page, 7, "clusteredColumnChart", (25, 323, 708, 385), "月度净销售额",
          ref(name, "销售月份"), [net])
    chart(page, 8, "clusteredBarChart", (749, 323, 506, 385), "按品类查看净销售额",
          ref(name, "销售品类"), [net], "Descending")


def driver_page(page):
    page_setup(page, "销售环比拆解", "金额单位为元 · 订单量影响与客单价影响加总得到整体变动")
    name = "销售拆解"
    slicer(page, 3, (25, 98, 240, 76), name, "对比月份")
    visual(page, 4, "tableEx", (25, 190, 1230, 220), {"Values": [
        ref(name, "对比月份"), ref(name, "净销售额环比变动", "Sum"),
        ref(name, "订单量影响", "Sum"), ref(name, "客单价影响", "Sum")]},
        title="按月份查看环比变动", sort=(ref(name, "对比月份"), "Ascending"))
    for index, (table, field, label, x, width) in enumerate((
        ("品类拆解", "品类", "品类环比变动", 25, 650),
        ("订单类型拆解", "订单类型", "订单类型环比变动", 695, 560),
    ), 5):
        chart(page, index, "clusteredBarChart", (x, 426, width, 294), label,
              ref(table, field), [ref(table, label, "Sum")], "Descending")


def retention_page(page):
    name = "首购队列"
    page_setup(page, "首购后 30 天复购", "按首购月份和首购主品类分组 · 数据截至 2025-07-15")
    slicer(page, 3, (25, 98, 215, 76), name, "首购月份")
    slicer(page, 4, (255, 98, 215, 76), name, "首购品类")
    cards(page, 5, (25, 188, 1230, 116), name, "首购用户", "符合观察条件", "30 天内复购人数", "30 天复购率")
    rate = ref(name, "30 天复购率", "Measure")
    chart(page, 6, "clusteredColumnChart", (25, 323, 708, 390), "按首购月份查看复购率",
          ref(name, "首购月份"), [rate])
    chart(page, 7, "clusteredBarChart", (749, 323, 506, 390), "按首购品类查看复购率",
          ref(name, "首购品类"), [rate], "Descending")


def main():
    model_project()
    write_json(POWERBI / "Ecommerce.pbip", with_schema(
        "pbip/pbipProperties/1.0.0", version="1.0", artifacts=[{"report": {"path": REPORT.name}}],
        settings={"enableAutoRecovery": True}))
    write_json(REPORT / "definition.pbir", with_schema(
        "item/report/definitionProperties/2.0.0", version="4.0",
        datasetReference={"byPath": {"path": f"../{MODEL.name}"}}))
    write_json(DEFINITION / "version.json", report_schema("versionMetadata/1.0.0", version="2.0.0"))
    write_json(DEFINITION / "report.json", report_schema("report/3.3.0", themeCollection={
        "baseTheme": {"name": "CY25SU12", "type": "SharedResources",
                      "reportVersionAtImport": {"visual": "2.5.0", "report": "3.1.0", "page": "2.3.0"}},
    }))
    pages = [(hashlib.sha1(function.__name__.encode()).hexdigest()[:20], function)
             for function in (sales_page, driver_page, retention_page)]
    write_json(DEFINITION / "pages" / "pages.json", report_schema(
        "pagesMetadata/1.1.0", pageOrder=[page for page, _ in pages], activePageName=pages[0][0]))
    for page, function in pages:
        function(page)


if __name__ == "__main__":
    main()
