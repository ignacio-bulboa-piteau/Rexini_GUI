# -*- coding: utf-8 -*-
'''' 
              Rexini Post Processor v4
           author: Ignacio Bulboa-Foronda
        Junior Hydrogeologist - Groundwater Modeler
               Piteau associates
                 ibulboa@piteau.com
'''
#FUNCTIONS V12
__all__ = ["DAC_OBJ", "DF_HEAD", "DF_CONC", "LIST_DATE", "SIM_TIME", "SIM_VS_OBS_HEAD", "SIM_VS_OBS_CONC", "HOW_LONG", "DF_BALANCE", "COMPUTE_BALANCE", "DELTA_SIM_TIME", 'SCATTER_PLOT', 'SIM_OBS', 'STATS', 'RUN_REXINI']
import os, shutil
import math
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import Settings_POSTPROCESOR_v4 as settings
from Class_POST_PROCESSOR_v4 import POSTPROCESSOR
from Excel_export_v4 import EXPORT_EXCEL


#%% Crea Objetos clase DAC
def DAC_OBJ(DAC_list, INITIAL_DATE, list_SELECT):
    return [POSTPROCESSOR(dac_name+'.dac', INITIAL_DATE, list_SELECT) for dac_name in DAC_list]
#%% Genera los DataFrames de Niveles Simulados y los guarda en listas
def DF_HEAD(DAC_list, DAC_obj_list):
    return [dac_obj.Head() for dac_obj in DAC_obj_list]
#%% Genera los DataFrames de Concentraciones Simuladas y los guarda en listas
def DF_CONC(DAC_list, DAC_obj_list):
    return [dac_obj.Conc() for dac_obj in DAC_obj_list]
#%% Genera lista de los Date_index de los DataFrame Simulados
def LIST_DATE(DAC_list, DAC_obj_list):
    return [dac_obj.list_DATE() for dac_obj in DAC_obj_list]
#%% Genera los Dataframes de Balances y los guarda en listas
def DF_BALANCE(DAC_list, DAC_obj_list):
    DAC_DF_Balances_list = []
    for dac_obj in DAC_obj_list:
        selection_type = dac_obj.Selection_type()
        nodal_domain = dac_obj.Nodal_domain(selection_type)
        DAC_DF_Balances_list.append(dac_obj.Balance(nodal_domain, selection_type))
    return DAC_DF_Balances_list
#%% Genera lista de los dias de Simulacion
def SIM_TIME(DAC_list, DAC_obj_list):
    return [dac_obj.list_TIME for dac_obj in DAC_obj_list]
#%% Genera lista de los delta de tiempo simulado
def DELTA_SIM_TIME(DAC_list, DAC_obj_list):
    #Se desplaza el delta un paso, sin mutar la lista original del objeto
    return [dac_obj.list_DELTA_TIME[1:] + [0] for dac_obj in DAC_obj_list]
#%% Genera DataFrame de Balance General y resumen (Los resultados se exportan)
def COMPUTE_BALANCE(DAC_obj_list, DAC_DF_Balances_list, DAC_sim_list, DAC_INDEX_time_list, DAC_list, DAC_delta_list):
    balance_dir = settings.dname+'//BALANCE'
    if os.path.exists(balance_dir):
        shutil.rmtree(balance_dir)
    os.makedirs(balance_dir)
    for i in range(len(DAC_obj_list)):
        DF_Balance = DAC_DF_Balances_list[i].copy()

        for j in list(DF_Balance.columns):
            DF_Balance[j+'_NETO'] = DF_Balance[j]*DAC_delta_list[i]

        #Se filtran solo los balances netos para la hoja de totales
        Balance_neto = pd.DataFrame(DF_Balance.sum()).rename(columns={0: 'Balance[m3]'})
        Balance_neto = Balance_neto.loc[[idx for idx in Balance_neto.index if 'NETO' in idx], :]
        Balance_neto.sort_index(inplace=True)

        DF_Balance.insert(0, 'SIMULATION_TIME', DAC_sim_list[i])
        DF_Balance.insert(1, 'DELTA_TIME', DAC_delta_list[i])
        DF_Balance.insert(2, 'DATE', DAC_INDEX_time_list[i])
        #En la hoja resumen se excluyen las columnas netas
        columnas_resumen = [col for col in DF_Balance.columns if 'NETO' not in col]

        with pd.ExcelWriter(balance_dir+'//'+DAC_list[i]+'.xlsx') as excel_file:
            DF_Balance.loc[:, columnas_resumen].to_excel(excel_file, sheet_name='Balance_resumen')
            Balance_neto.to_excel(excel_file, sheet_name='Balance_Total')
