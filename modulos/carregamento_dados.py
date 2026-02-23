"""
Módulo de carregamento e processamento de dados de telemedidas.

Responsabilidades principais:
- Ler o arquivo CSV de telemedidas
- Montar os nomes de colunas (equipamento + tipo de dado)
- Identificar automaticamente inversores e PVs
- Converter colunas numéricas para `float`
"""

import pandas as pd
from typing import Dict, List, Optional
from datetime import datetime
import re


class CarregadorDados:
    """
    Classe para carregar e processar dados de telemedidas de usinas solares.

    Attributes:
        caminho_arquivo (str): Caminho para o arquivo CSV
        dados_brutos (pd.DataFrame): DataFrame com dados brutos do CSV
        inversores (list): Lista de inversores identificados
        pvs_por_inversor (dict): Dicionário com PVs de cada inversor
    """

    def __init__(self, caminho_arquivo: str):
        self.caminho_arquivo = caminho_arquivo
        self.dados_brutos = None
        self.inversores = []
        self.pvs_por_inversor = {}
        self.data_inicio = None
        self.data_final = None

    def carregar_csv(self) -> pd.DataFrame:
        """
        Carrega o arquivo CSV e processa a estrutura de cabeçalho.

        Estrutura do CSV:
        - Linhas 1-2: Metadados (Data Inicio, Data Final)
        - Linhas 3-5: Cabeçalho multi-nível (Usina, Skid, Equipamento)
        - Linha 6: Tipos de dados (Data, Daily power yields, PV current, etc)
        - Linhas 7+: Dados de medição
        """
        try:
            with open(self.caminho_arquivo, 'r', encoding='utf-8') as arquivo:
                linhas = [arquivo.readline().strip() for _ in range(6)]

            self.data_inicio = linhas[0].split(';')[1] if ';' in linhas[0] else None
            self.data_final = linhas[1].split(';')[1] if ';' in linhas[1] else None

            equipamentos = linhas[4].split(';')
            tipos_dados = linhas[5].split(';')

            nomes_colunas = []
            for i, (equip, tipo) in enumerate(zip(equipamentos, tipos_dados)):
                if i == 0:
                    nomes_colunas.append('Data')
                else:
                    nomes_colunas.append(f"{equip}_{tipo}" if equip else tipo)

            self.dados_brutos = pd.read_csv(
                self.caminho_arquivo,
                sep=';',
                skiprows=6,
                names=nomes_colunas,
                decimal=',',
                na_values=['-', ''],
                encoding='utf-8'
            )

            self.dados_brutos['Data'] = pd.to_datetime(
                self.dados_brutos['Data'],
                format='%d/%m/%Y %H:%M:%S',
                errors='coerce'
            )

            self._identificar_inversores_e_pvs(nomes_colunas)
            self._converter_colunas_numericas()

            return self.dados_brutos

        except Exception as e:
            raise Exception(f"Erro ao carregar CSV: {str(e)}")

    def _identificar_inversores_e_pvs(self, nomes_colunas: List[str]):
        """
        Identifica automaticamente os inversores e seus PVs.

        Args:
            nomes_colunas: Lista com nomes das colunas do CSV
        """
        inversores_set = set()
        pvs_por_inversor_temp = {}

        for coluna in nomes_colunas:
            match = re.match(r'(Inversor \d+)_(.+)', coluna)
            if match:
                inversor = match.group(1)
                tipo_dado = match.group(2)
                inversores_set.add(inversor)

                pv_match = re.match(r'PV(\d+)', tipo_dado)
                if pv_match:
                    pv_numero = int(pv_match.group(1))
                    pvs_por_inversor_temp.setdefault(inversor, set()).add(pv_numero)

        self.inversores = sorted(list(inversores_set))
        self.pvs_por_inversor = {
            inv: sorted(list(pvs_por_inversor_temp.get(inv, [])))
            for inv in self.inversores
        }

    def _converter_colunas_numericas(self):
        """Converte colunas numéricas para float, tratando valores inválidos."""
        for coluna in self.dados_brutos.columns:
            if coluna != 'Data':
                self.dados_brutos[coluna] = pd.to_numeric(self.dados_brutos[coluna], errors='coerce')

    def obter_dados_inversor(self, inversor: str) -> pd.DataFrame:
        """
        Retorna os dados filtrados para um inversor específico.

        Args:
            inversor: Nome do inversor (ex: "Inversor 01")
        """
        colunas_inversor = ['Data'] + [
            col for col in self.dados_brutos.columns if col.startswith(f"{inversor}_")
        ]
        return self.dados_brutos[colunas_inversor].copy()

    def obter_corrente_pv(self, inversor: str, pv: int) -> pd.Series:
        """
        Retorna a série de corrente para um PV específico.

        Tenta os formatos PV01 (com zero) e PV1 (sem zero).
        """
        for fmt in [f"{inversor}_PV{pv:02d} current", f"{inversor}_PV{pv} current"]:
            if fmt in self.dados_brutos.columns:
                return self.dados_brutos[fmt]
        return pd.Series(dtype=float)

    def obter_tensao_pv(self, inversor: str, pv: int) -> pd.Series:
        """
        Retorna a série de tensão para um PV específico.

        Tenta os formatos PV01 (com zero) e PV1 (sem zero).
        """
        for fmt in [f"{inversor}_PV{pv:02d} voltage", f"{inversor}_PV{pv} voltage"]:
            if fmt in self.dados_brutos.columns:
                return self.dados_brutos[fmt]
        return pd.Series(dtype=float)

    def obter_daily_power_yields(self, inversor: str) -> pd.Series:
        """
        Retorna a série de Daily Power Yields para um inversor.

        Aceita diferentes nomes de coluna: "Daily power yields", "Geração Diária", etc.
        """
        possiveis_nomes = [
            f"{inversor}_Daily power yields",
            f"{inversor}_Geração Diária",
            f"{inversor}_Geração diária",
            f"{inversor}_Geracao Diaria",
            f"{inversor}_geracao diaria"
        ]
        for nome in possiveis_nomes:
            if nome in self.dados_brutos.columns:
                return self.dados_brutos[nome]
        return pd.Series(dtype=float)

    def obter_corrente_mppt(self, inversor: str, mppt: int) -> pd.Series:
        """
        Retorna a série de corrente para um MPPT específico.

        Tenta os formatos "MPPT X current" e "MPPTX current".
        """
        for fmt in [f"{inversor}_MPPT {mppt} current", f"{inversor}_MPPT{mppt} current"]:
            if fmt in self.dados_brutos.columns:
                return self.dados_brutos[fmt]
        return pd.Series(dtype=float)

    def obter_tensao_mppt(self, inversor: str, mppt: int) -> pd.Series:
        """
        Retorna a série de tensão para um MPPT específico.

        Tenta os formatos "MPPT X voltage" e "MPPTX voltage".
        """
        for fmt in [f"{inversor}_MPPT {mppt} voltage", f"{inversor}_MPPT{mppt} voltage"]:
            if fmt in self.dados_brutos.columns:
                return self.dados_brutos[fmt]
        return pd.Series(dtype=float)

    def obter_total_dc_power(self, inversor: str) -> pd.Series:
        """Retorna a série de Total DC Power para um inversor."""
        coluna = f"{inversor}_Total DC power"
        if coluna in self.dados_brutos.columns:
            return self.dados_brutos[coluna]
        for col in self.dados_brutos.columns:
            if col.startswith(f"{inversor}_") and 'total dc power' in col.lower():
                return self.dados_brutos[col]
        return pd.Series(dtype=float)

    def obter_datas_disponiveis(self) -> List[datetime]:
        """
        Retorna lista de datas únicas disponíveis nos dados.

        Exclui dias com apenas registros de meia-noite (00:00, 00:30),
        que são carryover do dia anterior. Um dia válido precisa ter
        ao menos um registro com hora >= 06:00.
        """
        if self.dados_brutos is not None:
            dados_temp = self.dados_brutos[['Data']].dropna(subset=['Data']).copy()
            dados_temp['_data'] = dados_temp['Data'].dt.date
            dados_temp['_hora'] = dados_temp['Data'].dt.hour

            datas_com_dados = (
                dados_temp[dados_temp['_hora'] >= 6]
                .groupby('_data')
                .size()
                .index
                .tolist()
            )
            return sorted([d for d in datas_com_dados if pd.notna(d)])
        return []

    def filtrar_por_periodo(self, data_inicio: datetime, data_fim: datetime) -> pd.DataFrame:
        """
        Filtra os dados por um período específico.

        Args:
            data_inicio: Data inicial do filtro
            data_fim: Data final do filtro
        """
        mascara = (
            (self.dados_brutos['Data'].dt.date >= data_inicio) &
            (self.dados_brutos['Data'].dt.date <= data_fim)
        )
        return self.dados_brutos[mascara].copy()
