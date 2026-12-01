import os
import sys

def resource_path(relative_path):
    """ Retorna o caminho absoluto para recursos, funcionando em dev e com PyInstaller """
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

# --- Configurações do Banco PostgreSQL (iCompany / LN) ---
DB_CONFIG = {
    "host": "192.168.94.2",
    "port": 5432,
    "user": "icomp",
    "password": "icompdbpw",
    "dbname": "ln",
    "connect_timeout": 5
}

# --- Caminhos dos Bancos SQLite Locais Legados (MySoft e CIC) ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_MYSOFT_DIR = os.path.join(BASE_DIR, "DATA_MYSOFT")
SQLITE_MYSOFT_PATH = os.path.join(DATA_MYSOFT_DIR, "mysoft_historico.db")

DATA_CIC_DIR = os.path.join(BASE_DIR, "DATA_CIC")
SQLITE_CIC_PATH = os.path.join(DATA_CIC_DIR, "cic_historico.db")

# --- Regras Padrão de Análise de Campanha ---
DEFAULT_RULES = {
    "MAX_IDADE": 75,              # Clientes com mais de 75 anos não entram
    "CARENCIA_DIAS_DEBITO": 5,    # Tolerância de 5 dias após vencimento para considerar inadimplente
    "MIN_COMPRAS": 2,             # Mínimo de compras somando iCompany + MySoft
    "MAX_MEDIA_ATRASO": 20.0,     # Média máxima tolerada de atraso em dias
    "MAX_TAXA_ATRASO_GRAVE": 35.0 # Porcentagem máxima de parcelas com mais de 30 dias de atraso
}

# --- Mapeamento das Filiais Principais ---
FILIAIS_MAP = [
    {"codigo": "TODAS", "nome": "TODAS AS FILIAIS"},
    {"codigo": "00", "nome": "00 - VIANA (MATRIZ)"},
    {"codigo": "03", "nome": "03 - PENALVA"},
    {"codigo": "04", "nome": "04 - BARRA DO SOL"},
    {"codigo": "05", "nome": "05 - VITÓRIA DO MEARIM"},
    {"codigo": "06", "nome": "06 - PEDRO DO ROSÁRIO"},
    {"codigo": "07", "nome": "07 - MATINHA"},
    {"codigo": "08", "nome": "08 - OLINDA NOVA DO MARANHÃO"},
    {"codigo": "09", "nome": "09 - ARARI"},
    {"codigo": "10", "nome": "10 - SÃO BENTO"},
    {"codigo": "11", "nome": "11 - MONÇÃO"},
    {"codigo": "12", "nome": "12 - BEQUIMÃO"}
]

