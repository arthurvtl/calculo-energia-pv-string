"""
Módulo de visualizações.

Gera gráficos interativos com pyecharts renderizados como HTML no Streamlit.
"""

import pandas as pd
from typing import Dict, List, Optional
from pyecharts import options as opts
from pyecharts.charts import Bar, Line
from pyecharts.globals import ThemeType
import streamlit.components.v1 as components


class GeradorGraficos:
    """Classe para gerar gráficos interativos com pyecharts."""

    CORES = [
        '#5470c6', '#91cc75', '#fac858', '#ee6666', '#73c0de',
        '#3ba272', '#fc8452', '#9a60b4', '#ea7ccc', '#48b8d0',
        '#ff9f7f', '#87ceeb', '#ffd700', '#90ee90', '#dda0dd'
    ]

    def __init__(self, largura: str = "100%", altura: str = "500px"):
        self.largura = largura
        self.altura = altura

    def renderizar_no_streamlit(self, grafico, altura: int = 500):
        """Renderiza um gráfico pyecharts no Streamlit."""
        components.html(grafico.render_embed(), height=altura)

    def criar_grafico_energia_por_pv(self, dados: pd.DataFrame, titulo: str = "Energia Gerada por PV (kWh)"):
        """
        Cria gráfico de barras com energia por PV.

        Args:
            dados: DataFrame com colunas 'Data', 'Inversor', 'PV', 'Energia_kWh'
            titulo: Título do gráfico
        """
        if dados.empty:
            return self._criar_grafico_vazio(titulo)

        energia_agregada = dados.groupby(['Inversor', 'PV'])['Energia_kWh'].sum().reset_index()
        pvs_unicos = sorted(energia_agregada['PV'].unique())
        inversores_unicos = sorted(energia_agregada['Inversor'].unique())

        grafico = Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height=self.altura))
        grafico.add_xaxis(pvs_unicos)

        for i, inversor in enumerate(inversores_unicos):
            dados_inversor = energia_agregada[energia_agregada['Inversor'] == inversor]
            valores = [
                round(dados_inversor[dados_inversor['PV'] == pv]['Energia_kWh'].sum(), 2)
                for pv in pvs_unicos
            ]
            grafico.add_yaxis(
                series_name=inversor,
                y_axis=valores,
                itemstyle_opts=opts.ItemStyleOpts(color=self.CORES[i % len(self.CORES)]),
                label_opts=opts.LabelOpts(is_show=False)
            )

        grafico.set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, subtitle="Energia total por PV no período selecionado", pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow", formatter="{b}: {c} kWh"),
            legend_opts=opts.LegendOpts(pos_top="40px", orient="horizontal"),
            xaxis_opts=opts.AxisOpts(name="PV", axislabel_opts=opts.LabelOpts(rotate=45)),
            yaxis_opts=opts.AxisOpts(name="Energia (kWh)", splitline_opts=opts.SplitLineOpts(is_show=True)),
            datazoom_opts=[opts.DataZoomOpts(type_="inside"), opts.DataZoomOpts(type_="slider")]
        )
        return grafico

    def criar_grafico_perda_percentual(self, dados_comparativo: Dict[str, pd.DataFrame], titulo: str = "Percentual de Perda por Inversor"):
        """
        Cria gráfico de linhas com percentual de perda ao longo do tempo.

        Args:
            dados_comparativo: Dicionário {inversor: DataFrame com comparativo}
            titulo: Título do gráfico
        """
        if not dados_comparativo:
            return self._criar_grafico_vazio(titulo)

        todas_datas = set()
        for df in dados_comparativo.values():
            if not df.empty and 'Data' in df.columns:
                todas_datas.update([str(d) for d in df['Data'].tolist()])

        datas_ordenadas = sorted(list(todas_datas))
        if not datas_ordenadas:
            return self._criar_grafico_vazio(titulo)

        grafico = Line(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height=self.altura))
        grafico.add_xaxis(datas_ordenadas)

        for i, (inversor, df) in enumerate(dados_comparativo.items()):
            if df.empty or 'Perda_Percentual' not in df.columns:
                continue
            mapa_perda = dict(zip([str(d) for d in df['Data'].tolist()], df['Perda_Percentual'].tolist()))
            valores = [round(mapa_perda.get(d, 0), 2) for d in datas_ordenadas]
            cor = self.CORES[i % len(self.CORES)]
            grafico.add_yaxis(
                series_name=inversor,
                y_axis=valores,
                is_smooth=True,
                symbol="circle",
                symbol_size=8,
                linestyle_opts=opts.LineStyleOpts(width=3, color=cor),
                itemstyle_opts=opts.ItemStyleOpts(color=cor),
                label_opts=opts.LabelOpts(is_show=False),
                markline_opts=opts.MarkLineOpts(
                    data=[opts.MarkLineItem(y=0, name="Referência")],
                    linestyle_opts=opts.LineStyleOpts(color="#666", type_="dashed")
                )
            )

        grafico.set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, subtitle="Comparação: Daily Power Yields vs Energia Calculada", pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", formatter="{b}<br/>{a}: {c}%"),
            legend_opts=opts.LegendOpts(pos_top="40px", orient="horizontal"),
            xaxis_opts=opts.AxisOpts(name="Data", axislabel_opts=opts.LabelOpts(rotate=45)),
            yaxis_opts=opts.AxisOpts(name="Perda (%)", splitline_opts=opts.SplitLineOpts(is_show=True)),
            datazoom_opts=[opts.DataZoomOpts(type_="inside"), opts.DataZoomOpts(type_="slider")]
        )
        return grafico

    def criar_grafico_comparativo_energia(self, dados_comparativo: Dict[str, pd.DataFrame], titulo: str = "Comparativo: Energia Calculada vs Daily Power Yields"):
        """
        Cria gráfico comparando energia calculada com Daily Power Yields.

        Args:
            dados_comparativo: Dicionário {inversor: DataFrame com comparativo}
            titulo: Título do gráfico
        """
        if not dados_comparativo:
            return self._criar_grafico_vazio(titulo)

        resumo = [
            {
                'Inversor': inv,
                'Energia_Calculada': round(df.get('Energia_Total_kWh', pd.Series([0])).sum(), 2),
                'Daily_Power_Yields': round(df.get('Daily_Power_Yields_kWh', pd.Series([0])).sum(), 2)
            }
            for inv, df in dados_comparativo.items() if not df.empty
        ]

        if not resumo:
            return self._criar_grafico_vazio(titulo)

        df_resumo = pd.DataFrame(resumo)
        grafico = Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height=self.altura))
        grafico.add_xaxis(df_resumo['Inversor'].tolist())
        grafico.add_yaxis(
            "Energia Calculada (PVs)",
            df_resumo['Energia_Calculada'].tolist(),
            itemstyle_opts=opts.ItemStyleOpts(color="#91cc75"),
            label_opts=opts.LabelOpts(is_show=True, position="top", formatter="{c} kWh")
        )
        grafico.add_yaxis(
            "Daily Power Yields",
            df_resumo['Daily_Power_Yields'].tolist(),
            itemstyle_opts=opts.ItemStyleOpts(color="#5470c6"),
            label_opts=opts.LabelOpts(is_show=True, position="top", formatter="{c} kWh")
        )
        grafico.set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, subtitle="Total no período selecionado", pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
            legend_opts=opts.LegendOpts(pos_top="40px", orient="horizontal"),
            xaxis_opts=opts.AxisOpts(name="Inversor"),
            yaxis_opts=opts.AxisOpts(name="Energia (kWh)", splitline_opts=opts.SplitLineOpts(is_show=True))
        )
        return grafico

    def criar_grafico_energia_diaria(self, dados: pd.DataFrame, titulo: str = "Energia Diária por PV"):
        """
        Cria gráfico de barras empilhadas com energia diária por PV.

        Args:
            dados: DataFrame com 'Data', 'Inversor', 'PV', 'Energia_kWh'
            titulo: Título do gráfico
        """
        if dados.empty:
            return self._criar_grafico_vazio(titulo)

        dados = dados.copy()
        dados['ID'] = dados['Inversor'] + ' - ' + dados['PV']
        pivot = dados.pivot_table(index='Data', columns='ID', values='Energia_kWh', aggfunc='sum').fillna(0)
        datas = [str(d) for d in pivot.index.tolist()]
        series = pivot.columns.tolist()

        grafico = Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height=self.altura))
        grafico.add_xaxis(datas)

        for i, serie in enumerate(series):
            grafico.add_yaxis(
                serie,
                [round(v, 2) for v in pivot[serie].tolist()],
                stack="total",
                itemstyle_opts=opts.ItemStyleOpts(color=self.CORES[i % len(self.CORES)]),
                label_opts=opts.LabelOpts(is_show=False)
            )

        grafico.set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
            legend_opts=opts.LegendOpts(pos_top="40px", orient="horizontal", type_="scroll"),
            xaxis_opts=opts.AxisOpts(name="Data", axislabel_opts=opts.LabelOpts(rotate=45)),
            yaxis_opts=opts.AxisOpts(name="Energia (kWh)", splitline_opts=opts.SplitLineOpts(is_show=True)),
            datazoom_opts=[opts.DataZoomOpts(type_="inside"), opts.DataZoomOpts(type_="slider")]
        )
        return grafico

    def _criar_grafico_vazio(self, titulo: str):
        """Cria gráfico vazio com mensagem informativa."""
        grafico = Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height="300px"))
        grafico.add_xaxis(["Sem dados"])
        grafico.add_yaxis("", [0])
        grafico.set_global_opts(
            title_opts=opts.TitleOpts(
                title=titulo,
                subtitle="Selecione inversores e PVs para visualizar os dados",
                pos_left="center"
            )
        )
        return grafico

    def criar_grafico_comparacao_metodos(self, dados: List[Dict], titulo: str = "Comparação: MPPT vs Total DC Power vs Daily Power Yields"):
        """
        Cria gráfico de barras comparando os três métodos de cálculo de energia.

        Args:
            dados: Lista de dicionários com {inversor, dpy, mppt, dc_power}
            titulo: Título do gráfico
        """
        if not dados:
            return self._criar_grafico_vazio(titulo)

        inversores = [d['inversor'] for d in dados]
        valores_dpy = [d.get('dpy', 0) or 0 for d in dados]
        valores_mppt = [d.get('mppt', 0) or 0 for d in dados]
        valores_dc = [d.get('dc_power', 0) or 0 for d in dados]

        grafico = Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height=self.altura))
        grafico.add_xaxis(inversores)
        grafico.add_yaxis(
            "Daily Power Yields",
            valores_dpy,
            itemstyle_opts=opts.ItemStyleOpts(color="#5470c6"),
            label_opts=opts.LabelOpts(is_show=True, position="top", formatter="{c}")
        )

        if any(v > 0 for v in valores_mppt):
            grafico.add_yaxis(
                "∫ MPPT I×V dt",
                valores_mppt,
                itemstyle_opts=opts.ItemStyleOpts(color="#91cc75"),
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter="{c}")
            )

        if any(v > 0 for v in valores_dc):
            grafico.add_yaxis(
                "∫ Total DC Power dt",
                valores_dc,
                itemstyle_opts=opts.ItemStyleOpts(color="#fac858"),
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter="{c}")
            )

        grafico.set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, subtitle="Energia total no período (kWh)", pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow", formatter="{b}<br/>{a}: {c} kWh"),
            legend_opts=opts.LegendOpts(pos_top="40px", orient="horizontal"),
            xaxis_opts=opts.AxisOpts(name="Inversor"),
            yaxis_opts=opts.AxisOpts(name="Energia (kWh)", splitline_opts=opts.SplitLineOpts(is_show=True))
        )
        return grafico

    def criar_grafico_evolucao_diaria_inversor(self, dados: pd.DataFrame, inversor: str, titulo: str = None):
        """
        Cria gráfico de linha com a evolução diária da geração de um inversor.

        Args:
            dados: DataFrame com colunas 'Data', 'Energia_MPPT_kWh', 'DPY_kWh'
            inversor: Nome do inversor
            titulo: Título do gráfico
        """
        if dados.empty:
            return self._criar_grafico_vazio(titulo or f"Geração Diária - {inversor}")

        titulo = titulo or f"Evolução Diária da Geração - {inversor}"
        datas = [str(d) for d in dados['Data'].tolist()]

        grafico = Line(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height=self.altura))
        grafico.add_xaxis(datas)

        if 'DPY_kWh' in dados.columns:
            grafico.add_yaxis(
                "Daily Power Yields",
                [round(v, 2) if pd.notna(v) else 0 for v in dados['DPY_kWh']],
                is_smooth=True, symbol="circle", symbol_size=10,
                linestyle_opts=opts.LineStyleOpts(width=3, color="#5470c6"),
                itemstyle_opts=opts.ItemStyleOpts(color="#5470c6"),
                label_opts=opts.LabelOpts(is_show=False),
                areastyle_opts=opts.AreaStyleOpts(opacity=0.2, color="#5470c6")
            )

        if 'Energia_MPPT_kWh' in dados.columns:
            grafico.add_yaxis(
                "∫ MPPT I×V dt",
                [round(v, 2) if pd.notna(v) else 0 for v in dados['Energia_MPPT_kWh']],
                is_smooth=True, symbol="diamond", symbol_size=10,
                linestyle_opts=opts.LineStyleOpts(width=3, color="#91cc75"),
                itemstyle_opts=opts.ItemStyleOpts(color="#91cc75"),
                label_opts=opts.LabelOpts(is_show=False)
            )

        if 'Energia_DC_kWh' in dados.columns:
            grafico.add_yaxis(
                "∫ Total DC Power dt",
                [round(v, 2) if pd.notna(v) else 0 for v in dados['Energia_DC_kWh']],
                is_smooth=True, symbol="triangle", symbol_size=10,
                linestyle_opts=opts.LineStyleOpts(width=3, color="#fac858"),
                itemstyle_opts=opts.ItemStyleOpts(color="#fac858"),
                label_opts=opts.LabelOpts(is_show=False)
            )

        grafico.set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, subtitle="Comparação dos métodos de cálculo ao longo do tempo", pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", formatter="{b}<br/>{a}: {c} kWh"),
            legend_opts=opts.LegendOpts(pos_top="40px", orient="horizontal"),
            xaxis_opts=opts.AxisOpts(name="Data", axislabel_opts=opts.LabelOpts(rotate=45)),
            yaxis_opts=opts.AxisOpts(name="Energia (kWh)", splitline_opts=opts.SplitLineOpts(is_show=True)),
            datazoom_opts=[opts.DataZoomOpts(type_="inside"), opts.DataZoomOpts(type_="slider")]
        )
        return grafico

    def criar_grafico_comparacao_inversores(self, dados: List[Dict], titulo: str = "Comparação de Geração entre Inversores"):
        """
        Cria gráfico de barras comparando a geração total entre inversores.

        Args:
            dados: Lista de dicionários com {inversor, energia_kwh, dpy_kwh, diff_percent}
            titulo: Título do gráfico
        """
        if not dados:
            return self._criar_grafico_vazio(titulo)

        inversores = [d['inversor'] for d in dados]
        energia = [round(d.get('energia_kwh', 0) or 0, 2) for d in dados]
        dpy = [round(d.get('dpy_kwh', 0) or 0, 2) for d in dados]

        grafico = Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height=self.altura))
        grafico.add_xaxis(inversores)
        grafico.add_yaxis(
            "Energia Calculada (MPPT)", energia,
            itemstyle_opts=opts.ItemStyleOpts(color="#91cc75"),
            label_opts=opts.LabelOpts(is_show=True, position="top", formatter="{c}"),
            gap="10%"
        )
        grafico.add_yaxis(
            "Daily Power Yields", dpy,
            itemstyle_opts=opts.ItemStyleOpts(color="#5470c6"),
            label_opts=opts.LabelOpts(is_show=True, position="top", formatter="{c}"),
            gap="10%"
        )
        grafico.set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, subtitle="Total no período selecionado (kWh)", pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
            legend_opts=opts.LegendOpts(pos_top="40px", orient="horizontal"),
            xaxis_opts=opts.AxisOpts(name="Inversor", axislabel_opts=opts.LabelOpts(rotate=30)),
            yaxis_opts=opts.AxisOpts(name="Energia (kWh)", splitline_opts=opts.SplitLineOpts(is_show=True))
        )
        return grafico

    def criar_grafico_diferenca_percentual(self, dados: List[Dict], titulo: str = "Diferença Percentual: Calculado vs DPY"):
        """
        Cria gráfico de barras com a diferença percentual por inversor.

        Args:
            dados: Lista de dicionários com {inversor, diff_mppt, diff_dc}
            titulo: Título do gráfico
        """
        if not dados:
            return self._criar_grafico_vazio(titulo)

        inversores = [d['inversor'] for d in dados]
        diff_mppt = [round(d.get('diff_mppt', 0) or 0, 2) for d in dados]
        diff_dc = [round(d.get('diff_dc', 0) or 0, 2) for d in dados]

        grafico = Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height=self.altura))
        grafico.add_xaxis(inversores)

        if any(v != 0 for v in diff_mppt):
            grafico.add_yaxis(
                "MPPT I×V vs DPY", diff_mppt,
                itemstyle_opts=opts.ItemStyleOpts(color="#91cc75"),
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter="{c}%")
            )

        if any(v != 0 for v in diff_dc):
            grafico.add_yaxis(
                "Total DC vs DPY", diff_dc,
                itemstyle_opts=opts.ItemStyleOpts(color="#fac858"),
                label_opts=opts.LabelOpts(is_show=True, position="top", formatter="{c}%")
            )

        grafico.set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, subtitle="Valores positivos = calculado maior que DPY", pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow", formatter="{b}<br/>{a}: {c}%"),
            legend_opts=opts.LegendOpts(pos_top="40px", orient="horizontal"),
            xaxis_opts=opts.AxisOpts(name="Inversor", axislabel_opts=opts.LabelOpts(rotate=30)),
            yaxis_opts=opts.AxisOpts(name="Diferença (%)", splitline_opts=opts.SplitLineOpts(is_show=True))
        )
        return grafico

    def criar_grafico_evolucao_diaria_todos_inversores(self, dados: Dict[str, pd.DataFrame], coluna_valor: str = 'Energia_MPPT_kWh', titulo: str = "Evolução Diária - Todos os Inversores"):
        """
        Cria gráfico de linha com evolução diária de todos os inversores.

        Args:
            dados: Dicionário {inversor: DataFrame com 'Data' e coluna_valor}
            coluna_valor: Nome da coluna com os valores
            titulo: Título do gráfico
        """
        if not dados:
            return self._criar_grafico_vazio(titulo)

        todas_datas = set()
        for df in dados.values():
            if not df.empty and 'Data' in df.columns:
                todas_datas.update([str(d) for d in df['Data'].tolist()])

        datas_ordenadas = sorted(list(todas_datas))
        if not datas_ordenadas:
            return self._criar_grafico_vazio(titulo)

        grafico = Line(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width=self.largura, height=self.altura))
        grafico.add_xaxis(datas_ordenadas)

        for i, (inversor, df) in enumerate(dados.items()):
            if df.empty or coluna_valor not in df.columns:
                continue
            mapa_valores = dict(zip([str(d) for d in df['Data'].tolist()], df[coluna_valor].tolist()))
            valores = [round(mapa_valores.get(d, 0), 2) for d in datas_ordenadas]
            cor = self.CORES[i % len(self.CORES)]
            grafico.add_yaxis(
                inversor, valores,
                is_smooth=True, symbol="circle", symbol_size=8,
                linestyle_opts=opts.LineStyleOpts(width=2, color=cor),
                itemstyle_opts=opts.ItemStyleOpts(color=cor),
                label_opts=opts.LabelOpts(is_show=False)
            )

        grafico.set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, subtitle="Energia calculada por MPPT I×V (kWh)", pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis"),
            legend_opts=opts.LegendOpts(pos_top="40px", orient="horizontal", type_="scroll"),
            xaxis_opts=opts.AxisOpts(name="Data", axislabel_opts=opts.LabelOpts(rotate=45)),
            yaxis_opts=opts.AxisOpts(name="Energia (kWh)", splitline_opts=opts.SplitLineOpts(is_show=True)),
            datazoom_opts=[opts.DataZoomOpts(type_="inside"), opts.DataZoomOpts(type_="slider")]
        )
        return grafico
