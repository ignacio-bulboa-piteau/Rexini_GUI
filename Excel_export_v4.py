# -*- coding: utf-8 -*-
''' 
              Rexini Post Processor v4 - Excel export
           author: Ignacio Bulboa-Foronda
        Junior Hydrogeologist - Groundwater Modeler
               Piteau associates
                 ibulboa@piteau.com

Exporta niveles simulados vs observados con el mismo formato que Patatita
Postprocessor: hoja "Data" con 5 columnas por sensor
(Date_<s>_OBS, <s>_OBS, Date_<s>_SIM, <s>_SIM, <s>_Sensor) y graficos de
dispersion nativos de Excel (uno por piezometro o grupo de piezometros).
Se genera un libro por modelo (DAC).
'''
import math
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import openpyxl
from openpyxl.chart import ScatterChart, Reference, Series
from openpyxl.chart.text import RichText
from openpyxl.drawing.text import Paragraph, ParagraphProperties, CharacterProperties, Font
from openpyxl.chart.axis import ChartLines
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.layout import Layout, ManualLayout
from openpyxl.drawing.line import LineProperties
from openpyxl.utils.datetime import to_excel

SINGLE_OBS_COLOR = "FF8A00"
SINGLE_SIM_COLOR = "3D85C6"
SINGLE_SENSOR_COLOR = "FF8A00"

MULTI_SENSOR_COLORS = [
    "00008B", "FF8A00", "7CFC00", "FFDB58", "87CEEB",
    "90EE90", "D3D3D3", "006400", "FF6961", "8B0000",
]

#Valores por defecto del estilo de los graficos (mismos que Patatita)
DEFAULT_EXCEL_CONFIG = {
    "use_piezo_info_file": False,
    "piezo_info_path": None,
    "only_update_file": False,
    "plot_sensor_elevation": True,
    "split_zones": True,
    "plot_obs": True,
    "auto_x_limits": True,
    "x_min_date": None,
    "x_max_date": None,
    "x_mayor_unit": 365.25,
    "x_time_unit": "days",
    "x_label_format": "yyyy",
    "x_title_font": "Arial",
    "x_title_size": 1000,
    "chart_title_font": "Arial",
    "chart_title_size": 1600,
    "chart_title_bold": True,
    "scale_y_axis": True,
    "scale_y_axis_min_ajust": 200,
    "scale_y_axis_max_ajust": 200,
    "y_title": "Water Level (m amsl)",
    "y_title_font": "Arial",
    "y_title_size": 1100,
    "y_title_bold": True,
    "y_label_font": "Arial",
    "y_label_size": 1000,
    "legend_pos": "b",
    "legend_font": "Arial",
    "legend_bold": False,
    "legend_size": 700,
    "number_of_lines": 10,
}

PIEZO_INFO_COLUMNS = ["Name", "Piezo_name", "Sensor_elevation", "Zone"]


#%% Piezo info
def load_piezo_info(config, obs_df):
    '''Devuelve la tabla Name / Piezo_name / Sensor_elevation / Zone.
    Con fichero de piezo info se usa tal cual (como en Patatita); sin el se
    construye desde headObservationData (Zone del CSV si existe).'''
    if config["use_piezo_info_file"]:
        path = Path(config["piezo_info_path"] or "")
        if not path.is_file():
            raise FileNotFoundError("piezo info file does not exist: {}".format(path))
        piezo_info = pd.read_excel(path)
        missing = set(PIEZO_INFO_COLUMNS) - set(piezo_info.columns)
        if missing:
            raise ValueError("Missing columns in piezo info: {}".format(missing))
        piezo_info = piezo_info.copy()
        piezo_info.drop_duplicates(subset="Name", inplace=True)
        for column in ("Name", "Piezo_name", "Zone"):
            piezo_info[column] = piezo_info[column].astype(str).str.strip()
        piezo_info.sort_values(by=["Piezo_name", "Sensor_elevation"], ascending=[True, False], inplace=True)
        piezo_info.reset_index(drop=True, inplace=True)
        return piezo_info, config

    #Sin piezo info no hay cota de sensor (igual que Patatita)
    config = dict(config, plot_sensor_elevation=False)
    names = sorted(obs_df["Name"].astype(str).str.strip().unique())
    if "Zone" in obs_df.columns:
        zone_by_name = (obs_df.assign(Name=obs_df["Name"].astype(str).str.strip())
                        .drop_duplicates("Name").set_index("Name")["Zone"].astype(str).str.strip())
        zones_ = [zone_by_name.get(n, "No_Zone") for n in names]
    else:
        zones_ = ["No_Zone"] * len(names)
    piezo_info = pd.DataFrame({"Name": names, "Piezo_name": names,
                               "Sensor_elevation": np.nan, "Zone": zones_})
    return piezo_info, config


