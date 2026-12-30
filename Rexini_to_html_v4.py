#Working with Rexini v4 (ejecutar despues de Main_POST_PROCESSOR_v4.py en la misma consola)
#%%
#Librerias principales
from Class_POST_PROCESSOR_v4 import ifm
import Settings_POSTPROCESOR_v4 as settings
import os, random, shutil
import math

#Librerias Plotly
import plotly.offline as pyo
from plotly.subplots import make_subplots

#%%
#Setear version feflow (la licencia Viewer ya se fuerza al importar la clase)

print("FEFLOW Version: {}".format(ifm.getKernelVersion()))
real_date = True

#%%
if real_date == True:
    OBS_df = DAC_obj_list[0].headObservationData
else:
    OBS_df = DAC_obj_list[0].headObservationData_model_day

#%%
#Listado colores
random.seed(58)
l_colors= ["#"+''.join([random.choice('0123456789ABCDEF') for colors in range(6)]) for x in range(0, 20)]    



#____________________________________
#2) Cargar datos observados:
df_obs = OBS_df



#____________________________________
#3) Definir lista de piezometros a plotear:
#La carpeta de salida se limpia una sola vez, antes de generar los HTML
if os.path.exists(settings.dname+'//HTML_PLOTS'):
    shutil.rmtree(settings.dname+'//HTML_PLOTS')
os.makedirs(settings.dname+'//HTML_PLOTS')