#%% Grafica Niveles de la Clase DAC
def SIM_VS_OBS_HEAD(DAC_list, DAC_DF_Niveles_list, log_scale, normal_date, DAC_INDEX_time_list, DAC_obj_list, export_plots, DAC_sim_list):

    sns.set_theme()
    plots_dir = settings.dname+'//PLOTS'
    if os.path.exists(plots_dir):
        shutil.rmtree(plots_dir)
    os.makedirs(plots_dir)

    legend = list(DAC_list) + ['Observed Head']
    obs_data = DAC_obj_list[0].headObservationData
    obs_data_model_day = DAC_obj_list[0].headObservationData_model_day

    for i in DAC_DF_Niveles_list[0].sort_index(axis=1).columns:
        fig = plt.figure(figsize=(12, 8))
        ax = fig.add_subplot(111)
        ax.set_xscale('log' if log_scale else 'linear')

        for j in range(len(DAC_list)):
            if normal_date:
                ax.plot(DAC_INDEX_time_list[j], DAC_DF_Niveles_list[j][i])
            else:
                ax.plot(DAC_sim_list[j], DAC_DF_Niveles_list[j][i])

        if normal_date:
            obs = obs_data[obs_data['Name'] == i]
            ax.scatter(x=obs['ShortDate'], y=obs['Head'], marker='o', edgecolors='black', alpha=0.7, c='b')
            plt.xlabel('Time [years]\n', fontsize=15)
        else:
            obs = obs_data_model_day[obs_data_model_day['Name'] == i]
            #El fix se hace para convertir la lista a float, ya que no se entienden los strings
            fix = [float(w) for w in obs['ShortDate'].tolist()]
            ax.scatter(fix, y=obs['Head'], marker='o', edgecolors='black', alpha=0.7, c='b')
            plt.xlabel('Time [days]\n', fontsize=15)

        plt.title(i, fontsize=20)
        plt.legend(legend)
        plt.ylabel('Head  [meters]\n', fontsize=15)
        if export_plots:
            plt.savefig(plots_dir+'/'+i+'.png', dpi=300)
        plt.show()
        plt.close(fig)
#%% Grafica las Concentraciones de la Clase DAC
def SIM_VS_OBS_CONC(DAC_list, DAC_DF_Concs_list, log_scale, normal_date, DAC_INDEX_time_list, DAC_obj_list, export_plots, DAC_sim_list):

    sns.set_theme()
    plots_dir = settings.dname+'//PLOTS_CONC'
    if os.path.exists(plots_dir):
        shutil.rmtree(plots_dir)
    os.makedirs(plots_dir)

    legend = list(DAC_list) + ['Observed Concentration']
    obs_data = DAC_obj_list[0].concObservationData

    for i in DAC_DF_Concs_list[0].sort_index(axis=1).columns:
        fig = plt.figure(figsize=(12, 8))
        ax = fig.add_subplot(111)
        ax.set_xscale('log' if log_scale else 'linear')

        for j in range(len(DAC_list)):
            if normal_date:
                ax.plot(DAC_INDEX_time_list[j], DAC_DF_Concs_list[j][i])
            else:
                ax.plot(DAC_sim_list[j], DAC_DF_Concs_list[j][i])

        obs = obs_data[obs_data['Name'] == i]
        if normal_date:
            ax.scatter(x=obs['ShortDate'], y=obs['Concentration'], marker='o', edgecolors='black', alpha=0.7, c='b')
            plt.xlabel('Time [years]\n', fontsize=15)
        else:
            #El fix se hace para convertir la lista a float, ya que no se entienden los strings
            fix = [float(w) for w in obs['ShortDate'].tolist()]
            ax.scatter(fix, y=obs['Concentration'], marker='o', edgecolors='black', alpha=0.7, c='b')
            plt.xlabel('Time [days]\n', fontsize=15)

        plt.title(i, fontsize=20)
        plt.legend(legend)
        plt.ylabel('Concentration  [mg/l]\n', fontsize=15)
        if export_plots:
            plt.savefig(plots_dir+'/'+i+'.png', dpi=300)
        plt.show()
        plt.close(fig)