#%% Data table
def build_final_df(piezo_info, sim_df, sim_dates, obs_df):
    '''Construye la tabla con 5 columnas por sensor (formato Patatita).'''
    obs_df = obs_df.assign(Name=obs_df["Name"].astype(str).str.strip())
    obs_groups = {name: grp for name, grp in obs_df.groupby("Name")}
    sim_dates = pd.Series(pd.to_datetime(sim_dates))

    columns = {}
    for _, row in piezo_info.iterrows():
        pob = row["Name"]
        obs = obs_groups[pob].sort_values("ShortDate")
        columns["Date_{}_OBS".format(pob)] = pd.Series(pd.to_datetime(obs["ShortDate"]).values)
        columns["{}_OBS".format(pob)] = pd.Series(obs["Head"].astype(float).values)
        columns["Date_{}_SIM".format(pob)] = sim_dates
        columns["{}_SIM".format(pob)] = pd.Series(sim_df[pob].astype(float).values)
        columns["{}_Sensor".format(pob)] = pd.Series([row["Sensor_elevation"]] * len(sim_dates), dtype=float)
    return pd.concat(columns, axis=1)


def select_sensors(piezo_info, sim_columns, obs_df, log, strict=True):
    '''Aplica las mismas validaciones que Patatita: con fichero de piezo info,
    todo sensor debe existir en el modelo (si no, error). Sin el, los puntos
    del CSV que no existen en el modelo se omiten. Los sensores sin datos
    observados tambien se omiten.'''
    sim_columns = set(sim_columns)
    missing_sim = [n for n in piezo_info["Name"] if n not in sim_columns]
    if missing_sim and strict:
        raise ValueError("The following sensors from the piezo info are not observation points of the model:\n"
                         + "\n".join(missing_sim))
    if missing_sim:
        log("  {} observed points are not observation points of the model and were skipped: {}{}\n".format(
            len(missing_sim), ", ".join(missing_sim[:10]), " ..." if len(missing_sim) > 10 else ""))
    obs_names = set(obs_df["Name"].astype(str).str.strip())
    no_obs = [n for n in piezo_info["Name"] if n not in obs_names]
    if no_obs:
        log("  {} sensors without observed data were skipped: {}{}\n".format(
            len(no_obs), ", ".join(no_obs[:10]), " ..." if len(no_obs) > 10 else ""))
    keep = piezo_info["Name"].isin(obs_names) & piezo_info["Name"].isin(sim_columns)
    return piezo_info[keep].reset_index(drop=True)


#%% Workbook helpers
def _clean_value(value):
    if value is None:
        return None
    if isinstance(value, pd.Timestamp):
        return None if pd.isna(value) else value.to_pydatetime()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, np.generic):
        value = value.item()
        if isinstance(value, float) and math.isnan(value):
            return None
    return value


def _write_data(sheet, final_df):
    sheet.append(list(final_df.columns))
    for row in final_df.itertuples(index=False, name=None):
        sheet.append([_clean_value(v) for v in row])


