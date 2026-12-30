# -*- coding: utf-8 -*-
''' 
              Rexini Post Processor v4
           author: Ignacio Bulboa-Foronda
        Junior Hydrogeologist - Groundwater Modeler
               Piteau associates
                 ibulboa@piteau.com
'''

import sys, os
import importlib
import pandas as pd
from datetime import datetime, timedelta
import Settings_POSTPROCESOR_v4 as settings

IFM_DIR = settings.IFM_DIR
sys.path.append(IFM_DIR)
sys.path.append(settings.LINUX_DIR)
if hasattr(os, 'add_dll_directory'):
    os.add_dll_directory(IFM_DIR)
#Cargamos el modulo IFM de FEFLOW que corresponde a la version de Python en uso
#(ifm39 para Python 3.9, ifm312 para Python 3.12, etc.)
_ifm_name = 'ifm{}{}'.format(sys.version_info.major, sys.version_info.minor)
_previous_cwd = os.getcwd()
os.chdir(IFM_DIR)
try:
    ifm = importlib.import_module(_ifm_name)
except ModuleNotFoundError:
    _available = sorted(f.split('.')[0] for f in os.listdir(IFM_DIR) if f.startswith('ifm') and f.endswith('.pyd'))
    raise ModuleNotFoundError(
        "No existe '{}' en {} (Python {}.{} no es compatible con esta version de FEFLOW).\n"
        "Modulos disponibles: {}. Usa un Python que coincida (p.ej. ifm312 -> Python 3.12)."
        .format(_ifm_name, IFM_DIR, sys.version_info.major, sys.version_info.minor, ', '.join(_available)))
finally:
    os.chdir(_previous_cwd)

def force_viewer_license():
    '''Fuerza la licencia Viewer (sin limite de nodos, solo lectura).
    La sintaxis cambia segun la version de FEFLOW:
      - FEFLOW 11+: configureLicense('viewer')
      - FEFLOW 9/10: forceLicense('feflow:options=VIEWER')
      - FEFLOW <= 8: forceLicense('Viewer')'''
    if hasattr(ifm, 'configureLicense'):
        ifm.configureLicense('viewer')
    else:
        try:
            ifm.forceLicense('feflow:options=VIEWER')
        except Exception:
            ifm.forceLicense('Viewer')

force_viewer_license()