#%% Cuanto tarda
def HOW_LONG(then, now, DAC_obj_list):

    total_seconds = int((then-now).total_seconds())
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    print('\nTo export the results of '+str(len(DAC_obj_list))+' models the Rexini Post Processor took '+str(hours)+' hours '+str(minutes)+' minutes and '+str(seconds)+' seconds ')
#%%
def SCATTER_PLOT(DAC_DF_Niveles_list, DAC_list, DAC_obj_list, export_plot):
    scatter_dir = settings.dname+'//SCATTER_PLOT'
    if os.path.exists(scatter_dir):
        shutil.rmtree(scatter_dir)
    os.makedirs(scatter_dir)
    for i in range(len(DAC_DF_Niveles_list)):

        #Head_x (simulated) / Head_y (observed)
        j = DAC_DF_Niveles_list[i].T[[1]]
        j.reset_index(inplace=True)
        j.rename(columns={1: 'Head', 'index': 'Name'}, inplace=True)
        k = j.merge(right=DAC_obj_list[0].SS_headObservationData, how='inner', on='Name')
        k.rename(columns={'Head_x': 'Simulated', 'Head_y': 'Observated'}, inplace=True)
        residual = k['Observated']-k['Simulated']
        k['Residual(OBS-SIM)'] = residual
        k['abs(OBS-SIM)'] = residual.abs()
        k['(OBS-SIM)^2'] = residual**2
        k['(Sim-mean)^2'] = (k['Simulated']-k['Observated'].mean())**2
        k['Residual_mean_square'] = (residual-residual.mean())**2

        n = len(k['Simulated'])
        rms = math.sqrt(k['(OBS-SIM)^2'].sum()/n)
        range_of_observations = k['Observated'].max()-k['Observated'].min()
        rmsn = rms/range_of_observations*100
        abs_mean = k['abs(OBS-SIM)'].mean()

        min_scatter = min(k['Simulated'].min(), k['Observated'].min())
        max_scatter = max(k['Simulated'].max(), k['Observated'].max())

        #Calculate global statistics
        residual_std_dev = (k['Residual_mean_square'].mean())**(0.5)

        # Create a dictionary with variable names and values
        data = {'Variable': ['mean_residual', 'abs_mean_residual', 'residual_std_dev', 'sum_of_squares', 'sum_of_residuals',
                             'min_residual', 'max_residual', 'number_observations', 'range_of_observations', 'std_dv_range',
                             'abs_mean_range', 'rms', 'rmsn'],
                'Value': [residual.mean(), abs_mean, residual_std_dev, k['(OBS-SIM)^2'].sum(), k['abs(OBS-SIM)'].sum(),
                          residual.min(), residual.max(), residual.count(), range_of_observations, residual_std_dev/range_of_observations,
                          abs_mean/range_of_observations, rms, rmsn]}

        # Create a DataFrame from the dictionary
        result_df = pd.DataFrame(data)
        print(result_df.round(2))

        fig = plt.figure(figsize=(12, 8))
        ax = fig.add_subplot(111)
        ax.scatter(k['Simulated'], k['Observated'], marker='o', edgecolors='black', alpha=0.7, c='r')
        plt.plot([min_scatter, max_scatter], [min_scatter, max_scatter], color='black')
        plt.legend([DAC_list[i], 'Scatter line'])
        plt.title('Scatter Plot', fontsize=20)
        plt.xlabel('Simulated Head [m]', fontsize=15)
        plt.ylabel('Observed Head [m]', fontsize=15)
        plt.annotate('RMS: '+str(round(rms, 3))+' m  \n\n''RMSN: '+str(round(rmsn, 3))+'%'+'\n\nMAE: '+str(round(abs_mean, 3)), xy=(max_scatter-30, min_scatter+5),)
        if export_plot:
            #savefig se hace antes de show para que la figura no se guarde vacia
            plt.savefig(scatter_dir+'//'+DAC_list[i]+'_Scatter_plot.png', dpi=300)
        plt.show()
        plt.close(fig)

        with pd.ExcelWriter(scatter_dir+'//'+DAC_list[i]+'_SS_data.xlsx', engine='xlsxwriter') as writer:
            k.to_excel(writer, sheet_name='sheet_1', index=False)
            result_df.to_excel(writer, sheet_name='sheet_2', index=False)

