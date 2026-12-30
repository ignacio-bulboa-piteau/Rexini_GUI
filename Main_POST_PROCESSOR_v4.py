# -*- coding: utf-8 -*-
''' 
              Rexini Post Processor v4
           author: Ignacio Bulboa-Foronda
        Junior Hydrogeologist - Groundwater Modeler
               Piteau associates
                 ibulboa@piteau.com

Para usar la interfaz grafica ejecuta Rexini_GUI_v4.py
'''

#Main Postprocessor
#%% 
#Importing libraries
from Functions_POST_PROCESSOR_v4 import *
import Settings_POSTPROCESOR_v4 as settings
#ifm se importa desde la clase, que elige la version correcta segun el Python en uso
#y fuerza la licencia Viewer con la sintaxis de la version de FEFLOW instalada
from Class_POST_PROCESSOR_v4 import ifm
from datetime import datetime
print("FEFLOW Version: {}".format(ifm.getKernelVersion()))
#%% General Settings

#Name of DAC files to process (n modelos; cada uno se carga y se cierra por separado)
DAC_list = ["Llob_V508_Mass_sinplu3", 'Llob_V508_Mass_sinplu2']

#Starting simulation date format: (YYYY,M,D) without zero left-starting digit for day and month.
INITIAL_DATE = (1966, 1, 1) ## IF we are using the absolute date of excel format you need to put: 1899,12,31

#Selections for compute Balance
list_SELECT = ['Wells_RiuLlobregat']

#%% Processes

compute_head_plot = False

compute_concentration_plot = False

compute_scatter_plot_SS = False

export_scatter_plot_SS = False

export_head_plot = False

export_concentration_plot = False
                     
compute_export_flow_balance = False

compute_export_statistics = False

#Export simulated vs observed heads to Excel (same format as Patatita: Data sheet + native Excel charts)
export_to_excel = True
#%% Plotting format

#Uses date format for read and plot data. If it set to False the data is read and plot in absolute modelation days.
normal_date = True

#Log scale
log_scale = False

#%% Excel export settings (only used if export_to_excel = True)

excel_output_dir = None              #None -> <working dir>/EXCEL
excel_config = {
    'use_piezo_info_file': False,    #Excel with columns Name, Piezo_name, Sensor_elevation, Zone
    'piezo_info_path': None,
    'only_update_file': False,       #True -> only the Data file (no charts)
    'plot_sensor_elevation': True,   #Needs the piezo info file
    'split_zones': True,             #One sheet per Zone
    'plot_obs': True,
    'auto_x_limits': True,           #False -> use x_min_date / x_max_date
    'x_min_date': datetime(1966, 1, 1),
    'x_max_date': datetime(2027, 1, 1),
    'x_mayor_unit': 365.25,
    'y_title': 'Water Level (m amsl)',
}


#---------------------------------------------------------------------------------------------
#%%  !!!!PLEASE DO NOT TOUCH!!!

results = RUN_REXINI({
    'DAC_list': DAC_list,
    'INITIAL_DATE': INITIAL_DATE,
    'list_SELECT': list_SELECT,
    'working_dir': settings.dname,
    'compute_head_plot': compute_head_plot,
    'export_head_plot': export_head_plot,
    'compute_concentration_plot': compute_concentration_plot,
    'export_concentration_plot': export_concentration_plot,
    'compute_scatter_plot_SS': compute_scatter_plot_SS,
    'export_scatter_plot_SS': export_scatter_plot_SS,
    'compute_export_flow_balance': compute_export_flow_balance,
    'compute_export_statistics': compute_export_statistics,
    'export_to_excel': export_to_excel,
    'excel_output_dir': excel_output_dir,
    'excel_config': excel_config,
    'normal_date': normal_date,
    'log_scale': log_scale,
})

#Variables disponibles en Spyder (y para Rexini_to_html_v4.py)
DAC_obj_list = results['DAC_obj_list']
DAC_DF_Niveles_list = results['DAC_DF_Niveles_list']
DAC_DF_Concs_list = results['DAC_DF_Concs_list']
DAC_INDEX_time_list = results['DAC_INDEX_time_list']
DAC_sim_list = results['DAC_sim_list']
