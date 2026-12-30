# -*- coding: utf-8 -*-
''' 
              Rexini Post Processor v4 - GUI
           author: Ignacio Bulboa-Foronda
        Junior Hydrogeologist - Groundwater Modeler
               Piteau associates
                 ibulboa@piteau.com
'''
from pathlib import Path
from datetime import datetime
import json
import os
import queue
import sys
import threading
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

#Los graficos se guardan como PNG; sin ventanas emergentes desde el hilo de trabajo
import matplotlib
matplotlib.use("Agg")

if getattr(sys, "frozen", False):
    _APP_DIR = Path(sys.executable).resolve().parent
else:
    _APP_DIR = Path(__file__).resolve().parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import Settings_POSTPROCESOR_v4 as settings

SETTINGS_FILE = _APP_DIR / "rexini_settings.json"

HELP_TEXT = """REXINI POST PROCESSOR v4 - HELP

WHAT THIS TOOL DOES
--------------------
Rexini reads FEFLOW results files (.dac) through the IFM Python API and
compares simulated heads with observed heads for one or several models
(n models, each one is loaded, read and closed before the next one so
results are never mixed).

It can produce:
  - Head / concentration plots (PNG) for every observation point.
  - Steady-state scatter plot with statistics (PNG + Excel).
  - Flow balance of the selections (Excel).
  - Statistics simulated vs observed (Excel).
  - Excel export (same format as Patatita): one workbook per model with a
    "Data" sheet (Date OBS / OBS / Date SIM / SIM / Sensor for every
    sensor) and native Excel charts comparing Observed vs Simulated (and
    the sensor elevation if a piezo info file is used).

PATHS
-----
- FEFLOW bin64: folder with the IFM modules (ifm39 ... ifm312 ...). The
  module must match the Python version used to run Rexini (e.g. ifm312 ->
  Python 3.12). If you change it, restart Rexini.
- Working directory: folder with the .dac files and the observation
  files headObservationData.csv (Name;ShortDate;Head;Zone) and, if needed,
  concObservationData.csv and SS_headObservationData.csv. Output folders
  (PLOTS, BALANCE, STATS, ...) are created here.
- Excel output: folder for the Excel export (default <working dir>/EXCEL).
- Piezo info (optional): Excel file with columns Name, Piezo_name,
  Sensor_elevation and Zone (same file as Patatita). Used to group sensors
  of the same piezometer in one chart, sort them by elevation, draw the
  sensor elevation and split the charts by Zone. Without it, the Zone
  column of headObservationData.csv is used and no sensor elevation is
  drawn.

DAC FILES
---------
Add the .dac files to compare. They must be inside the working directory.

MODEL
-----
- Initial date: calendar date of simulation time 0.
- Balance selections: names of the FEFLOW selections (comma separated)
  used by the flow balance.

PROCESSES
---------
- Head plots / Concentration plots / Scatter plot SS: save PNG plots.
- Flow balance, Statistics: export Excel files.
- Export to Excel: Patatita-like workbook (see below).
- Normal date: plot with dates (unchecked: model days).
- Log scale: logarithmic X axis on the PNG plots.

EXCEL EXPORT OPTIONS (same as Patatita)
---------------------------------------
- Use piezo info file, Only update file (Data only, no charts), Plot
  sensor elevation, Split zones (one sheet per Zone), Plot obs.
- Chart settings: X axis limits (automatic or fixed dates), major unit,
  Y axis label and font sizes.

All paths and options are saved in rexini_settings.json next to the
program and restored the next time.
"""

SIZE_FIELDS = (
    ("y_axis_label_size", "Y axis label size"),
    ("chart_title_size", "Chart title size"),
    ("x_axis_number_size", "X axis number size"),
    ("y_axis_number_size", "Y axis number size"),
    ("legend_size", "Legend size"),
)


class _QueueWriter:
    '''Redirige print() del postproceso al panel de log.'''
    def __init__(self, put):
        self.put = put

    def write(self, text):
        if text:
            self.put(text)

    def flush(self):
        pass