#%% De los Niveles observados y simulados se obtienen un valor único de fecha.

def SIM_OBS(DAC_INDEX_time_list, DAC_obj_list, DAC_DF_Niveles_list):
    sim_obs_interpolate = []

    for i in range(len(DAC_obj_list)):
        sim_date = list(dict.fromkeys(DAC_INDEX_time_list[i]))
        obs_date = list(dict.fromkeys(DAC_obj_list[i].headObservationData['ShortDate'].tolist()))

        # Se crea una única lista con fechas
        total_date = sorted(dict.fromkeys(sim_date + obs_date))

        #Se toman los niveles simulados y se interpolan los días donde no haya dato que corresponda a un observado
        sim_heads_date_colum = DAC_DF_Niveles_list[i].copy()
        sim_heads_date_colum.index = DAC_INDEX_time_list[i].copy()
        # Se eliminan todos los datos simulados en que la diferencia sea menor a un día. OJO Con esto.
        sim_heads_date_colum = sim_heads_date_colum.loc[~sim_heads_date_colum.index.duplicated(), :]
        #Se hace un reindex, se mantienen los valores si el nuevo index contiene al viejo index
        #si no lo contiene crea un nuevo index con datos NaN, que luego se interpolan
        sim_head_reindex_interpolate = sim_heads_date_colum.reindex(total_date, method=None).interpolate(method='linear')

        # Se genera un diccionario el cual tiene la fecha, nombre, data simulada, data obs
        obs_head_data = DAC_obj_list[i].headObservationData.copy().sort_values(by=['Name'])
        obs_head_data.index = obs_head_data['ShortDate']
        sim_obs = {}

        for name, head, date in zip(obs_head_data['Name'].values, obs_head_data['Head'].values, obs_head_data.index):
            if name not in sim_obs:
                sim_obs[name] = [[date], [sim_head_reindex_interpolate.loc[date, name]], [head]]
            else:
                sim_obs[name][0].append(date)
                sim_obs[name][1].append(sim_head_reindex_interpolate.loc[date, name])
                sim_obs[name][2].append(head)
        sim_obs_interpolate.append(sim_obs)
    return sim_obs_interpolate