class POSTPROCESSOR:

    #Componentes del balance y sus metodos In/Out en el objeto budget de IFM
    BUDGET_COMPONENTS = (
        ('DIRICHLET', 'getDirichletIn', 'getDirichletOut'),
        ('CAUCHY', 'getCauchyIn', 'getCauchyOut'),
        ('WELL', 'getWellIn', 'getWellOut'),
        ('NEUMANN', 'getNeumannIn', 'getNeumannOut'),
        ('BULK', 'getBulkIn', 'getBulkOut'),
    )

    #IFM solo maneja un documento a la vez: se guarda cual esta abierto para
    #cerrarlo antes de abrir otro y no mezclar resultados entre modelos
    _active = None

    def __init__(self, DAC_NAME, INITIAL_DATE, list_SELECT):
        dname = settings.dname
        self.DAC_NAME = DAC_NAME
        self.DAC_PATH = os.path.join(dname, DAC_NAME)
        self.DAC = None
        self._head_df = None
        self._conc_df = None
        self.activate()

        self.numObsPoints = self.DAC.getNumberOfValidObsPoints()
        ##Steady State
        if os.path.exists(dname+'/SS_headObservationData.csv'):
            self.SS_headObservationData = pd.read_csv(dname+'/SS_headObservationData.csv', delimiter=';')

        #TRANSPORT
        #Loading Concentration data and defining number ID of mass observation point
        self.concObservationPointID = []
        if os.path.exists(dname+'/concObservationData.csv'):
            self.concObservationData = pd.read_csv(dname+'/concObservationData.csv', delimiter=';', dayfirst=True, parse_dates=['ShortDate'], keep_default_na=False)
            self.concObservationData.sort_values(axis=0, by=['Name', 'ShortDate'], inplace=True)
            self.concObservationData.reset_index(drop=True, inplace=True)
            self.concObservationData['ShortDate'] = pd.to_datetime(self.concObservationData['ShortDate'], dayfirst=True, errors='coerce')
            self.concObservationPoints = self.concObservationData['Name'].unique()
            conc_ids = (self.DAC.findObsByLabel(COP) for COP in self.concObservationPoints)
            self.concObservationPointID = sorted(numId for numId in conc_ids if numId > -1)

        #Loading Head data and defining number ID of head observation point
        self.headObservationData_model_day = pd.read_csv(dname+'/headObservationData.csv', delimiter=';', dayfirst=True, parse_dates=['ShortDate'], keep_default_na=False)
        self.headObservationData = self.headObservationData_model_day.copy()
        self.headObservationData['ShortDate'] = pd.to_datetime(self.headObservationData['ShortDate'], dayfirst=True, errors='coerce')
        self.headObservationData.dropna(axis=0, how='any', inplace=True)
        self.headObservationData.sort_values(axis=0, by=['Name', 'ShortDate'], inplace=True)
        self.headObservationData.reset_index(drop=True, inplace=True)
        concIDSet = set(self.concObservationPointID)
        #En FEFLOW 10 getNumberOfValidObsPoints() tambien cuenta los puntos duplicados
        #para transporte (sin label), cuyos IDs el kernel rechaza al consultar valores.
        #Se filtran: solo IDs con label no vacio y sin labels repetidos.
        self.headObservationPointID = []
        self.headObservationPointList = []
        seen_labels = set()
        for i in range(self.numObsPoints):
            if i in concIDSet:
                continue
            try:
                label = self.DAC.getObsLabel(i)
            except RuntimeError:
                continue
            if label and label not in seen_labels:
                seen_labels.add(label)
                self.headObservationPointID.append(i)
                self.headObservationPointList.append(label)

        #Setting time
        self.INITIAL_DATE = datetime(INITIAL_DATE[0], INITIAL_DATE[1], INITIAL_DATE[2])
        self.timeStepList = self.DAC.getTimeSteps()
        self.timeStepListRange = range(len(self.timeStepList))
        self.list_TIME = [step[1] for step in self.timeStepList]
        self.list_DELTA_TIME = [step[2] for step in self.timeStepList]
        #Lista de selecciones para calcular balance
        self.list_SELECT = list_SELECT

    def activate(self):
        '''Deja este DAC como unico documento abierto en IFM.'''
        current = POSTPROCESSOR._active
        if current is self and self.DAC is not None:
            return
        if current is not None:
            current.close()
        self.DAC = ifm.loadDocument(self.DAC_PATH)
        POSTPROCESSOR._active = self

    def close(self):
        if self.DAC is not None:
            try:
                self.DAC.closeDocument()
            except Exception:
                pass
            self.DAC = None
        if POSTPROCESSOR._active is self:
            POSTPROCESSOR._active = None

    def list_DATE(self):
        final_dates = (self.INITIAL_DATE + timedelta(t) for t in self.list_TIME)
        return [datetime(d.year, d.month, d.day) for d in final_dates]

    def _obs_time_series(self, obsPointIDs, getValueName):
        #Recorre los pasos de tiempo una sola vez, cacheando los labels de los
        #puntos de observacion en lugar de pedirlos en cada iteracion
        self.activate()
        getValue = getattr(self.DAC, getValueName)
        labels = [self.DAC.getObsLabel(numId) for numId in obsPointIDs]
        series = {label: [] for label in labels}
        for timeStep in self.timeStepListRange:
            self.DAC.loadTimeStep(timeStep)
            for numId, label in zip(obsPointIDs, labels):
                series[label].append(getValue(numId))
        return pd.DataFrame(series)

    def Head(self):
        if self._head_df is None:
            self._head_df = self._obs_time_series(self.headObservationPointID, 'getFlowValueOfObsIdAtCurrentTime')
        return self._head_df

    def Conc(self):
        if self._conc_df is None:
            self._conc_df = self._obs_time_series(self.concObservationPointID, 'getMassValueOfObsIdAtCurrentTime')
        return self._conc_df

    def Selection_type(self):
        self.activate()
        return {name: (1 if self.DAC.findSelection(1, name) != -1 else 0) for name in self.list_SELECT}

    def Nodal_domain(self, selection_type_dic):
        self.activate()
        return {name: [int(node) for node in self.DAC.getSelectionItems(selection_type_dic[name], name)]
                for name in self.list_SELECT}

    def Balance(self, domain_list, domain_list_type):
        self.activate()
        typeBudget = 0  #flow budget
        budgetDomainList = {name+'_'+comp: [] for name in domain_list for comp, _, _ in self.BUDGET_COMPONENTS}
        for timeStep in self.timeStepListRange:  #cambiar a timeStep + 1 si los bombeos no están bien definidos
            self.DAC.loadTimeStep(timeStep)
            for nodalSelectName, curNodeList in domain_list.items():
                if domain_list_type[nodalSelectName] == 0:
                    budget = self.DAC.budgetComputeNodal(typeBudget, curNodeList, True)  #carga el balance de los nodos
                else:
                    budget = self.DAC.budgetComputeSubdomain(typeBudget, curNodeList)
                for comp, getIn, getOut in self.BUDGET_COMPONENTS:
                    neto = getattr(budget, getIn)() - getattr(budget, getOut)()
                    budgetDomainList[nodalSelectName+'_'+comp].append(neto)
        return pd.DataFrame(budgetDomainList)
