# Analise de Usinas Solares

Aplicacao Streamlit para analise de dados de telemedidas de usinas solares fotovoltaicas.

## Descricao

Esta aplicacao permite:
- Carregar e analisar dados de telemedidas (CSV)
- Selecionar inversores e PVs (strings) para analise
- Calcular energia gerada por PV usando P = V x I
- Comparar energia calculada com Daily Power Yields
- Visualizar percentual de perdas/diferencas

## Estrutura do Projeto

```
analise_solar/
├── app.py                    # Aplicacao principal Streamlit
├── requirements.txt          # Dependencias
├── README.md                 # Este arquivo
└── modulos/
    ├── __init__.py           # Inicializacao do pacote
    ├── carregamento_dados.py # Modulo de leitura e processamento do CSV
    ├── calculos_energia.py   # Modulo de calculos de energia
    └── visualizacoes.py      # Modulo de graficos (pyecharts)
```

## Dados de Entrada

O arquivo CSV deve seguir a estrutura:

```
Data Inicio;01/10/2025 00:00:00
Data Final;15/10/2025 00:00:28
Usina;Bambui - Sul;Bambui - Sul;...
Skid;Skid 1;Skid 1;...
Equipamento;Inversor 01;Inversor 01;...;Inversor 02;...
Data;Daily power yields;PV01 current;PV01 voltage;PV02 current;...
01/10/2025 00:30:00;-;0,00;0,00;...
```

- Separador: `;` (ponto e virgula)
- Decimais: `,` (virgula - formato brasileiro)
- Intervalo de medicao: 30 minutos

## Como Executar

### 1. Instalar dependencias

```bash
cd analise_solar
pip install -r requirements.txt
```

### 2. Executar a aplicacao

```bash
streamlit run app.py --server.port 8501
```

### 3. Acessar no navegador

Abra: `http://localhost:8501`

## Formulas Utilizadas

### Potencia Instantanea
```
P (W) = V (V) x I (A)
```

### Energia por Periodo
```
E (Wh) = Sum (P x dt)
E (kWh) = E (Wh) / 1000
```

Onde dt = 0.5 horas (intervalo de 30 minutos)

### Percentual de Perda
```
Perda (%) = ((Daily Power Yields - Energia Calculada) / Daily Power Yields) x 100
```

## Interface

### Barra Lateral
- **Periodo**: Seletor de data inicio e fim
- **Inversores**: Multiselect para escolher inversores
- **PVs**: Multiselect dinamico para cada inversor selecionado

### Area Principal
1. **Metricas de Resumo**: Cards com totais do periodo
2. **Energia por PV**: Grafico de barras com energia por string
3. **Comparativo**: Energia calculada vs Daily Power Yields
4. **Tabela Detalhada**: Dados expandiveis por inversor

## Modulos

### carregamento_dados.py
- Leitura do CSV com cabecalho multi-nivel
- Identificacao automatica de inversores e PVs
- Conversao de dados numericos
- Filtros por periodo

### calculos_energia.py
- Calculo de potencia instantanea
- Calculo de energia por periodo
- Agregacao por dia
- Calculo de percentual de perda

### visualizacoes.py
- Graficos interativos com pyecharts
- Renderizacao HTML no Streamlit
- Customizacao de cores e estilos

## Requisitos do Sistema

- Python 3.8+
- Navegador web moderno
- ~500MB de RAM disponivel

## Notas

- Os dados de Daily Power Yields sao valores acumulados durante o dia
- Usa-se o valor maximo de cada dia para comparacao
- Valores ausentes (-) sao tratados como zero
- Decimais no formato brasileiro (virgula) sao convertidos automaticamente

## Troubleshooting

### Erro "Arquivo nao encontrado"
- Verifique se o CSV esta na pasta `modulos/`
- Ou use o uploader de arquivos na interface

### Graficos nao aparecem
- Certifique-se de que pyecharts esta instalado corretamente
- Verifique se ha inversores e PVs selecionados

### Performance lenta
- A aplicacao usa cache para os dados
- Reinicie para limpar o cache se necessario

---

Sistema de Analise de Usinas Solares