#%%
def STATS(sim_obs_list, DAC_obj_list, DAC_list):
    stats_dir = settings.dname+'//STATS'
    if os.path.exists(stats_dir):
        shutil.rmtree(stats_dir)
    os.makedirs(stats_dir)

    STATS_DF_list = []
    GENERAL_STATS_DF_list = []
    for i in range(len(DAC_obj_list)):
        #Se crea dataframe columna simulado vs columna observado
        #(un solo concat en lugar de concatenar dentro del bucle)
        aux_df_list = [pd.DataFrame({'Name': name, 'ShortDate': shortdate, 'Obs': observado, 'Sim': simulado})
                       for name, (shortdate, simulado, observado) in sim_obs_list[i].items()]
        full_stats_df = pd.concat(aux_df_list, ignore_index=True)

        full_stats_df['(OBS-SIM)^2'] = (full_stats_df['Obs']-full_stats_df['Sim'])**2
        full_stats_df['abs(OBS-SIM)'] = abs(full_stats_df['Obs']-full_stats_df['Sim'])
        full_stats_df['(Sim-mean)^2'] = (full_stats_df['Sim']-full_stats_df['Sim'].mean())**2
        n = len(full_stats_df['Obs'])
        rms = math.sqrt(full_stats_df['(OBS-SIM)^2'].sum()/n)
        rmsn = rms/(full_stats_df['Obs'].max()-full_stats_df['Obs'].min())*100
        abs_mean = full_stats_df['abs(OBS-SIM)'].mean()

        general_stats_df = pd.DataFrame({'Statistics': ['RMS', 'RMSn', 'MAE'],
                                         'Values': [rms, rmsn, abs_mean]})

        GENERAL_STATS_DF_list.append(general_stats_df)
        STATS_DF_list.append(full_stats_df)

    for i, model in enumerate(DAC_list):
        with pd.ExcelWriter(settings.dname+'/STATS/'+model+'_STATS.xlsx') as excel_file:
            STATS_DF_list[i].to_excel(excel_file, sheet_name='Stat_total')
            GENERAL_STATS_DF_list[i].to_excel(excel_file, sheet_name='General_Stats_total')

    return STATS_DF_list

#%% Flujo completo de Rexini (usado por Main y por la GUI)
DEFAULT_RUN_CONFIG = {
    'DAC_list': [],
    'INITIAL_DATE': (1966, 1, 1),
    'list_SELECT': [],
    'working_dir': None,
    'compute_head_plot': True,
    'export_head_plot': False,
    'compute_concentration_plot': False,
    'export_concentration_plot': False,
    'compute_scatter_plot_SS': False,
    'export_scatter_plot_SS': False,
    'compute_export_flow_balance': False,
    'compute_export_statistics': False,
    'export_to_excel': False,
    'excel_output_dir': None,
    'excel_config': None,
    'normal_date': True,
    'log_scale': False,
}