def _safe_sheet_name(name, used):
    base = re.sub(r'[\[\]\:\*\?\/\\]', '_', str(name))[:31] or "Zone"
    candidate, k = base, 1
    while candidate in used:
        suffix = "_{}".format(k)
        candidate = base[:31 - len(suffix)] + suffix
        k += 1
    used.add(candidate)
    return candidate


def scale_y_max(num, adjust):
    if num >= 100:
        return (num // 100) * 100 + adjust
    elif num >= 10:
        return (num // 10) * 10 + 10
    return num


def scale_y_min(num, adjust):
    if num >= 100:
        scaled_num = (num // 100) * 100 - adjust
        return scaled_num if scaled_num >= 0 else num
    elif num >= 10:
        scaled_num = (num // 10) * 10 - 10
        return scaled_num if scaled_num >= 0 else num
    return num


def to_multipiezo_dict(piezo_info):
    sensor_dict = {}
    for piezo in piezo_info["Piezo_name"].unique():
        sensor_names = piezo_info[piezo_info["Piezo_name"] == piezo]["Name"].tolist()
        if len(sensor_names) > 1:
            for sensor in sensor_names:
                sensor_dict[sensor] = sensor_names
    return sensor_dict


def sort_sensors_by_elevation(sensor_list, piezo_info):
    elevations = piezo_info.set_index("Name")["Sensor_elevation"]
    return sorted(sensor_list, key=lambda s: np.inf if pd.isna(elevations.get(s, np.nan)) else elevations[s])


def chart_position(k, n_cols):
    '''Rejilla de Patatita: 10 columnas y 20 filas entre graficos.'''
    row = 2 + 20 * (k // n_cols)
    col = 1 + 10 * (k % n_cols)
    return row, col


def get_excel_cell(row, col):
    return "{}{}".format(openpyxl.utils.get_column_letter(col), row)


def style_chart(chart, config, title):
    font = Font(typeface=config["chart_title_font"])
    cp = CharacterProperties(latin=font, sz=config["chart_title_size"], b=config["chart_title_bold"])
    chart.title = title
    chart.title.tx.rich.p[0].pPr = ParagraphProperties(defRPr=cp)

    chart.x_axis.majorUnit = config["x_mayor_unit"]
    chart.x_axis.scaling.min = config["x_min"]
    chart.x_axis.scaling.max = config["x_max"]
    cp = CharacterProperties(sz=config["x_title_size"], latin=Font(typeface=config["x_title_font"]))
    chart.x_axis.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])
    chart.x_axis.txPr.properties.rot = "-2700000"
    chart.x_axis.number_format = config["x_label_format"]
    chart.x_axis.majorTimeUnit = config["x_time_unit"]

    cp = CharacterProperties(sz=config["y_label_size"], latin=Font(typeface=config["y_label_font"]))
    chart.y_axis.txPr = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])

    chart.y_axis.title = config["y_title"]
    cp = CharacterProperties(latin=Font(typeface=config["y_title_font"]), sz=config["y_title_size"], b=config["y_title_bold"])
    chart.y_axis.title.tx.rich.p[0].pPr = ParagraphProperties(defRPr=cp)

    chart.legend.position = config["legend_pos"]
    cp = CharacterProperties(latin=Font(typeface=config["legend_font"]), sz=config["legend_size"], b=config["legend_bold"])
    chart.legend.textProperties = RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])

    chart.width = 15
    chart.height = 10

    chart.y_axis.majorGridlines = ChartLines(GraphicalProperties(solidFill="FFA94D", ln=LineProperties(prstDash="dash")))

    #Desde openpyxl 3.1.4 hay que forzar el dibujo de ejes y marco
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    axis_line = LineProperties(solidFill="000000", w=9525)
    chart.x_axis.spPr = GraphicalProperties(ln=axis_line)
    chart.y_axis.spPr = GraphicalProperties(ln=axis_line)
    chart.plot_area.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill="000000", w=9525))
    chart.roundedCorners = False
    chart.layout = Layout(manualLayout=ManualLayout(layoutTarget="inner", xMode="edge", yMode="edge",
                                                    x=0.12, y=0.12, w=0.80, h=0.62))
    chart.legend.overlay = False


