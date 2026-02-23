import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import sys
import os
import tempfile

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from modulos.carregamento_dados import CarregadorDados
from modulos.calculos_energia import CalculadorEnergia
from modulos.visualizacoes import GeradorGraficos
from modulos.validacao_energia import ValidadorEnergia


st.set_page_config(
    page_title="Análise de Usinas Solares",
    page_icon="☀️",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
    <style>
    .main-header {
        font-size: 2.5rem;
        color: #ff6b00;
        text-align: center;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1.2rem;
        color: #999;
        text-align: center;
        margin-bottom: 2rem;
    }
    [data-testid="stMetric"] {
        background-color: #262730;
        padding: 1rem;
        border-radius: 0.5rem;
        border: 1px solid #3d3d3d;
    }
    [data-testid="stMetric"] label {
        color: #fafafa !important;
    }
    [data-testid="stMetric"] [data-testid="stMetricValue"] {
        color: #ffffff !important;
        font-size: 1.8rem !important;
    }
    [data-testid="stMetric"] [data-testid="stMetricDelta"] {
        color: #ff6b6b !important;
    }
    </style>
""", unsafe_allow_html=True)


@st.cache_data
def carregar_dados_cache(caminho_arquivo: str):
    carregador = CarregadorDados(caminho_arquivo)
    dados = carregador.carregar_csv()
    return (
        dados,
        carregador.inversores,
        carregador.pvs_por_inversor,
        carregador.obter_datas_disponiveis(),
        carregador.data_inicio,
        carregador.data_final
    )


def criar_carregador_com_dados(caminho: str, dados: pd.DataFrame, inversores, pvs_por_inversor):
    carregador = CarregadorDados(caminho)
    carregador.dados_brutos = dados
    carregador.inversores = inversores
    carregador.pvs_por_inversor = pvs_por_inversor
    return carregador


def configurar_barra_lateral(inversores, pvs_por_inversor, datas):
    st.sidebar.header("☀️ Filtros de Análise")
    st.sidebar.subheader("📅 Período de Análise")

    if datas:
        data_minima = min(datas)
        data_maxima = max(datas)
        total_dias = (data_maxima - data_minima).days + 1

        opcao_periodo = st.sidebar.radio(
            "Selecione o período",
            options=["1 dia", "7 dias", "14 dias", "Total"],
            index=3,
            key="opcao_periodo",
            horizontal=True
        )

        data_fim = data_maxima

        if opcao_periodo == "1 dia":
            data_inicio = data_maxima
        elif opcao_periodo == "7 dias":
            data_inicio = max(data_minima, data_maxima - timedelta(days=6))
        elif opcao_periodo == "14 dias":
            data_inicio = max(data_minima, data_maxima - timedelta(days=13))
        else:
            data_inicio = data_minima

        dias_efetivos = (data_fim - data_inicio).days + 1
        st.sidebar.caption(
            f"📊 **{data_inicio.strftime('%d/%m/%Y')}** a **{data_fim.strftime('%d/%m/%Y')}** "
            f"({dias_efetivos} dia{'s' if dias_efetivos > 1 else ''} de {total_dias} disponíveis)"
        )
    else:
        data_inicio = datetime.now().date()
        data_fim = datetime.now().date()

    st.sidebar.divider()
    st.sidebar.subheader("🔌 Inversores")

    inversores_selecionados = st.sidebar.multiselect(
        "Selecione os Inversores",
        options=inversores,
        default=inversores[:1] if inversores else [],
        help="Escolha um ou mais inversores para análise"
    )

    st.sidebar.divider()
    st.sidebar.subheader("⚡ Strings/PVs")

    pvs_selecionados = {}

    if inversores_selecionados:
        for inversor in inversores_selecionados:
            pvs_disponiveis = pvs_por_inversor.get(inversor, [])
            opcoes_pv = [f"PV{pv:02d}" for pv in pvs_disponiveis]
            key_multiselect = f"pvs_{inversor}"

            if key_multiselect not in st.session_state:
                st.session_state[key_multiselect] = opcoes_pv[:3] if opcoes_pv else []

            col1, col2 = st.sidebar.columns([3, 1])

            with col1:
                if st.button(f"✅ Todos - {inversor}", key=f"btn_todos_{inversor}", use_container_width=True):
                    st.session_state[key_multiselect] = opcoes_pv
                    st.rerun()

            with col2:
                if st.button("❌", key=f"btn_limpar_{inversor}", help="Limpar seleção"):
                    st.session_state[key_multiselect] = []
                    st.rerun()

            pvs_escolhidos = st.sidebar.multiselect(
                f"PVs de {inversor}",
                options=opcoes_pv,
                key=key_multiselect,
                help=f"Selecione os PVs do {inversor}"
            )

            pvs_selecionados[inversor] = [int(pv.replace("PV", "")) for pv in pvs_escolhidos]
    else:
        st.sidebar.info("Selecione ao menos um inversor para ver os PVs disponíveis")

    st.sidebar.divider()
    st.sidebar.subheader("ℹ️ Informações")
    st.sidebar.markdown(f"""
    **Inversores disponíveis:** {len(inversores)}

    **PVs por inversor:** {max([len(pvs) for pvs in pvs_por_inversor.values()]) if pvs_por_inversor else 0}

    **Período dos dados:**
    {datas[0] if datas else 'N/A'} a
    {datas[-1] if datas else 'N/A'}
    """)

    return data_inicio, data_fim, inversores_selecionados, pvs_selecionados


def exibir_cabecalho():
    st.markdown('<h1 class="main-header">☀️ Análise de Usinas Solares</h1>', unsafe_allow_html=True)
    st.markdown('<p class="sub-header">Dashboard de monitoramento e análise de performance de inversores e strings fotovoltaicas</p>', unsafe_allow_html=True)


def exibir_metricas_resumo(dados_comparativo: dict, inversores_pvs: dict):
    st.subheader("📊 Resumo do Período")

    if not dados_comparativo:
        st.info("Selecione inversores e PVs para ver o resumo")
        return

    energia_total_calc = 0
    dpy_total = 0

    for inversor, df in dados_comparativo.items():
        if not df.empty:
            energia_total_calc += df.get('Energia_Total_kWh', pd.Series([0])).sum()
            dpy_total += df.get('Daily_Power_Yields_kWh', pd.Series([0])).sum()

    perda_media = ((dpy_total - energia_total_calc) / dpy_total * 100) if dpy_total > 0 else 0
    total_pvs = sum(len(pvs) for pvs in inversores_pvs.values())

    col1, col2, col3, col4, col5 = st.columns(5)

    with col1:
        st.metric(label="🔌 Inversores Analisados", value=len(dados_comparativo))
    with col2:
        st.metric(label="⚡ PVs Selecionados", value=total_pvs)
    with col3:
        st.metric(label="📈 Energia Calculada (kWh)", value=f"{energia_total_calc:,.2f}")
    with col4:
        st.metric(
            label="📉 Diferença Média (%)",
            value=f"{perda_media:.2f}%",
            delta=f"{-perda_media:.2f}%" if perda_media != 0 else None,
            delta_color="inverse"
        )
    with col5:
        st.metric(label="DPY (kWh)", value=f"{dpy_total:,.2f} kWh")


def exibir_graficos(carregador, calculador, gerador_graficos, dados_filtrados, inversores_selecionados, pvs_selecionados):
    if not inversores_selecionados or not any(pvs_selecionados.values()):
        st.info("👆 Selecione inversores e PVs na barra lateral para visualizar os gráficos")
        return

    dados_energia_pv = calculador.calcular_energia_por_pv_detalhado(
        carregador, pvs_selecionados, dados_filtrados
    )

    dados_comparativo = {}
    for inversor in inversores_selecionados:
        pvs = pvs_selecionados.get(inversor, [])
        if pvs:
            dados_comparativo[inversor] = calculador.calcular_comparativo_completo(
                carregador, inversor, pvs, dados_filtrados
            )

    exibir_metricas_resumo(dados_comparativo, pvs_selecionados)

    st.divider()
    st.subheader("📊 Energia Gerada por PV")
    st.caption("Total de energia gerada por cada PV no período selecionado")
    gerador_graficos.renderizar_no_streamlit(
        gerador_graficos.criar_grafico_energia_por_pv(dados_energia_pv, titulo="Energia Gerada por PV (kWh)"),
        altura=500
    )

    st.divider()
    st.subheader("📈 Comparativo: Energia Calculada vs Daily Power Yields")
    st.caption("Comparação entre a energia calculada pelos PVs e o valor reportado pelo inversor")
    gerador_graficos.renderizar_no_streamlit(
        gerador_graficos.criar_grafico_comparativo_energia(
            dados_comparativo, titulo="Energia Calculada vs Daily Power Yields"
        ),
        altura=450
    )

    st.divider()
    st.subheader("📋 Dados Detalhados")
    with st.expander("Ver tabela de comparativo por inversor", expanded=False):
        for inversor, df in dados_comparativo.items():
            if not df.empty:
                st.markdown(f"**{inversor}**")
                df_display = df.copy()
                for col in [c for c in df_display.columns if 'kWh' in c]:
                    df_display[col] = df_display[col].round(2)
                if 'Perda_Percentual' in df_display.columns:
                    df_display['Perda_Percentual'] = df_display['Perda_Percentual'].round(2).astype(str) + '%'
                st.dataframe(df_display, use_container_width=True)


def exibir_validacao_energia(dados_filtrados: pd.DataFrame, inversores_selecionados: list, pvs_selecionados: dict):
    st.divider()
    st.subheader("🔬 Validação de Cálculos de Energia por Inversor")
    st.caption("""
    **Fórmulas utilizadas:**
    - **Potência (W)** = Corrente (A) × Tensão (V)
    - **Energia (kWh)** = Σ (Potência × ΔT) / 1000
      - Onde ΔT = 0.5 horas (intervalo entre medições de 30 minutos)

    **Comparações:**
    - **Total DC Power**: Σ (Total DC Power × 0.5) → deve ser ≈ Daily Power Yields
    - **MPPT**: Σ ((MPPT I × V) × 0.5) / 1000 → deve ser ≈ Daily Power Yields
    """)

    validador = ValidadorEnergia(dados_filtrados)
    disponibilidade = validador.obter_disponibilidade()

    with st.expander("📋 Dados Disponíveis para Validação", expanded=True):
        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**Tipos de dados encontrados:**")
            st.write(f"- Total DC Power: {'✅ Disponível' if disponibilidade['Total DC Power'] else '❌ Não encontrado'}")
            st.write(f"- MPPT (current/voltage): {'✅ Disponível' if disponibilidade['MPPT (current/voltage)'] else '❌ Não encontrado'}")
            st.write(f"- Daily Power Yields: {'✅ Disponível' if disponibilidade['Daily Power Yields'] else '❌ Não encontrado'}")
        with col2:
            st.markdown("**Informações das medições:**")
            st.write(f"- Intervalo entre medições: **{disponibilidade['intervalo_medicoes_horas']*60:.0f} minutos**")
            st.write(f"- Inversores disponíveis: **{len(disponibilidade['inversores'])}**")

    if not disponibilidade['Daily Power Yields']:
        st.warning("⚠️ Dados de Daily Power Yields não encontrados. Não é possível fazer a comparação.")
        return

    if not disponibilidade['Total DC Power'] and not disponibilidade['MPPT (current/voltage)']:
        st.warning("⚠️ Nenhum dado de Total DC Power ou MPPT encontrado para comparação.")
        st.info("💡 Este CSV pode conter apenas dados de PV. Para validação de energia, é necessário Total DC Power ou MPPT current/voltage.")
        return

    if not inversores_selecionados:
        st.info("👆 Selecione inversores na barra lateral para ver a validação")
        return

    st.markdown("### 📊 Comparação: MPPT / Total DC Power vs Daily Power Yields")

    for inversor in inversores_selecionados:
        with st.container():
            st.markdown(f"#### 🔌 {inversor}")

            if disponibilidade['MPPT (current/voltage)']:
                comp_mppt = validador.comparar_mppt_vs_dpy(inversor)

                if comp_mppt['mppts']:
                    col1, col2, col3 = st.columns(3)

                    with col1:
                        st.metric(
                            label="📈 Daily Power Yields",
                            value=f"{comp_mppt['daily_power_yields_kwh']:,.2f} kWh" if comp_mppt['daily_power_yields_kwh'] else "N/A"
                        )

                    with col2:
                        st.metric(
                            label="⚡ Energia MPPT (Σ I×V × 0.5h)",
                            value=f"{comp_mppt['energia_total_mppt_kwh']:,.2f} kWh",
                            delta=f"{comp_mppt['diferenca_percentual']:+.2f}%" if comp_mppt['diferenca_percentual'] else None,
                            delta_color="inverse" if comp_mppt['diferenca_percentual'] and abs(comp_mppt['diferenca_percentual']) > 5 else "normal"
                        )
                        if comp_mppt['diferenca_percentual'] and abs(comp_mppt['diferenca_percentual']) > 20:
                            st.info(f"ℹ️ Diferença alta pode indicar que o CSV contém apenas dados de {len(comp_mppt['mppts'])} MPPT(s), enquanto a Geração Diária reporta a energia total de TODOS os MPPTs do inversor.")

                    with col3:
                        st.metric(
                            label="📊 Diferença",
                            value=f"{comp_mppt['diferenca_percentual']:+.2f}%" if comp_mppt['diferenca_percentual'] else "N/A"
                        )

                    with st.expander(f"Ver detalhes por MPPT - {inversor}", expanded=False):
                        mppt_data = [
                            {
                                'MPPT': nome,
                                'Energia (kWh)': info['energia_kwh'],
                                'Coluna Corrente': info['coluna_current'].split('_')[-1],
                                'Coluna Tensão': info['coluna_voltage'].split('_')[-1]
                            }
                            for nome, info in comp_mppt['mppts'].items()
                        ]
                        st.dataframe(pd.DataFrame(mppt_data), use_container_width=True, hide_index=True)

            if disponibilidade['Total DC Power']:
                comp_dc = validador.comparar_total_dc_power_vs_dpy(inversor)

                if comp_dc['energia_total_dc_kwh'] is not None:
                    st.markdown("**Total DC Power:**")
                    col1, col2 = st.columns(2)

                    with col1:
                        st.metric(
                            label="🔋 Energia Total DC (∫ P_dc dt)",
                            value=f"{comp_dc['energia_total_dc_kwh']:,.2f} kWh",
                            delta=f"{comp_dc['diferenca_percentual']:+.2f}%" if comp_dc['diferenca_percentual'] else None,
                            delta_color="inverse" if comp_dc['diferenca_percentual'] and abs(comp_dc['diferenca_percentual']) > 5 else "normal"
                        )
                    with col2:
                        st.metric(
                            label="📊 Diferença vs DPY",
                            value=f"{comp_dc['diferenca_percentual']:+.2f}%" if comp_dc['diferenca_percentual'] else "N/A"
                        )

            st.divider()

    st.divider()
    st.markdown("### Gráficos de Comparação")

    dados_graficos = validador.obter_dados_para_graficos()
    gerador_graficos = GeradorGraficos()

    st.markdown("#### 🔋 Comparação: MPPT vs Total DC Power vs DPY")
    gerador_graficos.renderizar_no_streamlit(
        gerador_graficos.criar_grafico_comparacao_metodos(
            dados_graficos['comparacao_metodos'],
            titulo="Comparação dos Métodos de Cálculo de Energia"
        ),
        altura=450
    )

    st.markdown("#### 📊 Diferença Percentual em Relação ao DPY")
    gerador_graficos.renderizar_no_streamlit(
        gerador_graficos.criar_grafico_diferenca_percentual(
            dados_graficos['diferencas'],
            titulo="Diferença: Calculado vs Daily Power Yields"
        ),
        altura=400
    )

    if dados_graficos['evolucao_diaria']:
        st.markdown("#### 📅 Evolução Diária - Todos os Inversores")
        gerador_graficos.renderizar_no_streamlit(
            gerador_graficos.criar_grafico_evolucao_diaria_todos_inversores(
                dados_graficos['evolucao_diaria'],
                coluna_valor='Energia_MPPT_kWh',
                titulo="Geração Diária por Inversor (MPPT I×V)"
            ),
            altura=450
        )

    st.markdown("#### 🔍 Evolução Diária - Inversor Específico")
    inversor_selecionado = st.selectbox(
        "Selecione um inversor para ver detalhes:",
        options=inversores_selecionados,
        key="inversor_grafico_detalhe"
    )

    if inversor_selecionado and inversor_selecionado in dados_graficos['evolucao_diaria']:
        df_evolucao = dados_graficos['evolucao_diaria'][inversor_selecionado]
        gerador_graficos.renderizar_no_streamlit(
            gerador_graficos.criar_grafico_evolucao_diaria_inversor(
                df_evolucao, inversor_selecionado,
                titulo=f"Evolução Diária - {inversor_selecionado}"
            ),
            altura=450
        )

        with st.expander(f"📋 Dados diários - {inversor_selecionado}", expanded=False):
            df_display = df_evolucao.copy()
            df_display['Data'] = df_display['Data'].astype(str)
            st.dataframe(df_display, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.markdown("### 📋 Relatório Completo - Todos os Inversores")
    df_relatorio = validador.gerar_relatorio_completo()

    if not df_relatorio.empty:
        for col in df_relatorio.columns:
            if '(%)' in col or 'Diff' in col:
                df_relatorio[col] = df_relatorio[col].apply(
                    lambda x: f"{x:+.2f}%" if pd.notna(x) else "-"
                )
            elif '(kWh)' in col or 'kWh' in col.lower():
                df_relatorio[col] = df_relatorio[col].apply(
                    lambda x: f"{x:,.2f}" if pd.notna(x) else "-"
                )

        st.dataframe(df_relatorio, use_container_width=True, hide_index=True)

        csv = df_relatorio.to_csv(index=False, sep=';', decimal=',')
        st.download_button(
            label="📥 Baixar Relatório Completo (CSV)",
            data=csv,
            file_name="validacao_energia_mppt.csv",
            mime="text/csv"
        )


def main():
    exibir_cabecalho()

    diretorio_app = os.path.dirname(os.path.abspath(__file__))
    caminho_padrao = os.path.join(diretorio_app, "modulos", "relatorio_telemedidas (4).csv")

    if not os.path.exists(caminho_padrao):
        st.error(f"❌ Arquivo não encontrado: {caminho_padrao}")
        st.info("Por favor, verifique se o arquivo CSV está no local correto.")

        arquivo_upload = st.file_uploader(
            "Ou faça upload do arquivo CSV",
            type=['csv'],
            help="Selecione o arquivo de telemedidas"
        )

        if arquivo_upload:
            caminho_temp = os.path.join(tempfile.gettempdir(), "relatorio_telemedidas.csv")
            with open(caminho_temp, 'wb') as f:
                f.write(arquivo_upload.getvalue())
            caminho_padrao = caminho_temp
        else:
            return

    try:
        with st.spinner("Carregando dados..."):
            dados_brutos, inversores, pvs_por_inversor, datas, _, _ = carregar_dados_cache(caminho_padrao)

        st.success(f"✅ Dados carregados: {len(dados_brutos)} registros de {len(inversores)} inversores")

    except Exception as e:
        st.error(f"❌ Erro ao carregar dados: {str(e)}")
        st.exception(e)
        return

    data_inicio, data_fim, inversores_selecionados, pvs_selecionados = configurar_barra_lateral(
        inversores, pvs_por_inversor, datas
    )

    carregador = criar_carregador_com_dados(caminho_padrao, dados_brutos, inversores, pvs_por_inversor)
    dados_filtrados = carregador.filtrar_por_periodo(data_inicio, data_fim)

    calculador = CalculadorEnergia()
    gerador_graficos = GeradorGraficos()

    exibir_graficos(carregador, calculador, gerador_graficos, dados_filtrados, inversores_selecionados, pvs_selecionados)
    exibir_validacao_energia(dados_filtrados, inversores_selecionados, pvs_selecionados)

    st.divider()
    st.markdown("""
    <div style="text-align: center; color: #888; padding: 1rem;">
        <small>
            ☀️ Sistema de Análise de Usinas Solares |
            Desenvolvido para monitoramento de performance fotovoltaica
        </small>
    </div>
    """, unsafe_allow_html=True)


if __name__ == "__main__":
    main()
