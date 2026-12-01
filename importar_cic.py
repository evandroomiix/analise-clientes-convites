import os
import struct
import sqlite3
import time
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_CIC_DIR = os.path.join(BASE_DIR, "DATA_CIC")
os.makedirs(DATA_CIC_DIR, exist_ok=True)
SQLITE_CIC_PATH = os.path.join(DATA_CIC_DIR, "cic_historico.db")

CIC_MC4D_PATH = r"D:\Lojas Nordestina\SISTEMAS E PROGRAMAS\CIC\MC4D"
LOJAS = ["JACAR", "MATIN", "OLIMN", "PENAL", "SBENT", "VIANA", "VITOR"]

def limpar_cpf(s):
    if not s:
        return ""
    cpf = re.sub(r'\D', '', str(s))
    if len(cpf) == 11 and not (cpf == cpf[0] * 11):
        return cpf
    return ""

def fmt_date(d_str):
    if not d_str or len(d_str) < 8 or d_str.startswith('0000'):
        return ""
    d = d_str.strip()
    if len(d) == 8 and d.isdigit():
        ano = int(d[:4])
        mes = int(d[4:6])
        dia = int(d[6:8])
        if 1900 <= ano <= 2100 and 1 <= mes <= 12 and 1 <= dia <= 31:
            return f"{ano:04d}-{mes:02d}-{dia:02d}"
    return ""

def to_float(val):
    try:
        return float(val.strip())
    except Exception:
        return 0.0

def iter_dbf_rows(path):
    if not os.path.exists(path):
        return
    with open(path, 'rb') as f:
        header = f.read(32)
        num_records, header_len, record_len = struct.unpack('<IHH', header[4:12])
        num_fields = (header_len - 33) // 32
        fields = []
        for _ in range(num_fields):
            fld = f.read(32)
            name = fld[:11].split(b'\x00')[0].decode('latin1', errors='ignore').strip()
            f_type = chr(fld[11])
            f_len = fld[16]
            fields.append((name, f_type, f_len))
        f.seek(header_len)
        for _ in range(num_records):
            rec = f.read(record_len)
            if not rec or rec[0:1] == b'*':
                continue  # deleted
            row = {}
            offset = 1
            for name, f_type, f_len in fields:
                val = rec[offset:offset+f_len].decode('latin1', errors='ignore').strip()
                row[name] = val
                offset += f_len
            yield row