class RexiniGUI(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Rexini Post Processor v4")
        self.geometry("1000x900")

        self.ifm_dir = tk.StringVar(value=settings.IFM_DIR)
        self.working_dir = tk.StringVar(value=settings.dname)
        self.excel_output_dir = tk.StringVar()
        self.piezo_info_path = tk.StringVar()

        self.initial_day = tk.StringVar(value="1")
        self.initial_month = tk.StringVar(value="1")
        self.initial_year = tk.StringVar(value="1966")
        self.balance_selections = tk.StringVar()

        self.head_plots = tk.BooleanVar(value=True)
        self.conc_plots = tk.BooleanVar(value=False)
        self.scatter_plot = tk.BooleanVar(value=False)
        self.flow_balance = tk.BooleanVar(value=False)
        self.statistics = tk.BooleanVar(value=False)
        self.export_to_excel = tk.BooleanVar(value=True)
        self.normal_date = tk.BooleanVar(value=True)
        self.log_scale = tk.BooleanVar(value=False)

        self.use_piezo_info_file = tk.BooleanVar(value=False)
        self.only_update_file = tk.BooleanVar(value=False)
        self.plot_sensor_elevation = tk.BooleanVar(value=True)
        self.split_zones = tk.BooleanVar(value=True)
        self.plot_obs = tk.BooleanVar(value=True)

        self.auto_x_limits = tk.BooleanVar(value=True)
        self.x_min_day = tk.StringVar(value="1")
        self.x_min_month = tk.StringVar(value="1")
        self.x_min_year = tk.StringVar(value="1966")
        self.x_max_day = tk.StringVar(value="1")
        self.x_max_month = tk.StringVar(value="1")
        self.x_max_year = tk.StringVar(value="2027")
        self.x_major_unit = tk.StringVar(value="365.25")
        self.y_axis_label = tk.StringVar(value="Water Level (m amsl)")
        self.y_axis_label_size = tk.StringVar(value="1100")
        self.x_axis_number_size = tk.StringVar(value="1000")
        self.y_axis_number_size = tk.StringVar(value="1000")
        self.chart_title_size = tk.StringVar(value="1600")
        self.legend_size = tk.StringVar(value="700")

        self.dac_files = []
        self.running = False
        self._ifm_loaded_from = None
        self._log_queue = queue.Queue()
        self._jobs = queue.Queue()
        #Hilo unico para todas las llamadas a FEFLOW/IFM
        threading.Thread(target=self._worker_loop, daemon=True).start()

        self._build_ui()
        self.load_settings()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(100, self._drain_log)

    #%% UI
    def _build_ui(self):
        main = ttk.Frame(self, padding=10)
        main.pack(fill="both", expand=True)

        paths = ttk.LabelFrame(main, text="Paths", padding=10)
        paths.pack(fill="x", pady=5)
        self._row(paths, "FEFLOW bin64", self.ifm_dir, 0, lambda: self._browse_dir(self.ifm_dir))
        self._row(paths, "Working directory", self.working_dir, 1, lambda: self._browse_dir(self.working_dir))
        self._row(paths, "Excel output", self.excel_output_dir, 2, lambda: self._browse_dir(self.excel_output_dir))
        self._row(paths, "Piezo info", self.piezo_info_path, 3, self.browse_piezo)

        middle = ttk.Frame(main)
        middle.pack(fill="x", pady=5)

        dac_frame = ttk.LabelFrame(middle, text="DAC files", padding=10)
        dac_frame.pack(side="left", fill="both", expand=True, padx=(0, 5))
        self.dac_listbox = tk.Listbox(dac_frame, height=6, selectmode="extended")
        self.dac_listbox.grid(row=0, column=0, rowspan=3, sticky="nsew", padx=5, pady=4)
        dac_frame.columnconfigure(0, weight=1)
        ttk.Button(dac_frame, text="Add", command=self.add_dac).grid(row=0, column=1, sticky="we", padx=5, pady=2)
        ttk.Button(dac_frame, text="Remove", command=self.remove_dac).grid(row=1, column=1, sticky="we", padx=5, pady=2)
        ttk.Button(dac_frame, text="Clear", command=self.clear_dac).grid(row=2, column=1, sticky="we", padx=5, pady=2)

        model = ttk.LabelFrame(middle, text="Model", padding=10)
        model.pack(side="left", fill="both", expand=True, padx=(5, 0))
        ttk.Label(model, text="Initial date").grid(row=0, column=0, sticky="w", padx=5, pady=4)
        date_frame = ttk.Frame(model)
        date_frame.grid(row=0, column=1, sticky="w")
        self._date_fields(date_frame, self.initial_day, self.initial_month, self.initial_year)
        ttk.Label(model, text="Balance selections").grid(row=1, column=0, sticky="w", padx=5, pady=4)
        ttk.Entry(model, textvariable=self.balance_selections, width=40).grid(row=1, column=1, sticky="we", padx=5, pady=4)
        ttk.Label(model, text="(comma separated)").grid(row=2, column=1, sticky="w", padx=5)

        procs = ttk.LabelFrame(main, text="Processes", padding=10)
        procs.pack(fill="x", pady=5)
        checks = [
            ("Head plots (PNG)", self.head_plots), ("Concentration plots (PNG)", self.conc_plots),
            ("Scatter plot SS", self.scatter_plot), ("Flow balance", self.flow_balance),
            ("Statistics", self.statistics), ("Export to Excel", self.export_to_excel),
            ("Normal date", self.normal_date), ("Log scale", self.log_scale),
        ]
        for k, (text, var) in enumerate(checks):
            ttk.Checkbutton(procs, text=text, variable=var).grid(row=k // 4, column=k % 4, sticky="w", padx=5, pady=3)

        opts = ttk.LabelFrame(main, text="Excel export options", padding=10)
        opts.pack(fill="x", pady=5)
        excel_checks = [
            ("Use piezo info file", self.use_piezo_info_file), ("Only update file", self.only_update_file),
            ("Plot sensor elevation", self.plot_sensor_elevation), ("Split zones", self.split_zones),
            ("Plot obs", self.plot_obs),
        ]
        for k, (text, var) in enumerate(excel_checks):
            ttk.Checkbutton(opts, text=text, variable=var).grid(row=k // 3, column=k % 3, sticky="w", padx=5, pady=3)

        buttons = ttk.Frame(main)
        buttons.pack(fill="x", pady=10)
        self.run_button = ttk.Button(buttons, text="Run", command=self.on_run)
        self.run_button.pack(side="left")
        ttk.Button(buttons, text="Clear log", command=self.clear_log).pack(side="left", padx=10)
        ttk.Button(buttons, text="Chart settings", command=self.open_chart_settings).pack(side="left", padx=10)
        ttk.Button(buttons, text="Open working dir", command=self.open_working_dir).pack(side="left", padx=10)
        self.progress = ttk.Progressbar(buttons, mode="indeterminate", length=220)
        self.progress.pack(side="left", padx=20)
        ttk.Button(buttons, text="Help", command=self.open_help).pack(side="right")

        log_frame = ttk.LabelFrame(main, text="Log", padding=10)
        log_frame.pack(fill="both", expand=True, pady=5)
        self.log_text = tk.Text(log_frame, wrap="word")
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        scroll.pack(side="right", fill="y")
        self.log_text.configure(yscrollcommand=scroll.set)

    def _row(self, parent, label, var, row, cmd):
        ttk.Label(parent, text=label, width=22).grid(row=row, column=0, sticky="w", padx=5, pady=4)
        ttk.Entry(parent, textvariable=var, width=90).grid(row=row, column=1, sticky="we", padx=5, pady=4)
        ttk.Button(parent, text="Browse", command=cmd).grid(row=row, column=2, padx=5, pady=4)
        parent.columnconfigure(1, weight=1)

    def _date_fields(self, parent, day_var, month_var, year_var):
        ttk.Label(parent, text="Day").grid(row=0, column=0, sticky="w", padx=5, pady=4)
        ttk.Entry(parent, textvariable=day_var, width=6).grid(row=0, column=1, padx=5, pady=4)
        ttk.Label(parent, text="Month").grid(row=0, column=2, sticky="w", padx=5, pady=4)
        ttk.Entry(parent, textvariable=month_var, width=6).grid(row=0, column=3, padx=5, pady=4)
        ttk.Label(parent, text="Year").grid(row=0, column=4, sticky="w", padx=5, pady=4)
        ttk.Entry(parent, textvariable=year_var, width=8).grid(row=0, column=5, padx=5, pady=4)

    #%% Browse / DAC list
    def _browse_dir(self, var):
        path = filedialog.askdirectory(initialdir=var.get() or None)
        if path:
            var.set(os.path.normpath(path))

    def browse_piezo(self):
        path = filedialog.askopenfilename(filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")])
        if path:
            self.piezo_info_path.set(os.path.normpath(path))
            self.use_piezo_info_file.set(True)

    def add_dac(self):
        paths = filedialog.askopenfilenames(initialdir=self.working_dir.get() or None,
                                            filetypes=[("FEFLOW results", "*.dac"), ("All files", "*.*")])
        if not paths:
            return
        folders = {os.path.normcase(os.path.dirname(os.path.abspath(p))) for p in paths}
        if len(folders) > 1:
            messagebox.showerror("Error", "All DAC files must be in the same folder (the working directory).")
            return
        folder = os.path.dirname(os.path.abspath(paths[0]))
        current = self.working_dir.get()
        if not current or os.path.normcase(os.path.abspath(current)) != os.path.normcase(folder):
            if current and self.dac_files:
                if not messagebox.askyesno("Working directory",
                                           "The selected DAC files are in another folder.\n"
                                           "Change the working directory to:\n{}\n\n(The current DAC list will be cleared.)".format(folder)):
                    return
                self.dac_files = []
            self.working_dir.set(folder)
        for p in paths:
            name = Path(p).stem
            if name not in self.dac_files:
                self.dac_files.append(name)
        self._refresh_dac_list()

    def remove_dac(self):
        for index in sorted(self.dac_listbox.curselection(), reverse=True):
            del self.dac_files[index]
        self._refresh_dac_list()

    def clear_dac(self):
        self.dac_files = []
        self._refresh_dac_list()

    def _refresh_dac_list(self):
        self.dac_listbox.delete(0, "end")
        for name in self.dac_files:
            self.dac_listbox.insert("end", name + ".dac")

    def open_working_dir(self):
        path = self.working_dir.get()
        if path and os.path.isdir(path):
            os.startfile(path)
        else:
            messagebox.showerror("Error", "The working directory does not exist.")

    #%% Chart settings / Help
    def open_chart_settings(self):
        dialog = tk.Toplevel(self)
        dialog.title("Chart settings")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()

        frame = ttk.Frame(dialog, padding=10)
        frame.pack(fill="both", expand=True)

        names = ["x_min_day", "x_min_month", "x_min_year", "x_max_day", "x_max_month", "x_max_year",
                 "x_major_unit", "y_axis_label"] + [n for n, _ in SIZE_FIELDS]
        temp = {n: tk.StringVar(value=getattr(self, n).get()) for n in names}
        auto = tk.BooleanVar(value=self.auto_x_limits.get())

        limits = ttk.LabelFrame(frame, text="X axis limits", padding=10)
        limits.grid(row=0, column=0, sticky="we", pady=5)
        ttk.Checkbutton(limits, text="Automatic (from first to last date of the data)", variable=auto).grid(row=0, column=0, columnspan=2, sticky="w", padx=5, pady=4)
        ttk.Label(limits, text="Minimum").grid(row=1, column=0, sticky="w", padx=5)
        min_frame = ttk.Frame(limits)
        min_frame.grid(row=1, column=1, sticky="w")
        self._date_fields(min_frame, temp["x_min_day"], temp["x_min_month"], temp["x_min_year"])
        ttk.Label(limits, text="Maximum").grid(row=2, column=0, sticky="w", padx=5)
        max_frame = ttk.Frame(limits)
        max_frame.grid(row=2, column=1, sticky="w")
        self._date_fields(max_frame, temp["x_max_day"], temp["x_max_month"], temp["x_max_year"])

        unit_frame = ttk.LabelFrame(frame, text="Major unit (days)", padding=10)
        unit_frame.grid(row=1, column=0, sticky="we", pady=5)
        ttk.Label(unit_frame, text="Major unit").grid(row=0, column=0, sticky="w", padx=5, pady=4)
        ttk.Entry(unit_frame, textvariable=temp["x_major_unit"], width=10).grid(row=0, column=1, padx=5, pady=4)
        ttk.Label(unit_frame, text="(365.25 = 1 year)").grid(row=0, column=2, sticky="w", padx=5, pady=4)

        text_frame = ttk.LabelFrame(frame, text="Text and font sizes", padding=10)
        text_frame.grid(row=2, column=0, sticky="we", pady=5)
        ttk.Label(text_frame, text="Y axis label").grid(row=0, column=0, sticky="w", padx=5, pady=4)
        ttk.Entry(text_frame, textvariable=temp["y_axis_label"], width=40).grid(row=0, column=1, columnspan=3, sticky="we", padx=5, pady=4)
        for k, (name, label) in enumerate(SIZE_FIELDS):
            r, c = 1 + k // 2, (k % 2) * 2
            ttk.Label(text_frame, text=label).grid(row=r, column=c, sticky="w", padx=5, pady=4)
            ttk.Entry(text_frame, textvariable=temp[name], width=10).grid(row=r, column=c + 1, padx=5, pady=4)

        def on_save():
            try:
                self._validate_chart_values({n: v.get() for n, v in temp.items()}, auto.get())
            except ValueError as e:
                messagebox.showerror("Error", str(e), parent=dialog)
                return
            for n, v in temp.items():
                getattr(self, n).set(v.get())
            self.auto_x_limits.set(auto.get())
            dialog.destroy()

        buttons_frame = ttk.Frame(frame)
        buttons_frame.grid(row=3, column=0, sticky="e", pady=(10, 0))
        ttk.Button(buttons_frame, text="Save", command=on_save).pack(side="left", padx=5)
        ttk.Button(buttons_frame, text="Cancel", command=dialog.destroy).pack(side="left", padx=5)

    @staticmethod
    def _validate_chart_values(values, auto_limits):
        '''Valida los ajustes de graficos y devuelve los valores ya convertidos.'''
        parsed = {}
        if not auto_limits:
            try:
                parsed["x_min_date"] = datetime(int(values["x_min_year"]), int(values["x_min_month"]), int(values["x_min_day"]))
                parsed["x_max_date"] = datetime(int(values["x_max_year"]), int(values["x_max_month"]), int(values["x_max_day"]))
            except ValueError:
                raise ValueError("Invalid X axis dates. Use a valid day, month and year.")
            if parsed["x_max_date"] <= parsed["x_min_date"]:
                raise ValueError("The X axis maximum limit must be later than the minimum limit.")
        try:
            parsed["x_mayor_unit"] = float(values["x_major_unit"])
            if parsed["x_mayor_unit"] <= 0:
                raise ValueError
        except ValueError:
            raise ValueError("The major unit must be a number greater than 0.")
        if not values["y_axis_label"].strip():
            raise ValueError("The Y axis label cannot be empty.")
        for name, label in SIZE_FIELDS:
            try:
                parsed[name] = int(values[name])
                if parsed[name] <= 0:
                    raise ValueError
            except ValueError:
                raise ValueError("{} must be an integer greater than 0.".format(label))
        return parsed

    def open_help(self):
        dialog = tk.Toplevel(self)
        dialog.title("Help")
        dialog.geometry("720x620")
        dialog.transient(self)
        frame = ttk.Frame(dialog, padding=10)
        frame.pack(fill="both", expand=True)
        text_widget = tk.Text(frame, wrap="word")
        text_widget.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(frame, command=text_widget.yview)
        scroll.pack(side="right", fill="y")
        text_widget.configure(yscrollcommand=scroll.set)
        text_widget.insert("1.0", HELP_TEXT)
        text_widget.configure(state="disabled")
        ttk.Button(dialog, text="Close", command=dialog.destroy).pack(pady=(0, 10))

    #%% Log (thread-safe: el hilo de trabajo solo escribe en una cola)
    def log(self, msg):
        self._log_queue.put(msg)

    def _drain_log(self):
        try:
            while True:
                item = self._log_queue.get_nowait()
                if callable(item):
                    item()
                else:
                    self.log_text.insert("end", item)
                    self.log_text.see("end")
        except queue.Empty:
            pass
        self.after(100, self._drain_log)

    def clear_log(self):
        self.log_text.delete("1.0", "end")

    #%% Settings
    def _settings_vars(self):
        names = ["ifm_dir", "working_dir", "excel_output_dir", "piezo_info_path",
                 "initial_day", "initial_month", "initial_year", "balance_selections",
                 "head_plots", "conc_plots", "scatter_plot", "flow_balance", "statistics",
                 "export_to_excel", "normal_date", "log_scale",
                 "use_piezo_info_file", "only_update_file", "plot_sensor_elevation", "split_zones", "plot_obs",
                 "auto_x_limits", "x_min_day", "x_min_month", "x_min_year", "x_max_day", "x_max_month", "x_max_year",
                 "x_major_unit", "y_axis_label"] + [n for n, _ in SIZE_FIELDS]
        return {n: getattr(self, n) for n in names}

    def save_settings(self):
        data = {name: var.get() for name, var in self._settings_vars().items()}
        data["dac_files"] = list(self.dac_files)
        try:
            SETTINGS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def load_settings(self):
        if not SETTINGS_FILE.exists():
            return
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        for name, var in self._settings_vars().items():
            if name in data:
                try:
                    var.set(data[name])
                except tk.TclError:
                    pass
        self.dac_files = [str(d) for d in data.get("dac_files", [])]
        self._refresh_dac_list()

    def on_close(self):
        if self.running and not messagebox.askyesno("Exit", "A process is running. Exit anyway?"):
            return
        self.save_settings()
        self.destroy()

    #%% Run
    def collect_config(self):
        ifm_dir = self.ifm_dir.get().strip()
        working_dir = self.working_dir.get().strip()
        if not ifm_dir or not os.path.isdir(ifm_dir):
            raise ValueError("The FEFLOW bin64 folder does not exist.")
        ifm_module = "ifm{}{}.pyd".format(sys.version_info.major, sys.version_info.minor)
        if not os.path.exists(os.path.join(ifm_dir, ifm_module)):
            available = sorted(f[:-4] for f in os.listdir(ifm_dir) if f.startswith("ifm") and f.endswith(".pyd"))
            raise ValueError("{} not found in the FEFLOW folder (Python {}.{}).\nAvailable modules: {}".format(
                ifm_module[:-4], sys.version_info.major, sys.version_info.minor, ", ".join(available) or "none"))
        if not working_dir or not os.path.isdir(working_dir):
            raise ValueError("The working directory does not exist.")
        if not self.dac_files:
            raise ValueError("Add at least one DAC file.")
        missing = [d + ".dac" for d in self.dac_files if not os.path.exists(os.path.join(working_dir, d + ".dac"))]
        if missing:
            raise ValueError("DAC files not found in the working directory:\n" + "\n".join(missing))
        if not os.path.exists(os.path.join(working_dir, "headObservationData.csv")):
            raise ValueError("headObservationData.csv was not found in the working directory.")
        try:
            initial_date = datetime(int(self.initial_year.get()), int(self.initial_month.get()), int(self.initial_day.get()))
        except ValueError:
            raise ValueError("Invalid initial date. Use a valid day, month and year.")
        selections = [s.strip() for s in self.balance_selections.get().split(",") if s.strip()]
        if self.flow_balance.get() and not selections:
            raise ValueError("Flow balance needs at least one balance selection.")
        if self.export_to_excel.get() and self.use_piezo_info_file.get():
            if not os.path.isfile(self.piezo_info_path.get()):
                raise ValueError("The piezo info file does not exist.")
        if not any(v.get() for v in (self.head_plots, self.conc_plots, self.scatter_plot,
                                     self.flow_balance, self.statistics, self.export_to_excel)):
            raise ValueError("Select at least one process.")

        values = {n: getattr(self, n).get() for n in
                  ["x_min_day", "x_min_month", "x_min_year", "x_max_day", "x_max_month", "x_max_year", "x_major_unit", "y_axis_label"]
                  + [n for n, _ in SIZE_FIELDS]}
        chart = self._validate_chart_values(values, self.auto_x_limits.get())

        excel_config = {
            "use_piezo_info_file": self.use_piezo_info_file.get(),
            "piezo_info_path": self.piezo_info_path.get() or None,
            "only_update_file": self.only_update_file.get(),
            "plot_sensor_elevation": self.plot_sensor_elevation.get(),
            "split_zones": self.split_zones.get(),
            "plot_obs": self.plot_obs.get(),
            "auto_x_limits": self.auto_x_limits.get(),
            "x_min_date": chart.get("x_min_date"),
            "x_max_date": chart.get("x_max_date"),
            "x_mayor_unit": chart["x_mayor_unit"],
            "y_title": self.y_axis_label.get(),
            "y_title_size": chart["y_axis_label_size"],
            "chart_title_size": chart["chart_title_size"],
            "x_title_size": chart["x_axis_number_size"],
            "y_label_size": chart["y_axis_number_size"],
            "legend_size": chart["legend_size"],
        }
        return ifm_dir, {
            "DAC_list": list(self.dac_files),
            "INITIAL_DATE": (initial_date.year, initial_date.month, initial_date.day),
            "list_SELECT": selections,
            "working_dir": working_dir,
            "compute_head_plot": self.head_plots.get(),
            "export_head_plot": self.head_plots.get(),
            "compute_concentration_plot": self.conc_plots.get(),
            "export_concentration_plot": self.conc_plots.get(),
            "compute_scatter_plot_SS": self.scatter_plot.get(),
            "export_scatter_plot_SS": self.scatter_plot.get(),
            "compute_export_flow_balance": self.flow_balance.get(),
            "compute_export_statistics": self.statistics.get(),
            "export_to_excel": self.export_to_excel.get(),
            "excel_output_dir": self.excel_output_dir.get().strip() or None,
            "excel_config": excel_config,
            "normal_date": self.normal_date.get(),
            "log_scale": self.log_scale.get(),
        }

    def set_running(self, running):
        self.running = running
        self.run_button.config(state="disabled" if running else "normal")
        if running:
            self.progress.start(10)
        else:
            self.progress.stop()

    def on_run(self):
        try:
            ifm_dir, run_config = self.collect_config()
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return
        self.save_settings()
        self.set_running(True)
        self.clear_log()
        self.log("Starting...\n")
        self._jobs.put((ifm_dir, run_config))

    def _worker_loop(self):
        while True:
            ifm_dir, run_config = self._jobs.get()
            old_stdout = sys.stdout
            sys.stdout = _QueueWriter(self.log)
            ok = False
            try:
                self._run_job(ifm_dir, run_config)
                ok = True
            except Exception:
                self.log("\nERROR:\n" + traceback.format_exc())
            finally:
                sys.stdout = old_stdout
            self._log_queue.put(lambda ok=ok: self._finish(ok))

    def _run_job(self, ifm_dir, run_config):
        if self._ifm_loaded_from is None:
            settings.IFM_DIR = ifm_dir
            settings.LINUX_DIR = ifm_dir
            self.log("Loading FEFLOW IFM from {} ...\n".format(ifm_dir))
            from Class_POST_PROCESSOR_v4 import ifm
            from Functions_POST_PROCESSOR_v4 import RUN_REXINI
            self._run_rexini = RUN_REXINI
            self._ifm_loaded_from = ifm_dir
            self.log("FEFLOW Version: {}\n".format(ifm.getKernelVersion()))
        elif os.path.normcase(ifm_dir) != os.path.normcase(self._ifm_loaded_from):
            self.log("WARNING: FEFLOW folder changed. Restart Rexini to use it; still using {}\n".format(self._ifm_loaded_from))
        self._run_rexini(run_config, self.log)

    def _finish(self, ok):
        self.set_running(False)
        if ok:
            messagebox.showinfo("Success", "Process completed successfully.")
        else:
            messagebox.showerror("Error", "An error occurred during execution. Check the log.")


if __name__ == "__main__":
    app = RexiniGUI()
    app.mainloop()
