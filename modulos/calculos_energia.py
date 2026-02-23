"""
Módulo de cálculos de energia.

Responsabilidades principais:
- Calcular potência instantânea (P = V × I)
- Integrar potência no tempo para obter energia
- Agregar energia por PV, por inversor e por dia
- Calcular diferença entre energia calculada e Daily Power Yields
"""

import re
from datetime import time as dt_time

import pandas as pd
from typing import Dict, List, Optional


class CalculadorEnergia:
    """
    Classe para realizar cálculos de energia em usinas solares.

    Os dados são coletados a cada 30 minutos, então a energia é calculada
    assumindo que a potência medida permanece constante durante esse intervalo.
    """

    INTERVALO_HORAS = 0.5  # 30 minutos em horas

    def calcular_potencia_instantanea(self, tensao: pd.Series, corrente: pd.Series) -> pd.Series:
        """
        Calcula a potência instantânea em Watts: P = V × I

        Valores NaN são interpolados linearmente entre leituras válidas
        para evitar perda de energia em horários de pico solar.
        Valores NaN nas bordas são preenchidos com 0.
        """
        tensao_limpa = tensao.interpolate(method='linear').fillna(0).clip(lower=0)
        corrente_limpa = corrente.interpolate(method='linear').fillna(0).clip(lower=0)
        return tensao_limpa * corrente_limpa

    def calcular_energia_periodo(self, potencias: pd.Series, em_kwh: bool = True) -> float:
        """
        Calcula a energia total: Energia = Σ (Potência × 0.5h)

        Args:
            potencias: Série com valores de potência em Watts
            em_kwh: Se True, retorna em kWh; se False, em Wh
        """
        energia_wh = potencias.sum() * self.INTERVALO_HORAS
        return energia_wh / 1000 if em_kwh else energia_wh

    def calcular_energia_por_dia(self, dados: pd.DataFrame, coluna_potencia: str) -> pd.DataFrame:
        """
        Agrupa potências por dia e calcula a energia diária em kWh.

        Fórmula: E_dia = Σ (P[i] × 0.5h) / 1000

        Args:
            dados: DataFrame com coluna 'Data' e coluna de potência
            coluna_potencia: Nome da coluna com valores de potência (em Watts)
        """
        dados_temp = dados.copy()
        dados_temp['DataDia'] = dados_temp['Data'].dt.date

        energia_diaria = dados_temp.groupby('DataDia')[coluna_potencia].apply(
            lambda x: x.sum() * self.INTERVALO_HORAS / 1000
        ).reset_index()

        energia_diaria.columns = ['Data', 'Energia_kWh']
        return energia_diaria

    def calcular_energia_pv(
        self,
        carregador,
        inversor: str,
        pv: int,
        dados_filtrados: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Calcula a energia gerada por um PV específico.

        Fórmula: Energia = Σ (I × V × 0.5h) / 1000

        Args:
            carregador: Instância do CarregadorDados
            inversor: Nome do inversor
            pv: Número do PV (string)
            dados_filtrados: DataFrame filtrado pelo período (opcional)
        """
        dados = dados_filtrados if dados_filtrados is not None else carregador.dados_brutos

        coluna_corrente = f"{inversor}_PV{pv:02d} current"
        coluna_tensao = f"{inversor}_PV{pv:02d} voltage"

        if coluna_corrente not in dados.columns or coluna_tensao not in dados.columns:
            return pd.DataFrame(columns=['Data', 'Energia_kWh'])

        potencia = self.calcular_potencia_instantanea(dados[coluna_tensao], dados[coluna_corrente])
        dados_temp = pd.DataFrame({'Data': dados['Data'], 'Potencia_W': potencia})
        return self.calcular_energia_por_dia(dados_temp, 'Potencia_W')

    def calcular_energia_total_pvs(
        self,
        carregador,
        inversor: str,
        pvs: List[int],
        dados_filtrados: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Calcula energia total somando todos os PVs selecionados.

        Args:
            carregador: Instância do CarregadorDados
            inversor: Nome do inversor
            pvs: Lista de números dos PVs
            dados_filtrados: DataFrame filtrado (opcional)
        """
        if not pvs:
            return pd.DataFrame(columns=['Data', 'Energia_kWh'])

        energias_pvs = []
        for pv in pvs:
            energia_pv = self.calcular_energia_pv(carregador, inversor, pv, dados_filtrados)
            energias_pvs.append(energia_pv.rename(columns={'Energia_kWh': f'PV{pv:02d}_kWh'}))

        resultado = energias_pvs[0]
        for i in range(1, len(energias_pvs)):
            resultado = resultado.merge(energias_pvs[i], on='Data', how='outer')

        colunas_energia = [col for col in resultado.columns if col.endswith('_kWh')]
        resultado['Energia_Total_kWh'] = resultado[colunas_energia].sum(axis=1)

        return resultado

    def obter_daily_power_yields_por_dia(
        self,
        carregador,
        inversor: str,
        dados_filtrados: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Obtém a Geração Diária (Daily Power Yields) agregada por dia.

        A Geração Diária é acumulativa durante o dia, portanto utiliza
        o valor registrado às 23:30 como referência do dia.
        Às 00:00/00:30 do dia seguinte o valor ainda aparece (carryover),
        por isso são ignorados registros com hora < 02:00.
        """
        dados = dados_filtrados if dados_filtrados is not None else carregador.dados_brutos

        possiveis_nomes = [
            f"{inversor}_Daily power yields",
            f"{inversor}_Geração Diária",
            f"{inversor}_Geração diária",
            f"{inversor}_Geracao Diaria",
            f"{inversor}_geracao diaria"
        ]

        coluna_dpy = next((n for n in possiveis_nomes if n in dados.columns), None)

        if coluna_dpy is None:
            return pd.DataFrame(columns=['Data', 'Daily_Power_Yields_kWh'])

        dados_temp = dados[['Data', coluna_dpy]].copy()
        dados_temp['DataDia'] = dados_temp['Data'].dt.date
        dados_temp['Hora'] = dados_temp['Data'].dt.time

        dados_2330 = dados_temp[dados_temp['Hora'] == dt_time(23, 30)]

        if not dados_2330.empty:
            dpy_diario = dados_2330.groupby('DataDia')[coluna_dpy].first().reset_index()
        else:
            dados_validos = dados_temp[dados_temp['Hora'] >= dt_time(2, 0)]
            dpy_diario = dados_validos.groupby('DataDia')[coluna_dpy].last().reset_index()

        dpy_diario.columns = ['Data', 'Daily_Power_Yields_kWh']
        return dpy_diario

    def calcular_percentual_perda(self, daily_power_yields: float, energia_calculada: float) -> float:
        """
        Calcula diferença percentual: ((DPY - Calculado) / DPY) × 100

        Positivo: DPY maior que o calculado.
        Negativo: calculado maior que DPY.
        """
        if daily_power_yields == 0 or pd.isna(daily_power_yields):
            return 0.0
        return ((daily_power_yields - energia_calculada) / daily_power_yields) * 100

    def calcular_comparativo_completo(
        self,
        carregador,
        inversor: str,
        pvs: List[int],
        dados_filtrados: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Calcula comparativo: energia calculada por PVs vs Geração Diária.

        Returns:
            DataFrame com Data, energia por PV, energia total, DPY e percentual de diferença.
        """
        energia_pvs = self.calcular_energia_total_pvs(carregador, inversor, pvs, dados_filtrados)
        dpy = self.obter_daily_power_yields_por_dia(carregador, inversor, dados_filtrados)

        if energia_pvs.empty:
            return pd.DataFrame()

        comparativo = energia_pvs.merge(dpy, on='Data', how='outer')
        comparativo['Perda_Percentual'] = comparativo.apply(
            lambda row: self.calcular_percentual_perda(
                row.get('Daily_Power_Yields_kWh', 0),
                row.get('Energia_Total_kWh', 0)
            ),
            axis=1
        )
        return comparativo

    def calcular_energia_por_pv_detalhado(
        self,
        carregador,
        inversores_pvs: Dict[str, List[int]],
        dados_filtrados: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Calcula energia detalhada por PV para múltiplos inversores.

        Args:
            carregador: Instância do CarregadorDados
            inversores_pvs: Dicionário {inversor: [lista de pvs]}
            dados_filtrados: DataFrame filtrado (opcional)
        """
        resultados = []
        for inversor, pvs in inversores_pvs.items():
            for pv in pvs:
                energia_pv = self.calcular_energia_pv(carregador, inversor, pv, dados_filtrados)
                energia_pv['Inversor'] = inversor
                energia_pv['PV'] = f'PV{pv:02d}'
                resultados.append(energia_pv)

        return pd.concat(resultados, ignore_index=True) if resultados else pd.DataFrame()

    def calcular_energia_mppt(
        self,
        carregador,
        inversor: str,
        mppt: int,
        dados_filtrados: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Calcula a energia gerada por um MPPT específico.

        Tenta múltiplos formatos de nome de coluna:
        "MPPT X current/voltage", "MPPTX current/voltage",
        "Corrente/Tensão MPPT X", "Corrente/Tensão MPPTX".
        """
        dados = dados_filtrados if dados_filtrados is not None else carregador.dados_brutos

        formatos = [
            (f"{inversor}_MPPT {mppt} current", f"{inversor}_MPPT {mppt} voltage"),
            (f"{inversor}_MPPT{mppt} current", f"{inversor}_MPPT{mppt} voltage"),
            (f"{inversor}_Corrente MPPT {mppt}", f"{inversor}_Tensão MPPT {mppt}"),
            (f"{inversor}_Corrente MPPT{mppt}", f"{inversor}_Tensão MPPT{mppt}"),
        ]

        coluna_corrente = coluna_tensao = None
        for col_c, col_v in formatos:
            if col_c in dados.columns and col_v in dados.columns:
                coluna_corrente, coluna_tensao = col_c, col_v
                break

        if coluna_corrente is None:
            return pd.DataFrame(columns=['Data', 'Energia_kWh'])

        potencia = self.calcular_potencia_instantanea(dados[coluna_tensao], dados[coluna_corrente])
        dados_temp = pd.DataFrame({'Data': dados['Data'], 'Potencia_W': potencia})
        return self.calcular_energia_por_dia(dados_temp, 'Potencia_W')

    def identificar_mppts_disponiveis(
        self,
        carregador,
        inversor: str,
        dados_filtrados: Optional[pd.DataFrame] = None
    ) -> List[int]:
        """
        Identifica quais MPPTs estão disponíveis nos dados para um inversor.
        """
        dados = dados_filtrados if dados_filtrados is not None else carregador.dados_brutos
        mppts_encontrados = set()

        for coluna in dados.columns:
            if inversor not in coluna or 'MPPT' not in coluna:
                continue
            if not ('current' in coluna.lower() or 'corrente' in coluna.lower()):
                continue

            match = re.search(r'MPPT\s*(\d+)', coluna, re.IGNORECASE)
            if not match:
                continue

            mppt_num = int(match.group(1))
            col_voltage1 = coluna.replace('current', 'voltage').replace('Current', 'Voltage')
            col_voltage2 = coluna.replace('Corrente', 'Tensão').replace('corrente', 'tensão')
            col_voltage3 = coluna.replace('Corrente MPPT', 'Tensão MPPT')

            if any(c in dados.columns for c in [col_voltage1, col_voltage2, col_voltage3]):
                mppts_encontrados.add(mppt_num)

        return sorted(list(mppts_encontrados))

    def calcular_energia_total_mppts(
        self,
        carregador,
        inversor: str,
        mppts: Optional[List[int]] = None,
        dados_filtrados: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Calcula energia total somando todos os MPPTs disponíveis.

        Se mppts=None, identifica automaticamente todos os MPPTs disponíveis.
        """
        if mppts is None:
            mppts = self.identificar_mppts_disponiveis(carregador, inversor, dados_filtrados)

        if not mppts:
            return pd.DataFrame(columns=['Data', 'Energia_kWh'])

        energias_mppts = []
        for mppt in mppts:
            energia_mppt = self.calcular_energia_mppt(carregador, inversor, mppt, dados_filtrados)
            if not energia_mppt.empty:
                energias_mppts.append(energia_mppt.rename(columns={'Energia_kWh': f'MPPT{mppt}_kWh'}))

        if not energias_mppts:
            return pd.DataFrame(columns=['Data', 'Energia_kWh'])

        resultado = energias_mppts[0]
        for i in range(1, len(energias_mppts)):
            resultado = resultado.merge(energias_mppts[i], on='Data', how='outer')

        colunas_energia = [col for col in resultado.columns if col.endswith('_kWh')]
        resultado['Energia_Total_kWh'] = resultado[colunas_energia].sum(axis=1)
        return resultado

    def calcular_comparativo_mppt_vs_dpy(
        self,
        carregador,
        inversor: str,
        mppts: Optional[List[int]] = None,
        dados_filtrados: Optional[pd.DataFrame] = None
    ) -> pd.DataFrame:
        """
        Calcula comparativo: energia calculada por MPPT vs Daily Power Yields.

        Returns:
            DataFrame com Data, energia por MPPT, energia total, DPY e diferença percentual.
        """
        energia_mppts = self.calcular_energia_total_mppts(carregador, inversor, mppts, dados_filtrados)
        dpy = self.obter_daily_power_yields_por_dia(carregador, inversor, dados_filtrados)

        if energia_mppts.empty:
            return pd.DataFrame()

        comparativo = energia_mppts.merge(dpy, on='Data', how='outer')
        comparativo['Diferenca_Percentual'] = comparativo.apply(
            lambda row: self.calcular_percentual_perda(
                row.get('Daily_Power_Yields_kWh', 0),
                row.get('Energia_Total_kWh', 0)
            ),
            axis=1
        )
        return comparativo