def construir_banco_cic():
    print(f"Iniciando construção do banco SQLite CIC: {SQLITE_CIC_PATH}")
    t_inicio = time.time()
    
    if os.path.exists(SQLITE_CIC_PATH):
        try:
            os.remove(SQLITE_CIC_PATH)
        except Exception:
            pass

    conn = sqlite3.connect(SQLITE_CIC_PATH)
    cur = conn.cursor()
    
    cur.execute("PRAGMA synchronous = OFF;")
    cur.execute("PRAGMA journal_mode = MEMORY;")
    
    cur.execute("""
        CREATE TABLE clientes (
            id_global TEXT PRIMARY KEY,
            loja TEXT,
            codigo TEXT,
            nome TEXT,
            cpf TEXT,
            dtnasc TEXT,
            endereco TEXT,
            bairro TEXT,
            cidade TEXT
        );
    """)
    
    cur.execute("""
        CREATE TABLE pedidos (
            loja TEXT,
            codcli TEXT,
            cpf TEXT,
            emissao TEXT,
            valor REAL
        );
    """)
    
    cur.execute("""
        CREATE TABLE duplicatas (
            loja TEXT,
            codcli TEXT,
            cpf TEXT,
            emissao TEXT,
            vencimento TEXT,
            pagamento TEXT,
            valor REAL
        );
    """)
    
    total_clientes = 0
    total_pedidos = 0
    total_duplicatas = 0
    
    for loja in LOJAS:
        dir_loja = os.path.join(CIC_MC4D_PATH, loja)
        if not os.path.isdir(dir_loja):
            print(f"Diretório não encontrado: {dir_loja}")
            continue
            
        print(f"\n--- Processando Loja: {loja} ---")
        t_loja = time.time()
        
        # 1. CLIENTES
        cli_map_cpf = {}
        arq_cli = os.path.join(dir_loja, "A_CLIENT.DBF")
        batch_cli = []
        if os.path.exists(arq_cli):
            for r in iter_dbf_rows(arq_cli):
                cod = r.get("C_CODIGO", "").strip()
                nome = r.get("C_CLIENTE", "").strip()
                cpf = limpar_cpf(r.get("C_CPF", ""))
                dtnasc = fmt_date(r.get("C_DTNASC", ""))
                end = r.get("C_ENDERECO", "").strip()
                bairro = r.get("C_BAIRRO", "").strip()
                cid = r.get("C_CIDADE", "").strip()
                
                if not cod and not nome:
                    continue
                    
                id_global = f"{loja}_{cod}"
                if cpf:
                    cli_map_cpf[cod.lstrip('0')] = cpf
                    cli_map_cpf[cod] = cpf
                    
                batch_cli.append((id_global, loja, cod, nome, cpf, dtnasc, end, bairro, cid))
                if len(batch_cli) >= 5000:
                    cur.executemany("INSERT OR REPLACE INTO clientes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", batch_cli)
                    batch_cli = []
            if batch_cli:
                cur.executemany("INSERT OR REPLACE INTO clientes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", batch_cli)
                
            total_clientes += len(cli_map_cpf)
            print(f"Clientes importados em {loja}: {len(cli_map_cpf)}")
            
        # 2. PEDIDOS
        arq_ped = os.path.join(dir_loja, "A_PEDID1.DBF")
        batch_ped = []
        count_ped = 0
        if os.path.exists(arq_ped):
            for r in iter_dbf_rows(arq_ped):
                codcli = r.get("C_CODCF", "").strip()
                emissao = fmt_date(r.get("C_EMISSAO", ""))
                vl_str = r.get("C_VLNOTA", "") or r.get("C_VLMERCA", "")
                vl = to_float(vl_str)
                cpf = cli_map_cpf.get(codcli, cli_map_cpf.get(codcli.lstrip('0'), ""))
                
                batch_ped.append((loja, codcli, cpf, emissao, vl))
                count_ped += 1
                if len(batch_ped) >= 5000:
                    cur.executemany("INSERT INTO pedidos VALUES (?, ?, ?, ?, ?)", batch_ped)
                    batch_ped = []
            if batch_ped:
                cur.executemany("INSERT INTO pedidos VALUES (?, ?, ?, ?, ?)", batch_ped)
            total_pedidos += count_ped
            print(f"Pedidos importados em {loja}: {count_ped}")

        # 3. DUPLICATAS
        arq_dup = os.path.join(dir_loja, "A_RECDPL.DBF")
        batch_dup = []
        count_dup = 0
        if os.path.exists(arq_dup):
            for r in iter_dbf_rows(arq_dup):
                codcli = r.get("CODIGO", "").strip()
                cpf = limpar_cpf(r.get("CPF", "")) or cli_map_cpf.get(codcli, cli_map_cpf.get(codcli.lstrip('0'), ""))
                emissao = fmt_date(r.get("EMISSAO", ""))
                venc = fmt_date(r.get("VENCIMENTO", ""))
                pag = fmt_date(r.get("PAGAMENTO", ""))
                vl = to_float(r.get("VALOR", ""))
                
                batch_dup.append((loja, codcli, cpf, emissao, venc, pag, vl))
                count_dup += 1
                if len(batch_dup) >= 5000:
                    cur.executemany("INSERT INTO duplicatas VALUES (?, ?, ?, ?, ?, ?, ?)", batch_dup)
                    batch_dup = []
            if batch_dup:
                cur.executemany("INSERT INTO duplicatas VALUES (?, ?, ?, ?, ?, ?, ?)", batch_dup)
            total_duplicatas += count_dup
            print(f"Duplicatas importadas em {loja}: {count_dup}")
            
        conn.commit()
        print(f"Tempo da loja {loja}: {time.time() - t_loja:.1f}s")
        
    print("\nCriando índices otimizados...")
    cur.execute("CREATE INDEX idx_cli_cpf ON clientes (cpf);")
    cur.execute("CREATE INDEX idx_cli_nome ON clientes (nome);")
    cur.execute("CREATE INDEX idx_cli_cod ON clientes (codigo);")
    cur.execute("CREATE INDEX idx_ped_cpf ON pedidos (cpf);")
    cur.execute("CREATE INDEX idx_ped_cod ON pedidos (codcli);")
    cur.execute("CREATE INDEX idx_dup_cpf ON duplicatas (cpf);")
    cur.execute("CREATE INDEX idx_dup_cod ON duplicatas (codcli);")
    
    conn.commit()
    conn.close()
    
    t_total = time.time() - t_inicio
    print(f"\n==========================================")
    print(f"BANCO CIC CONCLUÍDO COM SUCESSO!")
    print(f"Total Clientes: {total_clientes:,}")
    print(f"Total Pedidos: {total_pedidos:,}")
    print(f"Total Duplicatas: {total_duplicatas:,}")
    print(f"Tempo total: {t_total:.1f}s")
    print(f"Arquivo gerado: {SQLITE_CIC_PATH}")
    print(f"==========================================")

if __name__ == "__main__":
    construir_banco_cic()