def RUN_REXINI(run_config, log=print):
    '''Ejecuta todo el postproceso. Cada DAC se abre, se extraen sus datos y se
    cierra antes de abrir el siguiente (IFM maneja un documento a la vez), de
    modo que se pueden comparar n modelos distintos sin mezclar resultados.'''
    from datetime import datetime
    cfg = dict(DEFAULT_RUN_CONFIG)
    cfg.update(run_config)
    then = datetime.now()

    if cfg['working_dir']:
        settings.dname = str(cfg['working_dir'])
    os.chdir(settings.dname)

    DAC_list = list(cfg['DAC_list'])
    if not DAC_list:
        raise ValueError('The DAC list is empty.')
    missing_dacs = [d for d in DAC_list if not os.path.exists(os.path.join(settings.dname, d + '.dac'))]
    if missing_dacs:
        raise FileNotFoundError('DAC files not found in {}: {}'.format(settings.dname, ', '.join(d + '.dac' for d in missing_dacs)))
    if not os.path.exists(os.path.join(settings.dname, 'headObservationData.csv')):
        raise FileNotFoundError('The file headObservationData.csv does not exist in ' + settings.dname)
    if cfg['compute_concentration_plot'] and not os.path.exists(os.path.join(settings.dname, 'concObservationData.csv')):
        raise FileNotFoundError('The file concObservationData.csv does not exist in ' + settings.dname)

    #Extraccion modelo a modelo
    DAC_obj_list, DAC_DF_Niveles_list, DAC_DF_Concs_list, DAC_DF_Balances_list = [], [], [], []
    for n, dac_name in enumerate(DAC_list, start=1):
        log('[{}/{}] Loading {}.dac ...\n'.format(n, len(DAC_list), dac_name))
        dac_obj = POSTPROCESSOR(dac_name + '.dac', cfg['INITIAL_DATE'], cfg['list_SELECT'])
        log('      Reading simulated heads ({} points x {} time steps) ...\n'.format(
            len(dac_obj.headObservationPointID), len(dac_obj.timeStepList)))
        DAC_DF_Niveles_list.append(dac_obj.Head())
        if cfg['compute_concentration_plot']:
            log('      Reading simulated concentrations ...\n')
            DAC_DF_Concs_list.append(dac_obj.Conc())
        if cfg['compute_export_flow_balance']:
            log('      Computing flow balance ...\n')
            selection_type = dac_obj.Selection_type()
            nodal_domain = dac_obj.Nodal_domain(selection_type)
            DAC_DF_Balances_list.append(dac_obj.Balance(nodal_domain, selection_type))
        dac_obj.close()
        DAC_obj_list.append(dac_obj)

    DAC_INDEX_time_list = LIST_DATE(DAC_list, DAC_obj_list)
    DAC_sim_list = SIM_TIME(DAC_list, DAC_obj_list)

    if cfg['compute_head_plot']:
        log('Head plots ...\n')
        SIM_VS_OBS_HEAD(DAC_list, DAC_DF_Niveles_list, cfg['log_scale'], cfg['normal_date'], DAC_INDEX_time_list, DAC_obj_list, cfg['export_head_plot'], DAC_sim_list)
    if cfg['compute_concentration_plot']:
        log('Concentration plots ...\n')
        SIM_VS_OBS_CONC(DAC_list, DAC_DF_Concs_list, cfg['log_scale'], cfg['normal_date'], DAC_INDEX_time_list, DAC_obj_list, cfg['export_concentration_plot'], DAC_sim_list)
    if cfg['compute_export_flow_balance']:
        log('Exporting flow balance ...\n')
        DAC_delta_list = DELTA_SIM_TIME(DAC_list, DAC_obj_list)
        COMPUTE_BALANCE(DAC_obj_list, DAC_DF_Balances_list, DAC_sim_list, DAC_INDEX_time_list, DAC_list, DAC_delta_list)
    if cfg['compute_scatter_plot_SS']:
        log('Scatter plot (steady state) ...\n')
        SCATTER_PLOT(DAC_DF_Niveles_list, DAC_list, DAC_obj_list, cfg['export_scatter_plot_SS'])
    if cfg['compute_export_statistics']:
        log('Statistics ...\n')
        sim_obs_list = SIM_OBS(DAC_INDEX_time_list, DAC_obj_list, DAC_DF_Niveles_list)
        STATS(sim_obs_list, DAC_obj_list, DAC_list)
    if cfg['export_to_excel']:
        output_dir = cfg['excel_output_dir'] or os.path.join(settings.dname, 'EXCEL')
        EXPORT_EXCEL(DAC_list, DAC_obj_list, DAC_DF_Niveles_list, DAC_INDEX_time_list, output_dir, cfg['excel_config'], log)

    HOW_LONG(datetime.now(), then, DAC_obj_list)
    return {
        'DAC_list': DAC_list,
        'DAC_obj_list': DAC_obj_list,
        'DAC_DF_Niveles_list': DAC_DF_Niveles_list,
        'DAC_DF_Concs_list': DAC_DF_Concs_list,
        'DAC_DF_Balances_list': DAC_DF_Balances_list,
        'DAC_INDEX_time_list': DAC_INDEX_time_list,
        'DAC_sim_list': DAC_sim_list,
    }
