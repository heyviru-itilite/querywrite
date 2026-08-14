"""Create the churn-risk visualizations and append them to Propel[US].

Idempotent: existing named visualizations/widgets are reused.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from data_analyst_agent.redash_toolkit.redash_client import Redash


DASHBOARD_SLUG = "propel---us"
DASHBOARD_ID = 433


def chart_options(column_mapping, series_options, chart_type="column", stacking=None,
                  legend=True, sort_x=False):
    return {
        "seriesOptions": series_options,
        "error_y": {"visible": True, "type": "data"},
        "numberFormat": "0,0[.]00",
        "minColumns": 1,
        "series": {
            "stacking": stacking,
            "error_y": {"visible": True, "type": "data"},
        },
        "globalSeriesType": chart_type,
        "yAxis": [
            {"type": "linear"},
            {"type": "linear", "opposite": True},
        ],
        "minRows": 5,
        "percentFormat": "0[.]00%",
        "sortX": sort_x,
        "defaultColumns": 3,
        "customCode": (
            "// Available variables are x, ys, element, and Plotly\n"
            "// To plot your graph call Plotly.plot(element, ...)"
        ),
        "valuesOptions": {},
        "xAxis": {"labels": {"enabled": True}, "type": "-"},
        "dateTimeFormat": "DD/MM/YY HH:mm",
        "columnMapping": column_mapping,
        "textFormat": "",
        "defaultRows": 8,
        "showDataLabels": False,
        "legend": {"enabled": legend},
    }


def ensure_visualization(redash, query_id, name, viz_type, options):
    query = redash._get(f"/api/queries/{query_id}")
    for viz in query.get("visualizations", []):
        if viz.get("name") == name and viz.get("type") == viz_type:
            return redash._post(
                f"/api/visualizations/{viz['id']}",
                {
                    "query_id": query_id,
                    "type": viz_type,
                    "name": name,
                    "description": "",
                    "options": options,
                },
            )
    return redash._post(
        "/api/visualizations",
        {
            "query_id": query_id,
            "type": viz_type,
            "name": name,
            "description": "",
            "options": options,
        },
    )


def default_table(redash, query_id):
    query = redash._get(f"/api/queries/{query_id}")
    for viz in query.get("visualizations", []):
        if viz.get("type") == "TABLE":
            return viz
    raise RuntimeError(f"Query {query_id} has no default table visualization")


def table_column(name, order, data_type="string", visible=True, number_format=None):
    column = {
        "name": name,
        "title": name,
        "visible": visible,
        "order": 100000 + order,
        "displayAs": "number" if data_type in ("integer", "float") else data_type,
        "type": data_type,
        "alignContent": "right" if data_type in ("integer", "float") else "left",
        "allowSearch": False,
        "allowHTML": True,
        "highlightLinks": False,
    }
    if number_format:
        column["numberFormat"] = number_format
    return column


def configure_table(redash, visualization, columns, items_per_page=15):
    return redash._post(
        f"/api/visualizations/{visualization['id']}",
        {
            "type": "TABLE",
            "name": visualization.get("name") or "Table",
            "description": visualization.get("description") or "",
            "options": {
                "autoHeight": True,
                "minColumns": 2,
                "itemsPerPage": items_per_page,
                "defaultColumns": 3,
                "defaultRows": 12,
                "columns": columns,
            },
        },
    )


def parameter_mappings(enabled):
    if not enabled:
        return {}
    return {
        name: {
            "type": "dashboard-level",
            "mapTo": name,
            "name": name,
            "value": None,
            "title": "",
        }
        for name in ("client_id", "start_date", "end_date")
    }


def widget_position(row, col, size_x, size_y, min_x=1, min_y=1):
    return {
        "autoHeight": False,
        "sizeX": size_x,
        "sizeY": size_y,
        "maxSizeY": 1000,
        "maxSizeX": 6,
        "minSizeY": min_y,
        "minSizeX": min_x,
        "col": col,
        "row": row,
    }


def ensure_widget(redash, dashboard, visualization, row, col, size_x, size_y,
                  filtered=False):
    viz_id = visualization["id"]
    for widget in dashboard.get("widgets", []):
        if (widget.get("visualization") or {}).get("id") == viz_id:
            return widget
    return redash._post(
        "/api/widgets",
        {
            "dashboard_id": DASHBOARD_ID,
            "visualization_id": viz_id,
            "text": "",
            "width": 1,
            "options": {
                "position": widget_position(row, col, size_x, size_y),
                "isHidden": False,
                "parameterMappings": parameter_mappings(filtered),
            },
        },
    )


def ensure_header(redash, dashboard, row):
    marker = "## Customer Churn Risk & Support Friction"
    for widget in dashboard.get("widgets", []):
        if marker in (widget.get("text") or ""):
            return widget
    return redash._post(
        "/api/widgets",
        {
            "dashboard_id": DASHBOARD_ID,
            "visualization_id": None,
            "text": (
                f"{marker}\n\n"
                "The portfolio leaderboard is a live rolling four-month view. "
                "The user, saga, issue, trend, and data-quality widgets follow "
                "the dashboard client and date filters."
            ),
            "width": 1,
            "options": {
                "position": widget_position(row, 0, 6, 3),
                "isHidden": False,
                "parameterMappings": {},
            },
        },
    )


def main():
    redash = Redash()
    dashboard = redash._get(f"/api/dashboards/{DASHBOARD_SLUG}")

    risk_table = default_table(redash, 5903)
    users_table = default_table(redash, 5904)
    sagas_table = default_table(redash, 5905)
    quality_table = default_table(redash, 5908)

    risk_table = configure_table(
        redash,
        risk_table,
        [
            table_column("Risk Rank", 0, "integer"),
            table_column("Client ID", 1, "integer"),
            table_column("Client", 2),
            table_column("Risk Score", 3, "float", number_format="0.00"),
            table_column("Risk Level", 4),
            table_column("Chats", 5, "integer"),
            table_column("Estimated CSAT (1-5)", 6, "float", number_format="0.00"),
            table_column("Stuck Repeat %", 7, "float", number_format="0.0"),
            table_column("Monthly Chat Trend", 8, "float", number_format="0.00"),
            table_column("Top Issue", 9),
            table_column("Worst Saga Trip", 10, visible=False),
            table_column("Worst Saga Contacts", 11, "integer", visible=False),
            table_column("Unresolved %", 12, "float", visible=False),
            table_column("Latest Chat", 13, "datetime", visible=False),
            table_column("CSAT Risk Points", 14, "float", visible=False),
            table_column("Repeat Risk Points", 15, "float", visible=False),
            table_column("Trend Risk Points", 16, "float", visible=False),
            table_column("Saga Risk Points", 17, "float", visible=False),
        ],
        items_per_page=15,
    )
    users_table = configure_table(
        redash,
        users_table,
        [
            table_column("Client ID", 0, "integer"),
            table_column("Client", 1),
            table_column("User Email", 2),
            table_column("Chats", 3, "integer"),
            table_column("Trips", 4, "integer"),
            table_column("Unresolved %", 5, "float", number_format="0.0"),
            table_column("Stuck Repeats", 6, "integer"),
            table_column("Top Issue", 7),
            table_column("Latest Chat", 8, "datetime"),
        ],
        items_per_page=10,
    )
    sagas_table = configure_table(
        redash,
        sagas_table,
        [
            table_column("Client ID", 0, "integer"),
            table_column("Client", 1),
            table_column("Trip ID", 2),
            table_column("Contacts", 3, "integer"),
            table_column("Unresolved", 4, "integer"),
            table_column("Escalated", 5, "integer"),
            table_column("Dominant Issue", 6),
            table_column("User Email(s)", 7),
            table_column("First Contact", 8, "datetime"),
            table_column("Latest Contact", 9, "datetime"),
        ],
        items_per_page=10,
    )
    quality_table = configure_table(
        redash,
        quality_table,
        [
            table_column("Total Chats", 0, "integer"),
            table_column("Attributed Chats", 1, "integer", visible=False),
            table_column("Attributed %", 2, "float", number_format="0.0"),
            table_column("Unattributed Chats", 3, "integer", visible=False),
            table_column("Unattributed %", 4, "float", number_format="0.0"),
            table_column("Missing Trip", 5, "integer"),
            table_column("Missing Email", 6, "integer"),
            table_column("Unmatched Client", 7, "integer"),
            table_column("Clients Covered", 8, "integer"),
            table_column("First Chat", 9, "datetime", visible=False),
            table_column("Latest Chat", 10, "datetime"),
        ],
        items_per_page=5,
    )

    risk_driver_chart = ensure_visualization(
        redash,
        5903,
        "Risk Score Drivers",
        "CHART",
        chart_options(
            {
                "Client": "x",
                "CSAT Risk Points": "y",
                "Repeat Risk Points": "y",
                "Trend Risk Points": "y",
                "Saga Risk Points": "y",
            },
            {
                "CSAT Risk Points": {
                    "zIndex": 0, "index": 0, "type": "column",
                    "color": "#E92828", "yAxis": 0,
                },
                "Repeat Risk Points": {
                    "zIndex": 1, "index": 1, "type": "column",
                    "color": "#FB8D3D", "yAxis": 0,
                },
                "Trend Risk Points": {
                    "zIndex": 2, "index": 2, "type": "column",
                    "color": "#7C3AED", "yAxis": 0,
                },
                "Saga Risk Points": {
                    "zIndex": 3, "index": 3, "type": "column",
                    "color": "#494949", "yAxis": 0,
                },
            },
            chart_type="column",
            stacking="normal",
            legend=True,
            sort_x=False,
        ),
    )

    issue_chart = ensure_visualization(
        redash,
        5906,
        "Support Issue Mix",
        "CHART",
        chart_options(
            {
                "Issue": "x",
                "Chats": "y",
                "Client": "series",
            },
            {
                "Chats": {
                    "zIndex": 0, "index": 0, "type": "column",
                    "color": "#356AFF", "yAxis": 0,
                },
            },
            chart_type="column",
            stacking=None,
            legend=True,
            sort_x=False,
        ),
    )

    trend_chart = ensure_visualization(
        redash,
        5907,
        "Monthly Support Volume",
        "CHART",
        chart_options(
            {
                "Month": "x",
                "Chats": "y",
                "Client": "series",
            },
            {
                "Chats": {
                    "zIndex": 0, "index": 0, "type": "line",
                    "color": "#7C3AED", "yAxis": 0,
                },
            },
            chart_type="line",
            stacking=None,
            legend=True,
            sort_x=False,
        ),
    )

    quality_counter = ensure_visualization(
        redash,
        5908,
        "Unattributed Chat Rate",
        "COUNTER",
        {
            "rowNumber": 1,
            "stringDecChar": ".",
            "defaultColumns": 2,
            "stringSuffix": "%",
            "stringDecimal": 1,
            "counterColName": "Unattributed %",
            "defaultRows": 5,
            "stringThouSep": ",",
            "targetRowNumber": 1,
        },
    )

    rows = [
        (widget.get("options") or {}).get("position", {}).get("row", 0)
        + (widget.get("options") or {}).get("position", {}).get("sizeY", 1)
        for widget in dashboard.get("widgets", [])
    ]
    base_row = max(rows or [0]) + 1

    ensure_header(redash, dashboard, base_row)
    ensure_widget(redash, dashboard, risk_table, base_row + 3, 0, 4, 10)
    ensure_widget(redash, dashboard, risk_driver_chart, base_row + 3, 4, 2, 10)
    ensure_widget(redash, dashboard, users_table, base_row + 13, 0, 3, 9, filtered=True)
    ensure_widget(redash, dashboard, sagas_table, base_row + 13, 3, 3, 9, filtered=True)
    ensure_widget(redash, dashboard, issue_chart, base_row + 22, 0, 3, 9, filtered=True)
    ensure_widget(redash, dashboard, trend_chart, base_row + 22, 3, 3, 9, filtered=True)
    ensure_widget(redash, dashboard, quality_counter, base_row + 31, 0, 2, 5, filtered=True)
    ensure_widget(redash, dashboard, quality_table, base_row + 31, 2, 4, 5, filtered=True)

    print(
        {
            "dashboard": f"{redash.url}/dashboard/{DASHBOARD_SLUG}",
            "base_row": base_row,
            "visualizations": {
                "risk_driver": risk_driver_chart["id"],
                "issue_mix": issue_chart["id"],
                "monthly_volume": trend_chart["id"],
                "quality_counter": quality_counter["id"],
            },
        }
    )


if __name__ == "__main__":
    main()
