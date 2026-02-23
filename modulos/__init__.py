"""
Módulos da aplicação de análise de usinas solares.

Este pacote contém os módulos para:
- carregamento_dados: Leitura e processamento do CSV
- calculos_energia: Cálculos de potência, energia e perdas
- visualizacoes: Gráficos interativos com pyecharts
- validacao_energia: Comparação entre métodos de cálculo de energia
"""

from .carregamento_dados import CarregadorDados
from .calculos_energia import CalculadorEnergia
from .visualizacoes import GeradorGraficos
from .validacao_energia import ValidadorEnergia

__all__ = ['CarregadorDados', 'CalculadorEnergia', 'GeradorGraficos', 'ValidadorEnergia']
