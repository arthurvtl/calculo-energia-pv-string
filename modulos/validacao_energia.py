"""
Módulo de validação e comparação de energia.

Compara três métodos de cálculo contra o Daily Power Yields:
- Integral do Total DC Power
- Integral de MPPT current × MPPT voltage
- Integral de PV current × PV voltage (soma de todos os PVs)

O intervalo entre medições é de 30 minutos (ΔT = 0.5 horas).
"""

import re
from datetime import time as dt_time

import pandas as pd
from typing import Dict, List, Optional, Tuple


class ValidadorEnergia:
    """
    Classe para validar e comparar diferentes métodos de cálculo de energia.

    Compara:
    1. Daily Power Yields (valor reportado pelo inversor)
    2. Integral do Total DC Power
    3. Integral de MPPT current × MPPT voltage
    4. Integral de PV current × PV voltage (soma de todos os PVs)
    """

    def __init__(self, dados: pd.DataFrame):
        self.dados = dados
        self.intervalo_horas = self._calcular_intervalo()
        self.colunas_disponiveis = self._identificar_colunas_disponiveis()

    @staticmethod
    def _interpolar_serie(serie: pd.Series) -> pd.Series:
        """
        Interpola NaN linearmente entre leituras válidas.
        NaN nas bordas são preenchidos com 0.
        """
        return serie.interpolate(method='linear').fillna(0).clip(lower=0)

    def _calcular_intervalo(self) -> float:
        """
        Calcula o intervalo de tempo entre medições em horas.

        Usa a mediana dos intervalos válidos (entre 5 min e 3 horas)
        para robustez contra timestamps anômalos.
        Retorna 0.5 (30 minutos) como padrão.
        """
        if 'Data' not in self.dados.columns or len(self.dados) < 2:
            return 0.5

        try:
            datas = self.dados['Data'].dropna().sort_values().reset_index(drop=True)
            if len(datas) >= 2:
                diffs_seconds = datas.diff().dropna().dt.total_seconds()
                diffs_validos = diffs_seconds[(diffs_seconds >= 300) & (diffs_seconds <= 10800)]
                if not diffs_validos.empty:
                    return diffs_validos.median() / 3600
        except Exception:
            pass

        return 0.5

    def _identificar_colunas_disponiveis(self) -> Dict[str, Dict]:
        """
        Identifica quais tipos de colunas estão disponíveis nos dados.
        """
        resultado = {
            'inversores': [],
            'tem_total_dc_power': False,
            'tem_mppt': False,
            'tem_pv': False,
            'tem_daily_power_yields': False,
            'colunas_total_dc_power': {},
            'colunas_mppt': {},
            'colunas_pv': {},
            'colunas_dpy': {}
        }

        inversores_set = set()

        for coluna in self.dados.columns:
            match_inversor = re.match(r'(Inversor \d+)_(.+)', coluna)
            if not match_inversor:
                continue

            inversor = match_inversor.group(1)
            tipo = match_inversor.group(2)
            inversores_set.add(inversor)

            if 'total dc power' in tipo.lower():
                resultado['tem_total_dc_power'] = True
                resultado['colunas_total_dc_power'].setdefault(inversor, []).append(coluna)

            elif 'mppt' in tipo.lower():
                resultado['tem_mppt'] = True
                resultado['colunas_mppt'].setdefault(inversor, {'current': [], 'voltage': []})
                if 'current' in tipo.lower() or 'corrente' in tipo.lower():
                    resultado['colunas_mppt'][inversor]['current'].append(coluna)
                elif 'voltage' in tipo.lower() or 'tensão' in tipo.lower() or 'tensao' in tipo.lower():
                    resultado['colunas_mppt'][inversor]['voltage'].append(coluna)

            elif re.match(r'PV\d+', tipo):
                resultado['tem_pv'] = True
                resultado['colunas_pv'].setdefault(inversor, {'current': [], 'voltage': []})
                if 'current' in tipo.lower():
                    resultado['colunas_pv'][inversor]['current'].append(coluna)
                elif 'voltage' in tipo.lower():
                    resultado['colunas_pv'][inversor]['voltage'].append(coluna)

            elif ('daily power yields' in tipo.lower() or
                  'geração diária' in tipo.lower() or
                  'geracao diaria' in tipo.lower()):
                resultado['tem_daily_power_yields'] = True
                resultado['colunas_dpy'][inversor] = coluna

        resultado['inversores'] = sorted(list(inversores_set))
        return resultado

    def obter_disponibilidade(self) -> Dict:
        """
        Retorna informações sobre quais dados estão disponíveis para comparação.
        """
        return {
            'inversores': self.colunas_disponiveis['inversores'],
            'Total DC Power': self.colunas_disponiveis['tem_total_dc_power'],
            'MPPT (current/voltage)': self.colunas_disponiveis['tem_mppt'],
            'PV (current/voltage)': self.colunas_disponiveis['tem_pv'],
            'Daily Power Yields': self.colunas_disponiveis['tem_daily_power_yields'],
            'intervalo_medicoes_horas': self.intervalo_horas
        }

    def _integrar_potencia(self, serie_potencia: pd.Series) -> float:
        """
        Calcula energia: Energia = Σ (Potência × ΔT), onde ΔT = intervalo_horas.

        Args:
            serie_potencia: Série com valores de potência (em kW)

        Returns:
            Energia total em kWh
        """
        valores = serie_potencia.dropna()
        valores = valores[valores >= 0]
        if len(valores) == 0:
            return 0.0
        return valores.sum() * self.intervalo_horas

    def calcular_energia_total_dc_power(self, inversor: str) -> Optional[float]:
        """Calcula energia pela integral do Total DC Power."""
        if not self.colunas_disponiveis['tem_total_dc_power']:
            return None
        if inversor not in self.colunas_disponiveis['colunas_total_dc_power']:
            return None

        colunas = self.colunas_disponiveis['colunas_total_dc_power'][inversor]
        if not colunas:
            return None

        return self._integrar_potencia(self.dados[colunas[0]])

    def calcular_energia_mppt(self, inversor: str) -> Optional[float]:
        """
        Calcula energia total somando todos os MPPTs disponíveis.

        Fórmula: Energia = Σ (Σ (I_MPPT × V_MPPT × ΔT) / 1000) para todos os MPPTs
        """
        if not self.colunas_disponiveis['tem_mppt']:
            return None
        if inversor not in self.colunas_disponiveis['colunas_mppt']:
            return None

        mppt_data = self.colunas_disponiveis['colunas_mppt'][inversor]
        if not mppt_data['current'] or not mppt_data['voltage']:
            return None

        mppt_pairs = self._parear_colunas_mppt(mppt_data['current'], mppt_data['voltage'])
        energia_total_kwh = 0.0

        for col_current, col_voltage in mppt_pairs.values():
            current = self._interpolar_serie(self.dados[col_current])
            voltage = self._interpolar_serie(self.dados[col_voltage])
            potencia_kw = (current * voltage) / 1000
            energia_total_kwh += self._integrar_potencia(potencia_kw)

        return energia_total_kwh

    def _parear_colunas_mppt(
        self,
        colunas_current: List[str],
        colunas_voltage: List[str]
    ) -> Dict[str, Tuple[str, str]]:
        """
        Pareia colunas de corrente e tensão pelo número de MPPT.

        Returns:
            Dicionário {mppt_id: (coluna_current, coluna_voltage)}
        """
        pares = {}
        for col_c in colunas_current:
            match = re.search(r'MPPT\s*(\d+)', col_c, re.IGNORECASE)
            if not match:
                continue
            mppt_num = match.group(1)
            for col_v in colunas_voltage:
                match_v = re.search(r'MPPT\s*(\d+)', col_v, re.IGNORECASE)
                if match_v and match_v.group(1) == mppt_num:
                    pares[mppt_num] = (col_c, col_v)
                    break
        return pares

    def calcular_energia_pvs(self, inversor: str, pvs: Optional[List[int]] = None) -> Optional[float]:
        """
        Calcula energia total somando todos os PVs (strings) selecionados.

        Args:
            inversor: Nome do inversor
            pvs: Lista de PVs para calcular (se None, usa todos disponíveis)
        """
        if not self.colunas_disponiveis['tem_pv']:
            return None
        if inversor not in self.colunas_disponiveis['colunas_pv']:
            return None

        pv_data = self.colunas_disponiveis['colunas_pv'][inversor]
        if not pv_data['current'] or not pv_data['voltage']:
            return None

        pv_pairs = self._parear_colunas_pv(pv_data['current'], pv_data['voltage'])
        energia_total_kwh = 0.0

        for pv_num, (col_current, col_voltage) in pv_pairs.items():
            if pvs is not None and pv_num not in pvs:
                continue
            current = self._interpolar_serie(self.dados[col_current])
            voltage = self._interpolar_serie(self.dados[col_voltage])
            potencia_kw = (current * voltage) / 1000
            energia_total_kwh += self._integrar_potencia(potencia_kw)

        return energia_total_kwh

    def _parear_colunas_pv(
        self,
        colunas_current: List[str],
        colunas_voltage: List[str]
    ) -> Dict[int, Tuple[str, str]]:
        """
        Pareia colunas de corrente e tensão pelo número de PV.
        Lida com formatos PV1, PV01, PV10, etc.
        """
        pares = {}
        for col_c in colunas_current:
            match = re.search(r'PV(\d+)', col_c)
            if not match:
                continue
            pv_num = int(match.group(1))
            for col_v in colunas_voltage:
                match_v = re.search(r'PV(\d+)', col_v)
                if match_v and int(match_v.group(1)) == pv_num:
                    pares[pv_num] = (col_c, col_v)
                    break
        return pares

    def _obter_dpy_por_dia(self, inversor: str) -> pd.DataFrame:
        """
        Obtém o DPY correto de cada dia usando o valor das 23:30.

        Às 00:00/00:30 do dia seguinte, o DPY ainda exibe o valor do dia anterior
        (carryover), por isso o valor correto é o das 23:30.
        """
        if not self.colunas_disponiveis['tem_daily_power_yields']:
            return pd.DataFrame(columns=['Data', 'DPY_kWh'])
        if inversor not in self.colunas_disponiveis['colunas_dpy']:
            return pd.DataFrame(columns=['Data', 'DPY_kWh'])
        if 'Data' not in self.dados.columns:
            return pd.DataFrame(columns=['Data', 'DPY_kWh'])

        coluna = self.colunas_disponiveis['colunas_dpy'][inversor]
        dados_temp = self.dados[['Data', coluna]].copy()
        dados_temp['_data'] = dados_temp['Data'].dt.date
        dados_temp['_hora'] = dados_temp['Data'].dt.time

        dados_2330 = dados_temp[dados_temp['_hora'] == dt_time(23, 30)]

        if not dados_2330.empty:
            dpy_por_dia = dados_2330.groupby('_data')[coluna].first().reset_index()
        else:
            dados_validos = dados_temp[dados_temp['_hora'] >= dt_time(2, 0)]
            dpy_por_dia = dados_validos.groupby('_data')[coluna].last().reset_index()

        dpy_por_dia.columns = ['Data', 'DPY_kWh']
        return dpy_por_dia

    def obter_daily_power_yields_total(self, inversor: str) -> Optional[float]:
        """
        Obtém o valor total do Daily Power Yields somando o valor das 23:30 de cada dia.
        """
        dpy_por_dia = self._obter_dpy_por_dia(inversor)
        if dpy_por_dia.empty:
            return None
        return dpy_por_dia['DPY_kWh'].sum()

    def comparar_metodos(self, inversor: str, pvs: Optional[List[int]] = None) -> Dict:
        """
        Compara todos os métodos disponíveis de cálculo de energia para um inversor.
        """
        resultado = {
            'inversor': inversor,
            'intervalo_medicoes_horas': self.intervalo_horas,
            'metodos': {},
            'comparacoes': {}
        }

        dpy = self.obter_daily_power_yields_total(inversor)
        if dpy is not None:
            resultado['metodos']['Daily Power Yields (kWh)'] = round(dpy, 2)

        energia_dc = self.calcular_energia_total_dc_power(inversor)
        if energia_dc is not None:
            resultado['metodos']['Integral Total DC Power (kWh)'] = round(energia_dc, 2)

        energia_mppt = self.calcular_energia_mppt(inversor)
        if energia_mppt is not None:
            resultado['metodos']['Integral MPPT I×V (kWh)'] = round(energia_mppt, 2)

        energia_pv = self.calcular_energia_pvs(inversor, pvs)
        if energia_pv is not None:
            resultado['metodos']['Integral PV I×V (kWh)'] = round(energia_pv, 2)

        if dpy is not None and dpy > 0:
            if energia_dc is not None:
                resultado['comparacoes']['Total DC Power vs DPY (%)'] = round(((energia_dc - dpy) / dpy) * 100, 2)
            if energia_mppt is not None:
                resultado['comparacoes']['MPPT I×V vs DPY (%)'] = round(((energia_mppt - dpy) / dpy) * 100, 2)
            if energia_pv is not None:
                resultado['comparacoes']['PV I×V vs DPY (%)'] = round(((energia_pv - dpy) / dpy) * 100, 2)

        return resultado

    def comparar_mppt_vs_dpy(self, inversor: str) -> Dict:
        """
        Comparação focada em MPPT vs Daily Power Yields por inversor.

        Returns:
            Dicionário com energia de cada MPPT, total, DPY e diferença percentual.
        """
        resultado = {
            'inversor': inversor,
            'intervalo_horas': self.intervalo_horas,
            'mppts': {},
            'energia_total_mppt_kwh': 0.0,
            'daily_power_yields_kwh': None,
            'diferenca_percentual': None
        }

        dpy = self.obter_daily_power_yields_total(inversor)
        if dpy is not None:
            resultado['daily_power_yields_kwh'] = round(dpy, 2)

        if inversor not in self.colunas_disponiveis.get('colunas_mppt', {}):
            return resultado

        mppt_data = self.colunas_disponiveis['colunas_mppt'][inversor]
        pares = self._parear_colunas_mppt(mppt_data['current'], mppt_data['voltage'])
        energia_total = 0.0

        for mppt_id, (col_current, col_voltage) in pares.items():
            current = self._interpolar_serie(self.dados[col_current])
            voltage = self._interpolar_serie(self.dados[col_voltage])
            potencia_kw = (current * voltage) / 1000
            energia_kwh = self._integrar_potencia(potencia_kw)

            resultado['mppts'][f'MPPT {mppt_id}'] = {
                'energia_kwh': round(energia_kwh, 2),
                'coluna_current': col_current,
                'coluna_voltage': col_voltage
            }
            energia_total += energia_kwh

        resultado['energia_total_mppt_kwh'] = round(energia_total, 2)

        if dpy is not None and dpy > 0:
            resultado['diferenca_percentual'] = round(((energia_total - dpy) / dpy) * 100, 2)

        return resultado

    def comparar_total_dc_power_vs_dpy(self, inversor: str) -> Dict:
        """Comparação focada em Total DC Power vs Daily Power Yields."""
        resultado = {
            'inversor': inversor,
            'intervalo_horas': self.intervalo_horas,
            'energia_total_dc_kwh': None,
            'daily_power_yields_kwh': None,
            'diferenca_percentual': None
        }

        dpy = self.obter_daily_power_yields_total(inversor)
        if dpy is not None:
            resultado['daily_power_yields_kwh'] = round(dpy, 2)

        energia_dc = self.calcular_energia_total_dc_power(inversor)
        if energia_dc is not None:
            resultado['energia_total_dc_kwh'] = round(energia_dc, 2)

        if dpy is not None and dpy > 0 and energia_dc is not None:
            resultado['diferenca_percentual'] = round(((energia_dc - dpy) / dpy) * 100, 2)

        return resultado

    def gerar_relatorio_completo(self) -> pd.DataFrame:
        """
        Gera relatório comparando todos os métodos para todos os inversores.
        """
        linhas = []
        for inversor in self.colunas_disponiveis['inversores']:
            linha = {'Inversor': inversor}

            dpy = self.obter_daily_power_yields_total(inversor)
            linha['DPY (kWh)'] = round(dpy, 2) if dpy else None

            comp_dc = self.comparar_total_dc_power_vs_dpy(inversor)
            linha['Total DC Power (kWh)'] = comp_dc['energia_total_dc_kwh']
            linha['Diff DC vs DPY (%)'] = comp_dc['diferenca_percentual']

            comp_mppt = self.comparar_mppt_vs_dpy(inversor)
            linha['MPPT I×V (kWh)'] = comp_mppt['energia_total_mppt_kwh']
            linha['Diff MPPT vs DPY (%)'] = comp_mppt['diferenca_percentual']

            for mppt_nome, mppt_dados in comp_mppt['mppts'].items():
                linha[f'{mppt_nome} (kWh)'] = mppt_dados['energia_kwh']

            linhas.append(linha)

        return pd.DataFrame(linhas)

    def calcular_energia_diaria_por_inversor(self, inversor: str) -> pd.DataFrame:
        """
        Calcula a energia diária de um inversor pelos diferentes métodos.

        Returns:
            DataFrame com colunas: Data, Energia_MPPT_kWh, Energia_DC_kWh, DPY_kWh
        """
        if 'Data' not in self.dados.columns:
            return pd.DataFrame()

        dados_temp = self.dados.copy()
        dados_temp['_data'] = dados_temp['Data'].dt.date
        resultados = []

        for data in dados_temp['_data'].unique():
            if pd.isna(data):
                continue

            dados_dia = dados_temp[dados_temp['_data'] == data]
            linha = {'Data': data}

            energia_mppt = 0.0
            if inversor in self.colunas_disponiveis.get('colunas_mppt', {}):
                mppt_data = self.colunas_disponiveis['colunas_mppt'][inversor]
                pares = self._parear_colunas_mppt(mppt_data['current'], mppt_data['voltage'])
                for col_c, col_v in pares.values():
                    current = self._interpolar_serie(dados_dia[col_c])
                    voltage = self._interpolar_serie(dados_dia[col_v])
                    energia_mppt += ((current * voltage) / 1000 * self.intervalo_horas).sum()

            linha['Energia_MPPT_kWh'] = round(energia_mppt, 2)

            energia_dc = 0.0
            if inversor in self.colunas_disponiveis.get('colunas_total_dc_power', {}):
                colunas = self.colunas_disponiveis['colunas_total_dc_power'][inversor]
                if colunas:
                    potencia = self._interpolar_serie(dados_dia[colunas[0]])
                    energia_dc = (potencia * self.intervalo_horas).sum()

            linha['Energia_DC_kWh'] = round(energia_dc, 2) if energia_dc > 0 else None

            dpy = 0.0
            if inversor in self.colunas_disponiveis.get('colunas_dpy', {}):
                coluna = self.colunas_disponiveis['colunas_dpy'][inversor]
                dados_2330 = dados_dia[dados_dia['Data'].dt.time == dt_time(23, 30)]
                if not dados_2330.empty:
                    dpy = dados_2330[coluna].iloc[0]
                else:
                    dados_validos = dados_dia[dados_dia['Data'].dt.time >= dt_time(2, 0)]
                    if not dados_validos.empty:
                        dpy = dados_validos[coluna].iloc[-1]

            linha['DPY_kWh'] = round(dpy, 2) if pd.notna(dpy) and dpy > 0 else None
            resultados.append(linha)

        return pd.DataFrame(resultados)

    def calcular_energia_diaria_todos_inversores(self) -> Dict[str, pd.DataFrame]:
        """Calcula a energia diária de todos os inversores."""
        resultado = {}
        for inversor in self.colunas_disponiveis['inversores']:
            df = self.calcular_energia_diaria_por_inversor(inversor)
            if not df.empty:
                resultado[inversor] = df
        return resultado

    def obter_dados_para_graficos(self) -> Dict:
        """
        Prepara todos os dados necessários para os gráficos de validação.
        """
        resultado = {
            'comparacao_metodos': [],
            'comparacao_inversores': [],
            'diferencas': [],
            'evolucao_diaria': {}
        }

        for inversor in self.colunas_disponiveis['inversores']:
            comp_mppt = self.comparar_mppt_vs_dpy(inversor)
            comp_dc = self.comparar_total_dc_power_vs_dpy(inversor)

            resultado['comparacao_metodos'].append({
                'inversor': inversor,
                'dpy': comp_mppt['daily_power_yields_kwh'],
                'mppt': comp_mppt['energia_total_mppt_kwh'],
                'dc_power': comp_dc['energia_total_dc_kwh']
            })

            resultado['comparacao_inversores'].append({
                'inversor': inversor,
                'energia_kwh': comp_mppt['energia_total_mppt_kwh'],
                'dpy_kwh': comp_mppt['daily_power_yields_kwh'],
                'diff_percent': comp_mppt['diferenca_percentual']
            })

            resultado['diferencas'].append({
                'inversor': inversor,
                'diff_mppt': comp_mppt['diferenca_percentual'],
                'diff_dc': comp_dc['diferenca_percentual']
            })

            df_diario = self.calcular_energia_diaria_por_inversor(inversor)
            if not df_diario.empty:
                resultado['evolucao_diaria'][inversor] = df_diario

        return resultado

    def comparar_todos_inversores(self, pvs_por_inversor: Optional[Dict[str, List[int]]] = None) -> pd.DataFrame:
        """
        Compara todos os métodos para todos os inversores.

        Args:
            pvs_por_inversor: Dicionário {inversor: lista_pvs} (opcional)
        """
        resultados = []
        for inversor in self.colunas_disponiveis['inversores']:
            pvs = pvs_por_inversor.get(inversor) if pvs_por_inversor else None
            comp = self.comparar_metodos(inversor, pvs)
            linha = {'Inversor': inversor}
            linha.update(comp['metodos'])
            linha.update(comp['comparacoes'])
            resultados.append(linha)
        return pd.DataFrame(resultados)

    def gerar_serie_temporal_comparacao(self, inversor: str) -> pd.DataFrame:
        """
        Gera série temporal com potência calculada por cada método.
        Útil para gráficos de comparação ao longo do tempo.
        """
        df = pd.DataFrame()

        if 'Data' in self.dados.columns:
            df['Data'] = self.dados['Data']

        if inversor in self.colunas_disponiveis.get('colunas_total_dc_power', {}):
            col = self.colunas_disponiveis['colunas_total_dc_power'][inversor][0]
            df['Total DC Power (kW)'] = self.dados[col]

        if inversor in self.colunas_disponiveis.get('colunas_mppt', {}):
            mppt_data = self.colunas_disponiveis['colunas_mppt'][inversor]
            pares = self._parear_colunas_mppt(mppt_data['current'], mppt_data['voltage'])
            potencia_total = pd.Series(0.0, index=self.dados.index)
            for col_c, col_v in pares.values():
                potencia_total += (self._interpolar_serie(self.dados[col_c]) *
                                   self._interpolar_serie(self.dados[col_v])) / 1000
            df['MPPT I×V (kW)'] = potencia_total

        if inversor in self.colunas_disponiveis.get('colunas_pv', {}):
            pv_data = self.colunas_disponiveis['colunas_pv'][inversor]
            pares = self._parear_colunas_pv(pv_data['current'], pv_data['voltage'])
            potencia_total = pd.Series(0.0, index=self.dados.index)
            for col_c, col_v in pares.values():
                potencia_total += (self._interpolar_serie(self.dados[col_c]) *
                                   self._interpolar_serie(self.dados[col_v])) / 1000
            df['PV I×V (kW)'] = potencia_total

        return df