for group in OBS_df['Zone'].unique():
    mask_group = OBS_df['Zone'] == group 
    #Filtra los pz de cada grupo
    #también según el número de pz por grupo los distribuye
    l_plot = [pob for pob in  list(OBS_df[mask_group]['Name'].unique()) if pob in DAC_obj_list[0].headObservationPointList]
    
    n_puntos_obs= len(l_plot)                 # Cantidad de piezometros
    
    n_graficas= 16                           # Define cuantas graficas en total quieres ver por hoja
    n_cols= 4                                 # Define cuantas graficas por columna
    n_rows= int(n_graficas/n_cols)            # Por defecto calcula el numero de filas.  Donde n_graficas= n_cols x n_rows
    
    # Definir # grupos:
    div= math.ceil(n_puntos_obs/n_graficas)
    l_est_plot= list()                              #Se generan grupos en formato lista, que permiten tener html con esas dimensiones
    
    for i in range(1, div):
        l_add= l_plot[ (i-1)*n_graficas : i*n_graficas]
        l_est_plot+=[l_add]    
        
    l_add= l_plot[(div-1)*n_graficas:]
    l_est_plot+=[l_add]
    
    #%%
    #____________________________________
    #4) Hacer multiplot
    
    #df_pz= sim.copy()
    grupo= 1
    
    for grupo_est in l_est_plot:
        l_est_grupo= grupo_est
        
        #Crear subplot
        fig = make_subplots(rows= n_rows, cols= n_cols, start_cell= "top-left", subplot_titles=  l_est_grupo, vertical_spacing= 0.08, horizontal_spacing= 0.05)
        showlegend= True
        co= ro =1
    
        for estacion in l_est_grupo:        
            mask = df_obs['Name'] == estacion
          
            #1- Agregar Observado:
            if real_date == False:  
                fig.add_scatter(x=[float(day) for day in df_obs[mask]["ShortDate"]], y= list(df_obs[mask]['Head']), 
                                showlegend= showlegend, name= "Observado", legendgroup= "Observado",
                                mode= 'markers', marker= dict(symbol= 'circle-open', size= 8, color= "darkred", line= dict(width= 0.8, color= "darkred")),                                            
                                row= ro, col= co) 
            else:
                fig.add_scatter(x=df_obs[mask]["ShortDate"], y= list(df_obs[mask]['Head']), 
                                showlegend= showlegend, name= "Observado", legendgroup= "Observado",
                                mode= 'markers', marker= dict(symbol= 'circle-open', size= 8, color= "darkred", line= dict(width= 0.8, color= "darkred")),
                                row= ro, col= co) 
            
            #2- Agregar Simulados:
            for contador in range(len(DAC_obj_list)):           #aquí deberían ir los dac files
                
                if real_date == True:
                    #print('chao')
                    fig.add_scatter(x=DAC_INDEX_time_list[contador], y= DAC_DF_Niveles_list[contador][estacion].values, 
                                    showlegend= showlegend, name= DAC_list[contador], legendgroup= "Simulado" , #cambiar la leyenda
                                    mode= 'lines', marker= dict(symbol= 'circle', size= 6, color= l_colors[contador], line= dict(width= 0.3, color= 'black')),                                            
                                    row= ro, col= co)
                else:
                   # print('hola')
                    fig.add_scatter(x=[float(round(i,3)) for i in DAC_obj_list[contador].list_TIME], y= [round(nivel,5) for nivel in DAC_DF_Niveles_list[contador][estacion].values], 
                                    showlegend= showlegend, name= DAC_list[contador], legendgroup= "Simulado" , #cambiar la leyenda
                                    mode= 'lines', marker= dict(symbol= 'circle', size= 6, color= l_colors[contador], line= dict(width= 0.3, color= 'black')),                                            
                                    row= ro, col= co)
                    
                    
            
            #Continua a la siguiente columna/fila
            co=co+1
            if co> n_cols: 
                co=1
                ro=ro+1    
            
            showlegend=False
            
        if real_date == True:   
            fig.update_xaxes(range= [str((min(DAC_INDEX_time_list[0]).year)),str((max(DAC_INDEX_time_list[0]).year + 1))],
                             nticks= 10, showline= True, linewidth=0.75, linecolor='black', mirror=True,                         
                             showgrid= False, tickangle= 50, 
                             ticks='outside', tickcolor='#000', tickfont= dict(size=10,color="black",family="Arial"), ticklen= 5,)
        else:
            fig.update_xaxes(nticks= 10, showline= True, linewidth=0.75, linecolor='black', mirror=True,                         
                             showgrid= False, tickangle= 50, 
                             ticks='outside', tickcolor='#000', tickfont= dict(size=10,color="black",family="Arial"), ticklen= 5,)
        fig.update_yaxes(showline= True, linewidth= 0.75, linecolor= 'black', mirror= True,
                         showgrid= True, gridwidth= 0.5, gridcolor= 'grey',
                         ticks= "outside", tickwidth= 0.5, tickcolor= 'black', ticklen=4, tickfont= dict(size= 10,color= "black",family= "Arial")) 
    
        fig.update_layout(title_x = 0.5,showlegend= True, hovermode= "x unified", 
                          legend= dict(traceorder= "normal", font= dict(family= "Arial", size= 10, color= "black"),                              
                                       bgcolor= "rgb(242,242,242)", bordercolor= "black", borderwidth= 0.5),                      
                          paper_bgcolor= 'white', plot_bgcolor= 'white',
                          title=dict(text='Group '+str(group), font=dict(size=12)))
    
        fig.update_annotations(font=dict(family="Arial", size=12))
    
        #Customizacion titulos eje Y__________________________________________________
        for i in range(1, len(l_est_grupo)+1):
            ejey= "yaxis"+ str(i)
            fig['layout'][ejey]["title"]= dict(text= "Nivel Piezometrico (msnm)"  ,
                                               font= dict(family= "Arial", size=9, color="black") )     
    
        #Figura Logo:________________________________________________________
        #file_im= r'C:\Users\i.bulboaforonda\Desktop\idaea.jpg'
        #img = Image.open(file_im)
        #fig.add_layout_image( dict(source= img, xref= "paper", yref= "paper", x= 0.09, y= 1.04, sizex= 0.12, sizey= 0.12, xanchor="right", yanchor="bottom"))
    
        #Plot_____________________________________________________________________ 
        filename=settings.dname+r"\HTML_PLOTS\Resutado_Sim-Obs_"+ str(group) +'_'+str(grupo)+".html"
        pyo.plot(fig, filename=filename)
    
        grupo= grupo+1