def _x_limits(config, final_df):
    if not config["auto_x_limits"] and config["x_min_date"] and config["x_max_date"]:
        return to_excel(config["x_min_date"]), to_excel(config["x_max_date"])
    date_cols = [c for c in final_df.columns if c.startswith("Date_")]
    dates = pd.concat([final_df[c] for c in date_cols]).dropna()
    first, last = dates.min(), dates.max()
    return to_excel(datetime(first.year, 1, 1)), to_excel(datetime(last.year + 1, 1, 1))


def _add_sensor_series(chart, sheet, base_col, n_values, sensor, color_obs, color_sim, color_sensor, config, has_sensor):
    x_obs = Reference(sheet, min_col=base_col + 1, min_row=2, max_row=n_values[0] + 1)
    y_obs = Reference(sheet, min_col=base_col + 2, min_row=2, max_row=n_values[1] + 1)
    x_sim = Reference(sheet, min_col=base_col + 3, min_row=2, max_row=n_values[2] + 1)
    y_sim = Reference(sheet, min_col=base_col + 4, min_row=2, max_row=n_values[3] + 1)

    if config["plot_obs"]:
        series_obs = Series(y_obs, x_obs, title=sensor + " OBS")
        series_obs.marker.symbol = "circle"
        series_obs.marker.size = 6
        series_obs.marker.graphicalProperties.noFill = True
        series_obs.marker.graphicalProperties.line.solidFill = color_obs
        series_obs.graphicalProperties.line.noFill = True
        chart.series.append(series_obs)

    series_sim = Series(y_sim, x_sim, title=sensor + " SIM")
    series_sim.graphicalProperties.line.solidFill = color_sim
    chart.series.append(series_sim)

    if config["plot_sensor_elevation"] and has_sensor:
        y_sensor = Reference(sheet, min_col=base_col + 5, min_row=2, max_row=n_values[4] + 1)
        series_sensor = Series(y_sensor, x_sim, title=sensor + " Sensor")
        series_sensor.graphicalProperties.line.dashStyle = "dash"
        series_sensor.graphicalProperties.line.width = 1000 / 0.08 * 1.5
        series_sensor.graphicalProperties.line.solidFill = color_sensor
        chart.series.append(series_sensor)


#%% Main export
def export_update_file(final_df, update_path):
    workbook = openpyxl.Workbook()
    _write_data(workbook.active, final_df)
    workbook.save(update_path)


def export_chart_workbook(final_df, piezo_info, config, output_path):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Data"
    _write_data(sheet, final_df)

    config = dict(config)
    config["x_min"], config["x_max"] = _x_limits(config, final_df)

    counts = final_df.notna().sum()
    maxima = final_df.max(numeric_only=True)
    minima = final_df.min(numeric_only=True)
    column_index = {name: i for i, name in enumerate(final_df.columns)}

    multipiezo = to_multipiezo_dict(piezo_info)
    titles = piezo_info.set_index("Name")["Piezo_name"]
    zones_by_name = piezo_info.set_index("Name")["Zone"]

    #Se arman primero los grupos (un grafico por grupo o por sensor individual)
    charts_to_build = []
    plotted = set()
    for sensor in piezo_info["Name"]:
        if sensor in plotted:
            continue
        group = sort_sensors_by_elevation(multipiezo[sensor], piezo_info) if sensor in multipiezo else [sensor]
        plotted.update(group)
        charts_to_build.append((sensor, group))

    n_cols = max(1, math.ceil(len(charts_to_build) / config["number_of_lines"]))
    used_names = {"Data"}
    target_sheets = {}
    counters = {}
    if not config["split_zones"]:
        chart_sheet = workbook.create_sheet(_safe_sheet_name("Chart Sheet", used_names))
    else:
        for zone in piezo_info["Zone"].unique():
            target_sheets[zone] = workbook.create_sheet(_safe_sheet_name(zone, used_names))

    for sensor, group in charts_to_build:
        chart = ScatterChart()
        is_multi = len(group) > 1
        y_values = []
        for k, member in enumerate(group):
            base_col = column_index["Date_{}_OBS".format(member)]
            cols = final_df.columns[base_col:base_col + 5]
            n_values = [int(counts[c]) for c in cols]
            has_sensor = n_values[4] > 0
            if is_multi:
                color = MULTI_SENSOR_COLORS[k % len(MULTI_SENSOR_COLORS)]
                colors = (color, color, color)
            else:
                colors = (SINGLE_OBS_COLOR, SINGLE_SIM_COLOR, SINGLE_SENSOR_COLOR)
            _add_sensor_series(chart, sheet, base_col, n_values, member, *colors, config=config, has_sensor=has_sensor)

            used_cols = [cols[3]]
            if config["plot_obs"]:
                used_cols.append(cols[1])
            if config["plot_sensor_elevation"] and has_sensor:
                used_cols.append(cols[4])
            y_values += [(minima[c], maxima[c]) for c in used_cols]

        title = titles[sensor] if is_multi else sensor
        style_chart(chart, config, title)
        if config["scale_y_axis"]:
            y_min = np.nanmin([v[0] for v in y_values])
            y_max = np.nanmax([v[1] for v in y_values])
            if np.isfinite(y_min) and np.isfinite(y_max):
                chart.y_axis.scaling.min = scale_y_min(y_min, config["scale_y_axis_min_ajust"])
                chart.y_axis.scaling.max = scale_y_max(y_max, config["scale_y_axis_max_ajust"])

        if config["split_zones"]:
            zone = zones_by_name[sensor]
            target = target_sheets[zone]
            key = zone
        else:
            target = chart_sheet
            key = None
        position = counters.get(key, 0)
        row, col = chart_position(position, n_cols)
        target.add_chart(chart, get_excel_cell(row, col))
        target.cell(row - 1, col + 4).value = title
        counters[key] = position + 1

    workbook.save(output_path)
    return len(charts_to_build)


def EXPORT_EXCEL(DAC_list, DAC_obj_list, DAC_DF_Niveles_list, DAC_INDEX_time_list, output_dir, excel_config=None, log=print):
    '''Genera, para cada modelo, el libro de graficos (o el fichero de
    actualizacion si only_update_file=True) con el formato de Patatita.'''
    config = dict(DEFAULT_EXCEL_CONFIG)
    config.update(excel_config or {})
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    generated = []
    for dac_name, dac_obj, sim_df, sim_dates in zip(DAC_list, DAC_obj_list, DAC_DF_Niveles_list, DAC_INDEX_time_list):
        log("Excel export - {}\n".format(dac_name))
        obs_df = dac_obj.headObservationData
        piezo_info, model_config = load_piezo_info(config, obs_df)
        piezo_info = select_sensors(piezo_info, sim_df.columns, obs_df, log, strict=config["use_piezo_info_file"])
        if piezo_info.empty:
            log("  No sensors with both simulated and observed data. Nothing exported.\n")
            continue
        final_df = build_final_df(piezo_info, sim_df, sim_dates, obs_df)

        if model_config["only_update_file"]:
            path = output_dir / "Update_{}.xlsx".format(dac_name)
            export_update_file(final_df, path)
            log("  Update file generated ({} sensors): {}\n".format(len(piezo_info), path))
        else:
            path = output_dir / "Chart_{}.xlsx".format(dac_name)
            n_charts = export_chart_workbook(final_df, piezo_info, model_config, path)
            log("  Chart workbook generated ({} sensors, {} charts): {}\n".format(len(piezo_info), n_charts, path))
        generated.append(path)
    return generated
