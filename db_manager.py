import psycopg2
import psycopg2.extras
import sqlite3
import os
import re
import pandas as pd
from datetime import date, datetime
from config import DB_CONFIG, SQLITE_MYSOFT_PATH, SQLITE_CIC_PATH, DEFAULT_RULES

def limpar_cpf(cpf_str):
    if not cpf_str:
        return ""
    return re.sub(r'\D', '', str(cpf_str))

def limpar_texto(txt):
    if not txt:
        return ""
    txt_str = str(txt).strip()
    txt_str = re.sub(r'^[\s,.-/\\;]+|[\s,.-/\\;]+$', '', txt_str)
    return txt_str.strip()

def inferir_sexo(nome, sexo_raw):
    s = str(sexo_raw or '').strip().upper()
    if s in ['M', 'F']:
        return s
    primeiro_nome = str(nome or '').strip().split()[0].upper() if nome else ''
    nomes_fem = [
        'MARIA', 'ANA', 'FRANCISCA', 'ANTONIA', 'RAIMUNDA', 'BENEDITA', 'TERESA', 'TEREZA', 
        'JULIA', 'LUCIA', 'ROSILENE', 'JOANA', 'CLEIDE', 'LUZIA', 'BEATRIZ', 'DACIANE', 
        'DACIELMA', 'DACILENE', 'DAISA', 'DALCIRENE', 'DALLETY', 'DALVELICE', 'DALVINA', 
        'DAMIANA', 'DANIA', 'FABIANA', 'FAUSTINA', 'FIRMINA', 'FLAVIA', 'FRANCIANE', 
        'FRANCIDALVA', 'FRANCIELE', 'FRANCILEIDE', 'FRANCILENE', 'FRANCILINA', 'FRANCINEIDE', 
        'GENILDE', 'GEOVANA', 'GEUSILENE', 'JACIANE', 'JACIARA', 'JACIELMA', 'JACIENE',
        'JACILEIDE', 'JACILENE', 'JACINTA', 'JACIRA', 'JACIRENE', 'JESSICA', 'JOELMA',
        'JOSIANE', 'JOSILENE', 'JULIANA', 'JURACI', 'JURANEIDE'
    ]
    nomes_masc = [
        'JOSE', 'JOAO', 'ANTONIO', 'FRANCISCO', 'RAIMUNDO', 'MANOEL', 'CARLOS', 'PAULO', 
        'PEDRO', 'LUCAS', 'MARCOS', 'LUIS', 'LUIZ', 'SEBASTIAO', 'ABDON', 'ABIMAEL', 
        'ACACIO', 'ADAILTON', 'ADALBERTO', 'ADALTO', 'ADEILDO', 'ADEMAR', 'ADEMIR', 
        'ADERBAL', 'DANIEL', 'DALMIR', 'FELIPE', 'BENEDITO', 'BELINAEL', 'JACENILDO',
        'JACIEL', 'JACKSON', 'JACOB', 'JADISON', 'JADSON', 'JAILSON', 'JARBAS', 'JARDEL',
        'JEAN', 'JEFERSON', 'JEFFERSON', 'JOEL', 'JOELSON', 'JORGE', 'JULIO', 'JURANDIR'
    ]
    if primeiro_nome in nomes_fem: return 'F'
    if primeiro_nome in nomes_masc: return 'M'
    if primeiro_nome.endswith('A') and not primeiro_nome.endswith('MA') and primeiro_nome not in ['LUCA', 'JEHOVA']: return 'F'
    if primeiro_nome.endswith(('O', 'OR', 'SON', 'EL', 'DO', 'TO')): return 'M'
    return '-'

def padronizar_localidade_avancada(cidade, bairro_raw, endereco_raw, ref_raw):
    """
    Unifica bairros, ruas e povoados com títulos parecidos dentro da mesma cidade.
    Remove pontuação indevida, acentos variantes e padroniza a grafia oficial.
    """
    cid = str(cidade or '').strip().upper()
    b = str(bairro_raw or '').strip().upper()
    e = str(endereco_raw or '').strip()
    r = str(ref_raw or '').strip()
    
    # Limpeza de pontuação inicial e final
    b = re.sub(r'^[\s,.-/\\;]+|[\s,.-/\\;]+$', '', b)
    e = re.sub(r'^[\s,.-/\\;]+|[\s,.-/\\;]+$', '', e)
    r = re.sub(r'^[\s,.-/\\;]+|[\s,.-/\\;]+$', '', r)
    
    if e in [',', '.', '-', ';', '']: e = ''
    if r in [',', '.', '-', ';', '']: r = ''
    
    # 1. Padronização de Bairros (Específica por cidade)
    if 'VIANA' in cid:
        mapa_bairros_viana = {
            'CARECAS': 'CARECA',
            'MULTIRAO': 'MUTIRÃO',
            'MUTIRAO': 'MUTIRÃO',
            'SUBSTACAO': 'SUBESTAÇÃO',
            'SUBESTACAO': 'SUBESTAÇÃO',
            'BARRERINHA': 'BARREIRINHA',
            'PICARREIRA': 'PIÇARREIRA',
            'PI€ARREIRA': 'PIÇARREIRA',
            'FATIMA': 'BAIRRO DE FÁTIMA',
            'DE FATIMA': 'BAIRRO DE FÁTIMA',
            'COND.ELZE': 'CONDOMÍNIO ELZE',
            'COND. ELZE': 'CONDOMÍNIO ELZE',
            'CONDOMINIO ELZE': 'CONDOMÍNIO ELZE',
            'SANTA EULALIA': 'SANTA EULÁLIA',
            'STA EULALIA': 'SANTA EULÁLIA',
            'CIDADE DOS LAGOS': 'CIDADE DOS LAGOS',
            'JARDIM CIDADE DOS LAGOS': 'CIDADE DOS LAGOS',
            'JARDIM CIDADE LAGOS': 'CIDADE DOS LAGOS',
            'J.CIDADE DOS LAGOS': 'CIDADE DOS LAGOS',
            'VILAZIZI': 'VILA ZIZI',
            'RES.FREI SERAFIM': 'FREI SERAFIM',
            'FREI SERAFIM': 'FREI SERAFIM',
            'RESIDENCIAL SACOA': 'RESIDENCIAL SACOA',
            'COLHEIREIRA': 'COLHEREIRA',
            'Z.RURAL': 'ZONA RURAL',
            'Z. RURAL': 'ZONA RURAL',
            'Z RURAL': 'ZONA RURAL',
            'ZOAN RURAL': 'ZONA RURAL',
            'ZONA RRUAL': 'ZONA RURAL',
            'ZRURAL': 'ZONA RURAL'
        }
        if b in mapa_bairros_viana:
            b = mapa_bairros_viana[b]
            
    # 2. Padronização de Prefixos de Povoado
    e = re.sub(r'^(POV[:.]?\s*|POVOADO[:.]?\s*|ALDEIA\s*)', 'POV. ', e, flags=re.IGNORECASE)
    
    # 3. Unificação de Povoados Conhecidos (Regra válida apenas para a cidade correta)
    if 'VIANA' in cid:
        povoados_viana = [
            ('SANTA MARIA DOS TEJUS', r'(SANTA\s+MARIA\s+DOS\s+TEJUS|STA\s+MARIA\s+DOS\s+TEJUS|TEJUS)'),
            ('SÃO PEDRO', r'(S[AÃ]O\s+PEDRO)'),
            ('BACURIZEIRO', r'(BACURIZEIRO|BAUCRIZEIRO)'),
            ('SACAITAUA', r'(SACAITAUA)'),
            ('SANTEIRO', r'(SANTEIRO)'),
            ('ITAQUARITIUA', r'(ITAQUARITIUA|TAQUARITIUA|ITAQUARITIVA)'),
            ('SÃO FELIPE', r'(S[AÃ]O\s+FELIPE)'),
            ('MELHORA', r'(MELHORA)'),
            ('ESTRADA DE RAFAEL', r'(ESTRADA\s+DE\s+RAFAEL|ESTRADAD\s+DE\s+RAFAEL)'),
            ('RICOA', r'(RICOA)'),
            ('CARU', r'(CARU|CARUZINHO)'),
            ('PREQUEU', r'(PREQUEU|PREQEU)'),
            ('IPIRANGA', r'(IPIRANGA)'),
            ('LARANJAL', r'(LARANJAL)'),
            ('SANTA BÁRBARA', r'(SANTA\s+B[AÁ]RBARA|STA\s+B[AÁ]RBARA)'),
            ('SANTA TEREZA', r'(SANTA\s+TERE[SZ]A|STA\s+TERE[SZ]A)'),
            ('SÃO CRISTÓVÃO', r'(S[AÃ]O\s+CRIST[OÓ]V[AÃ]O)'),
            ('SÃO RAIMUNDO', r'(S[AÃ]O\s+RAIMUNDO)'),
            ('CAMBUTE', r'(CAMBUTE)'),
            ('MUCAMBO', r'(MUCAMBO)'),
            ('COLÔNIA', r'(COL[OÔ]NIA)'),
            ('IBACA', r'(IBACA|IBACAZINHO)'),
            ('GARRAFA', r'(GARRAFA)'),
            ('ROLAS', r'(ROLAS)'),
            ('MASSANGANA', r'(MASSANGANA)'),
            ('SANTA CRUZ', r'(SANTA\s+CRUZ|STA\s+CRUZ)'),
            ('JABAROCA', r'(JABAROCA)'),
            ('BAHIAS', r'(BAHIAS|BAIAS|OS\s+BAIAS|CAPOEIRA\s+DOS\s+BAHIAS)'),
            ('FLEXEIRA', r'(FLEXEIRA|FLEIXEIRA)'),
            ('BOM JESUS', r'(BOM\s+JESUS)'),
            ('SANTA ROSA', r'(SANTA\s+ROSA|STA\s+ROSA)'),
            ('PROGRESSO', r'(PROGRESSO|PROGRESSINHO)'),
            ('CONTENDA', r'(CONTENDA)'),
            ('PORTO VELHO', r'(PORTO\s+VELHO)'),
            ('TARUMÃ', r'(TARUM[AÃ]|TARUMAN)'),
            ('TABARELZINHO', r'(TABARELZINHO|TABAREUZINHO)'),
            ('SIMAÚMA', r'(SIMA[UÚ]MA|SUMA[UÚ]MA)'),
            ('LIMOAL', r'(LIMOAL|LIMOEIRO)'),
            ('ITAPARICA', r'(ITAPARICA)'),
            ('ITANS', r'(ITANS)')
        ]
        
        texto_analise = f'{e} {r}'.upper()
        povoado_detectado = None
        for nome_oficial, padrao in povoados_viana:
            if re.search(padrao, texto_analise):
                povoado_detectado = nome_oficial
                break
                
        if povoado_detectado:
            b = 'ZONA RURAL'
            if not e or any(k in e.upper() for k in ['POV', 'POVOADO', 'ALDEIA', povoado_detectado.upper(), 'ZONA RURAL']):
                e = f'POV. {povoado_detectado}'
                
        if not b or b in ['NÃO INFORMADO', 'NAO INFORMADO', 'CIDADE', '']:
            bairros_urbanos_viana = [
                ('CENTRO', r'(CENTRO|15\s+DE\s+NOVEMBRO|XV\s+DE\s+NOVEMBRO|CELSO\s+MAGALH[AÃ]ES|CORONEL\s+CAMPELO|CEL\.?\s*CAMPELO|CASTRO\s+MAIA|RIO\s+BRANCO|GODOFREDO\s+VIANA)'),
                ('CITEL', r'(CITEL|PEDRO\s+[AÁ]LVARES\s+CABRAL|ANT[OÔ]NIO\s+DA\s+ROCHA\s+BARROS|ETELVINO\s+GOMES|SANTINHA\s+NEVES)'),
                ('BARREIRINHA', r'(BARREIRINHA|BARRERINHA|EG[IÍ]DIO\s+ROCHA|LEONEL\s+CARVALHO|ANT[OÔ]NIO\s+SERAFIM)'),
                ('VINAGRE', r'(VINAGRE|VASCO\s+DA\s+GAMA|MAIOB[AÃ]O|PALMEIR[AÃ]O)'),
                ('DEMOCRATA', r'(DEMOCRATA|ALTEREDO\s+NOGUEIRA)'),
                ('MUTIRÃO', r'(MUTIR[AÃ]O|MULTIR[AÃ]O|DA\s+ATA|DA\s+GOIABA|DO\s+CAJ[AÁ]|DA\s+BANANA|DO\s+BURITI|DA\s+JACA|NINA\s+MUNIZ)'),
                ('CARECA', r'(CARECA|CARECAS|VENEZA|DO\s+EST[AÁ]DIO|BOM\s+FUTURO)'),
                ('MATRIZ', r'(MATRIZ|DAS\s+FLORES|JO[AÃ]O\s+DE\s+PARMA|RAMPA\s+DO\s+COM[EÉ]RCIO)'),
                ('VILA ZIZI', r'(VILA\s+ZIZI|VILAZIZI|LINA\s+COSTA|CASSIO\s+FONSECA)'),
                ('CAMPO NOVO', r'(CAMPO\s+NOVO|DO\s+AEROPORTO|DAS\s+GAIVOTAS)'),
                ('SUBESTAÇÃO', r'(SUBESTA[CÇ][AÃ]O|SUBSTA[CÇ][AÃ]O|PORTO\s+ALEGRE|DOS\s+AMORES)'),
                ('NAZARÉ', r'(NAZAR[EÉ]|S[AÃ]O\s+BENEDITO|DOM\s+PEDRO)'),
                ('PIÇARREIRA', r'(PI[CÇ]ARREIRA|AM[EÉ]RICA\s+DO\s+SUL|DO\s+OURO|DIAMANTE)'),
                ('FREI SERAFIM', r'(FREI\s+SERAFIM)'),
                ('CIDADE DOS LAGOS', r'(CIDADE\s+DOS\s+LAGOS)'),
                ('CAMINHO GRANDE', r'(CAMINHO\s+GRANDE)'),
                ('SANTA EULÁLIA', r'(SANTA\s+EUL[AÁ]LIA)')
            ]
            for nome_b, reg in bairros_urbanos_viana:
                if re.search(reg, texto_analise):
                    b = nome_b
                    break
                    
    # Padronização de prefixos de ruas e avenidas
    e = re.sub(r'^(RUA|R\.)\s*', 'RUA ', e, flags=re.IGNORECASE)
    e = re.sub(r'^(AVENIDA|AV\.|AV)\s*', 'AV. ', e, flags=re.IGNORECASE)
    e = re.sub(r'^(1ª\s*TRAV|1\s*TRAV|1ªTRAV|1\*TRAV)\.?\s*', '1ª TRAV. ', e, flags=re.IGNORECASE)
    e = re.sub(r'^(2ª\s*TRAV|2\s*TRAV|2ªTRAV|2\*TRAV)\.?\s*', '2ª TRAV. ', e, flags=re.IGNORECASE)
    e = re.sub(r'^(3ª\s*TRAV|3\s*TRAV|3ªTRAV|3\*TRAV)\.?\s*', '3ª TRAV. ', e, flags=re.IGNORECASE)
    
    if not b:
        b = 'CENTRO' if 'VIANA' in cid else 'NÃO INFORMADO'
        
    return b, e, r

def calcular_idade_correta(dtnasc, hoje):
    if not dtnasc:
        return None
    try:
        ano = dtnasc.year
        if ano > hoje.year:
            ano -= 100
        idade = hoje.year - ano - ((hoje.month, hoje.day) < (dtnasc.month, dtnasc.day))
        if 10 <= idade <= 105:
            return idade
    except Exception:
        pass
    return None

def testar_conexoes():
    res = {"icompany": False, "mysoft": False, "cic": False, "erro_icompany": "", "erro_mysoft": "", "erro_cic": ""}
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        cur.execute("SELECT 1;")
        res["icompany"] = True
        conn.close()
    except Exception as e:
        res["erro_icompany"] = str(e)
        
    try:
        if os.path.exists(SQLITE_MYSOFT_PATH):
            conn = sqlite3.connect(SQLITE_MYSOFT_PATH)
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM clientes;")
            cnt = cur.fetchone()[0]
            res["mysoft"] = (cnt > 0)
            conn.close()
        else:
            res["erro_mysoft"] = "Arquivo mysoft_historico.db não encontrado."
    except Exception as e:
        res["erro_mysoft"] = str(e)

    try:
        if os.path.exists(SQLITE_CIC_PATH):
            conn = sqlite3.connect(SQLITE_CIC_PATH)
            cur = conn.cursor()
            cur.execute("SELECT count(*) FROM clientes;")
            cnt = cur.fetchone()[0]
            res["cic"] = (cnt > 0)
            conn.close()
        else:
            res["erro_cic"] = "Arquivo cic_historico.db não encontrado."
    except Exception as e:
        res["erro_cic"] = str(e)
        
    return res

def obter_cidades_e_bairros(filial=None):
    cidades = []
    totais_por_cidade = {}
    bairros = []
    
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        
        if filial and filial != "TODAS":
            cur.execute("""
                SELECT trim(c_cidade), count(*) 
                FROM a_client 
                WHERE c_fil = %s AND c_cidade IS NOT NULL AND trim(c_cidade) != ''
                GROUP BY trim(c_cidade)
                ORDER BY count(*) DESC;
            """, (filial,))
        else:
            cur.execute("""
                SELECT trim(c_cidade), count(*) 
                FROM a_client 
                WHERE c_cidade IS NOT NULL AND trim(c_cidade) != ''
                GROUP BY trim(c_cidade)
                ORDER BY count(*) DESC;
            """)
        for cid, cnt in cur.fetchall():
            cidades.append(cid)
            totais_por_cidade[cid] = cnt
            
        if filial and filial != "TODAS":
            cur.execute("""
                SELECT trim(c_bairro), count(*) 
                FROM a_client 
                WHERE c_fil = %s AND c_bairro IS NOT NULL AND trim(c_bairro) != ''
                GROUP BY trim(c_bairro)
                ORDER BY count(*) DESC
                LIMIT 50;
            """, (filial,))
        else:
            cur.execute("""
                SELECT trim(c_bairro), count(*) 
                FROM a_client 
                WHERE c_bairro IS NOT NULL AND trim(c_bairro) != ''
                GROUP BY trim(c_bairro)
                ORDER BY count(*) DESC
                LIMIT 50;
            """)
        bairros = [r[0] for r in cur.fetchall()]
        
        conn.close()
    except Exception as e:
        print(f"Erro ao obter cidades e bairros: {e}")
        
    return cidades, totais_por_cidade, bairros

def buscar_candidatos_banco(filial=None, cidade=None, bairro=None, limit=None):
    clientes = []
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        
        conds = ["c.c_cliente IS NOT NULL", "trim(c.c_cliente) != ''"]
        params = []
        
        if filial and filial != "TODAS":
            conds.append("c.c_fil = %s")
            params.append(filial)
            
        if cidade and cidade != "TODAS AS CIDADES":
            conds.append("c.c_cidade = %s")
            params.append(cidade)
            
        if bairro and bairro != "TODOS OS BAIRROS / POVOADOS":
            conds.append("c.c_bairro = %s")
            params.append(bairro)
            
        where_clause = " WHERE " + " AND ".join(conds)
        limit_clause = f" LIMIT {int(limit)}" if limit else ""
        
        sql = f"""
            SELECT 
                c.c_codigo, 
                trim(c.c_cliente) as nome, 
                trim(coalesce(c.c_cpf, c.c_cgccpf, '')) as cpf,
                trim(coalesce(c.c_bairro, c2.c_bairro, '')) as bairro, 
                trim(coalesce(c.c_cidade, '')) as cidade, 
                trim(coalesce(c.c_endereco, c2.c_endereco, '')) as endereco, 
                trim(coalesce(c.c_compl, '')) as complemento, 
                trim(coalesce(c.c_ref, '')) as referencia,
                trim(coalesce(c.c_apelido, '')) as apelido,
                trim(coalesce(c.c_fone, c2.c_celular, '')) as fone,
                c2.c_dtnasc, 
                trim(coalesce(c2.c_sexo, '')) as sexo, 
                trim(coalesce(c2.c_celular, '')) as celular
            FROM a_client c
            LEFT JOIN a_clien2 c2 ON c2.c_codcli = c.c_codigo
            {where_clause}
            ORDER BY c.c_cliente ASC
            {limit_clause};
        """
        cur.execute(sql, tuple(params))
        for r in cur.fetchall():
            cidade_val = r[4] or (cidade if cidade and cidade != 'TODAS AS CIDADES' else 'VIANA')
            bairro_inf, end_inf, ref_inf = padronizar_localidade_avancada(cidade_val, r[3], r[5], r[7])
            sexo_final = inferir_sexo(r[1], r[11])
            
            clientes.append({
                "codigo": r[0],
                "nome": r[1],
                "cpf": limpar_cpf(r[2]),
                "bairro": bairro_inf,
                "cidade": cidade_val,
                "endereco": end_inf,
                "complemento": r[6],
                "referencia": ref_inf,
                "apelido": r[8],
                "fone": r[9] or r[12],
                "dtnasc": r[10],
                "sexo": sexo_final,
                "celular": r[12]
            })
            
        conn.close()
    except Exception as e:
        print(f"Erro ao buscar candidatos no banco: {e}")
        
    return clientes

def buscar_candidatos_arquivo(caminho_arquivo):
    candidatos = []
    try:
        if caminho_arquivo.lower().endswith(('.xlsx', '.xls')):
            df = pd.read_excel(caminho_arquivo)
        else:
            try:
                df = pd.read_csv(caminho_arquivo, encoding='utf-8')
            except Exception:
                df = pd.read_csv(caminho_arquivo, encoding='latin1')
                
        df.columns = [str(c).strip().upper() for c in df.columns]
        
        col_nome = next((c for c in df.columns if 'NOME' in c or 'CLIENTE' in c), None)
        col_cpf = next((c for c in df.columns if 'CPF' in c or 'CGC' in c), None)
        col_bairro = next((c for c in df.columns if 'BAIRRO' in c), None)
        col_cidade = next((c for c in df.columns if 'CIDADE' in c), None)
        col_end = next((c for c in df.columns if 'END' in c or 'RUA' in c), None)
        col_apelido = next((c for c in df.columns if 'APELIDO' in c), None)
        col_ref = next((c for c in df.columns if 'REF' in c or 'PONTO' in c), None)
        col_sexo = next((c for c in df.columns if 'SEXO' in c), None)
        col_contato = next((c for c in df.columns if 'FONE' in c or 'TEL' in c or 'CONTATO' in c or 'CEL' in c), None)
        
        conn = psycopg2.connect(**DB_CONFIG)
        cur = conn.cursor()
        
        for _, row in df.iterrows():
            nome_raw = str(row[col_nome]).strip() if col_nome and pd.notna(row[col_nome]) else ""
            cpf_raw = limpar_cpf(row[col_cpf]) if col_cpf and pd.notna(row[col_cpf]) else ""
            
            if not nome_raw and not cpf_raw:
                continue
                
            cliente_icomp = None
            if cpf_raw:
                cur.execute("""
                    SELECT c.c_codigo, c.c_cliente, c.c_cpf, c.c_bairro, c.c_cidade, c.c_endereco, 
                           c.c_compl, c.c_ref, c.c_apelido, c.c_fone, c2.c_dtnasc, c2.c_sexo, c2.c_celular
                    FROM a_client c
                    LEFT JOIN a_clien2 c2 ON c2.c_codcli = c.c_codigo
                    WHERE regexp_replace(c.c_cpf, '[^0-9]', '', 'g') = %s
                    ORDER BY CASE WHEN trim(coalesce(c.c_bairro, '')) != '' THEN 0 ELSE 1 END, c.c_codigo DESC LIMIT 1;
                """, (cpf_raw,))
                cliente_icomp = cur.fetchone()
                
            if not cliente_icomp and nome_raw:
                cur.execute("""
                    SELECT c.c_codigo, c.c_cliente, c.c_cpf, c.c_bairro, c.c_cidade, c.c_endereco, 
                           c.c_compl, c.c_ref, c.c_apelido, c.c_fone, c2.c_dtnasc, c2.c_sexo, c2.c_celular
                    FROM a_client c
                    LEFT JOIN a_clien2 c2 ON c2.c_codcli = c.c_codigo
                    WHERE c.c_cliente = %s OR c.c_cliente ILIKE %s
                    ORDER BY CASE WHEN trim(coalesce(c.c_bairro, '')) != '' THEN 0 ELSE 1 END, c.c_codigo DESC LIMIT 1;
                """, (nome_raw, nome_raw + '%'))
                cliente_icomp = cur.fetchone()
                
            bairro_arq = str(row[col_bairro]).strip() if col_bairro and pd.notna(row[col_bairro]) else ""
            cid_arq = str(row[col_cidade]).strip() if col_cidade and pd.notna(row[col_cidade]) else "VIANA"
            end_arq = str(row[col_end]).strip() if col_end and pd.notna(row[col_end]) else ""
            ref_arq = str(row[col_ref]).strip() if col_ref and pd.notna(row[col_ref]) else ""
            apel_arq = str(row[col_apelido]).strip() if col_apelido and pd.notna(row[col_apelido]) else ""
            sexo_arq = str(row[col_sexo]).strip() if col_sexo and pd.notna(row[col_sexo]) else ""
            fone_arq = str(row[col_contato]).strip() if col_contato and pd.notna(row[col_contato]) else ""
            
            if cliente_icomp:
                b_raw = cliente_icomp[3] or bairro_arq
                e_raw = cliente_icomp[5] or end_arq
                r_raw = cliente_icomp[7] or ref_arq
                cid_raw = cliente_icomp[4] or cid_arq
                
                b_final, e_final, r_final = padronizar_localidade_avancada(cid_raw, b_raw, e_raw, r_raw)
                sexo_final = inferir_sexo(cliente_icomp[1], cliente_icomp[11] or sexo_arq)
                
                candidatos.append({
                    "codigo": cliente_icomp[0],
                    "nome": cliente_icomp[1],
                    "cpf": limpar_cpf(cliente_icomp[2]) or cpf_raw,
                    "bairro": b_final,
                    "cidade": cid_raw,
                    "endereco": e_final,
                    "complemento": cliente_icomp[6] or "",
                    "referencia": r_final,
                    "apelido": cliente_icomp[8] or apel_arq,
                    "fone": cliente_icomp[9] or cliente_icomp[12] or fone_arq,
                    "dtnasc": cliente_icomp[10],
                    "sexo": sexo_final,
                    "celular": cliente_icomp[12] or ""
                })
            else:
                b_final, e_final, r_final = padronizar_localidade_avancada(cid_arq, bairro_arq, end_arq, ref_arq)
                sexo_final = inferir_sexo(nome_raw, sexo_arq)
                
                candidatos.append({
                    "codigo": "",
                    "nome": nome_raw,
                    "cpf": cpf_raw,
                    "bairro": b_final,
                    "cidade": cid_arq,
                    "endereco": e_final,
                    "complemento": "",
                    "referencia": r_final,
                    "apelido": apel_arq,
                    "fone": fone_arq,
                    "dtnasc": None,
                    "sexo": sexo_final,
                    "celular": ""
                })
                
        conn.close()
    except Exception as e:
        print(f"Erro ao importar arquivo: {e}")
        
    return candidatos

def consultar_mysoft(nome, cpf, codigo_icomp=""):
    res = {
        "encontrado": False,
        "codigo_mysoft": "",
        "dtnasc": None,
        "qtd_compras": 0,
        "total_compras": 0.0,
        "qtd_duplicatas": 0,
        "total_pago": 0.0,
        "media_atraso": 0.0,
        "qtd_atrasos_graves": 0
    }
    
    if not os.path.exists(SQLITE_MYSOFT_PATH):
        return res
        
    try:
        conn = sqlite3.connect(SQLITE_MYSOFT_PATH)
        cur = conn.cursor()
        
        row_cli = None
        cpf_clean = limpar_cpf(cpf)
        
        if cpf_clean:
            cur.execute("SELECT codigo, nome, dtnasc FROM clientes WHERE cpf = ? LIMIT 1;", (cpf_clean,))
            row_cli = cur.fetchone()
            
        if not row_cli and codigo_icomp:
            cod_strip = codigo_icomp.lstrip('0')
            if cod_strip:
                cur.execute("SELECT codigo, nome, dtnasc FROM clientes WHERE codigo LIKE ? LIMIT 1;", ('%' + cod_strip,))
                row_cli = cur.fetchone()
                
        if not row_cli and nome:
            cur.execute("SELECT codigo, nome, dtnasc FROM clientes WHERE nome = ? OR nome LIKE ? LIMIT 1;", (nome.strip(), nome.strip() + '%'))
            row_cli = cur.fetchone()
            
        if row_cli:
            cod_my, nome_my, dtnasc_my = row_cli
            res["encontrado"] = True
            res["codigo_mysoft"] = cod_my
            res["dtnasc"] = dtnasc_my
            
            cur.execute("SELECT count(*), coalesce(sum(valor), 0) FROM pedidos WHERE codcli = ?;", (cod_my,))
            r_ped = cur.fetchone()
            res["qtd_compras"] = r_ped[0] or 0
            res["total_compras"] = float(r_ped[1] or 0.0)
            
            cur.execute("""
                SELECT 
                    count(*),
                    coalesce(sum(valor), 0),
                    coalesce(avg(julianday(pagamento) - julianday(vencimento)), 0),
                    count(CASE WHEN julianday(pagamento) - julianday(vencimento) > 30 THEN 1 END)
                FROM duplicatas 
                WHERE codcli = ? AND pagamento IS NOT NULL AND trim(pagamento) != '' AND vencimento IS NOT NULL;
            """, (cod_my,))
            r_dup = cur.fetchone()
            res["qtd_duplicatas"] = r_dup[0] or 0
            res["total_pago"] = float(r_dup[1] or 0.0)
            res["media_atraso"] = float(r_dup[2] or 0.0)
            res["qtd_atrasos_graves"] = r_dup[3] or 0
            
        conn.close()
    except Exception as e:
        print(f"Erro ao consultar MySoft para {nome}: {e}")
        
    return res

def consultar_cic(nome, cpf, codigo_icomp=""):
    res = {
        "encontrado": False,
        "codigo_cic": "",
        "dtnasc": None,
        "qtd_compras": 0,
        "total_compras": 0.0,
        "qtd_duplicatas": 0,
        "total_pago": 0.0,
        "media_atraso": 0.0,
        "qtd_atrasos_graves": 0
    }
    
    if not os.path.exists(SQLITE_CIC_PATH):
        return res
        
    try:
        conn = sqlite3.connect(SQLITE_CIC_PATH)
        cur = conn.cursor()
        
        row_cli = None
        cpf_clean = limpar_cpf(cpf)
        
        if cpf_clean:
            cur.execute("SELECT id_global, nome, dtnasc, loja, codigo FROM clientes WHERE cpf = ? LIMIT 1;", (cpf_clean,))
            row_cli = cur.fetchone()
            
        if not row_cli and codigo_icomp:
            cod_strip = codigo_icomp.lstrip('0')
            if cod_strip:
                cur.execute("SELECT id_global, nome, dtnasc, loja, codigo FROM clientes WHERE codigo LIKE ? LIMIT 1;", ('%' + cod_strip,))
                row_cli = cur.fetchone()
                
        if not row_cli and nome:
            cur.execute("SELECT id_global, nome, dtnasc, loja, codigo FROM clientes WHERE nome = ? OR nome LIKE ? LIMIT 1;", (nome.strip(), nome.strip() + '%'))
            row_cli = cur.fetchone()
            
        if row_cli:
            id_glo, nome_cic, dtnasc_cic, loja_cic, cod_local = row_cli
            res["encontrado"] = True
            res["codigo_cic"] = id_glo
            res["dtnasc"] = dtnasc_cic
            
            if cpf_clean:
                cur.execute("SELECT count(*), coalesce(sum(valor), 0) FROM pedidos WHERE cpf = ?;", (cpf_clean,))
            else:
                cur.execute("SELECT count(*), coalesce(sum(valor), 0) FROM pedidos WHERE loja = ? AND codcli = ?;", (loja_cic, cod_local))
            r_ped = cur.fetchone()
            res["qtd_compras"] = r_ped[0] or 0
            res["total_compras"] = float(r_ped[1] or 0.0)
            
            if cpf_clean:
                cur.execute("""
                    SELECT 
                        count(*),
                        coalesce(sum(valor), 0),
                        coalesce(avg(julianday(pagamento) - julianday(vencimento)), 0),
                        count(CASE WHEN julianday(pagamento) - julianday(vencimento) > 30 THEN 1 END)
                    FROM duplicatas 
                    WHERE cpf = ? AND pagamento IS NOT NULL AND trim(pagamento) != '' AND vencimento IS NOT NULL;
                """, (cpf_clean,))
            else:
                cur.execute("""
                    SELECT 
                        count(*),
                        coalesce(sum(valor), 0),
                        coalesce(avg(julianday(pagamento) - julianday(vencimento)), 0),
                        count(CASE WHEN julianday(pagamento) - julianday(vencimento) > 30 THEN 1 END)
                    FROM duplicatas 
                    WHERE loja = ? AND codcli = ? AND pagamento IS NOT NULL AND trim(pagamento) != '' AND vencimento IS NOT NULL;
                """, (loja_cic, cod_local))
            r_dup = cur.fetchone()
            res["qtd_duplicatas"] = r_dup[0] or 0
            res["total_pago"] = float(r_dup[1] or 0.0)
            res["media_atraso"] = float(r_dup[2] or 0.0)
            res["qtd_atrasos_graves"] = r_dup[3] or 0
            
        conn.close()
    except Exception as e:
        print(f"Erro ao consultar CIC para {nome}: {e}")
        
    return res

def consultar_historico_legado(nome, cpf, codigo_icomp=""):
    res_my = consultar_mysoft(nome, cpf, codigo_icomp)
    res_cic = consultar_cic(nome, cpf, codigo_icomp)
    
    fontes = []
    if res_my["encontrado"]: fontes.append("MySoft")
    if res_cic["encontrado"]: fontes.append("CIC")
    
    encontrado = res_my["encontrado"] or res_cic["encontrado"]
    dtnasc = res_my["dtnasc"] or res_cic["dtnasc"]
    
    qtd_compras = res_my["qtd_compras"] + res_cic["qtd_compras"]
    total_compras = res_my["total_compras"] + res_cic["total_compras"]
    qtd_duplicatas = res_my["qtd_duplicatas"] + res_cic["qtd_duplicatas"]
    total_pago = res_my["total_pago"] + res_cic["total_pago"]
    
    media_atraso = 0.0
    qtd_atrasos_graves = res_my["qtd_atrasos_graves"] + res_cic["qtd_atrasos_graves"]
    if qtd_duplicatas > 0:
        soma_dias = (res_my["media_atraso"] * res_my["qtd_duplicatas"]) + (res_cic["media_atraso"] * res_cic["qtd_duplicatas"])
        media_atraso = soma_dias / qtd_duplicatas
        
    return {
        "encontrado": encontrado,
        "fonte": "+".join(fontes) if fontes else "NÃO",
        "dtnasc": dtnasc,
        "qtd_compras": qtd_compras,
        "total_compras": total_compras,
        "qtd_duplicatas": qtd_duplicatas,
        "total_pago": total_pago,
        "media_atraso": media_atraso,
        "qtd_atrasos_graves": qtd_atrasos_graves
    }

def analisar_lote_clientes(candidatos, regras=None, callback_progresso=None, checar_cancelamento=None):
    if regras is None:
        regras = DEFAULT_RULES.copy()
        
    max_idade = regras.get("MAX_IDADE", 75)
    carencia_dias = regras.get("CARENCIA_DIAS_DEBITO", 5)
    min_compras = regras.get("MIN_COMPRAS", 2)
    max_media_atraso = regras.get("MAX_MEDIA_ATRASO", 20.0)
    max_taxa_atraso_grave = regras.get("MAX_TAXA_ATRASO_GRAVE", 35.0)
    
    hoje = date.today()
    total_total = len(candidatos)
    
    aprovados = []
    reprovados = []
    
    conn_pg = psycopg2.connect(**DB_CONFIG)
    cur_pg = conn_pg.cursor()
    
    chunk_size = 100
    for idx_start in range(0, total_total, chunk_size):
        if checar_cancelamento and checar_cancelamento():
            break
            
        chunk = candidatos[idx_start:idx_start + chunk_size]
        codigos_chunk = [c["codigo"] for c in chunk if c["codigo"]]
        
        # 1. Títulos Vencidos
        vencidos_map = {}
        if codigos_chunk:
            cur_pg.execute("""
                SELECT c_codcf, count(*), sum(c_saldo), max(%s - c_dtvenc)
                FROM a_contas
                WHERE c_tipo = 'R' AND c_sit = '  ' AND c_saldo > 0 AND c_dtvenc < %s - %s::integer
                  AND c_codcf = ANY(%s)
                GROUP BY c_codcf;
            """, (hoje, hoje, carencia_dias, codigos_chunk))
            for r in cur_pg.fetchall():
                vencidos_map[r[0]] = {
                    "qtd": r[1],
                    "total": float(r[2] or 0.0),
                    "max_dias": r[3] or 0
                }
                
        # 2. Vendas
        vendas_map = {}
        if codigos_chunk:
            cur_pg.execute("""
                SELECT codcli, count(*), sum(vlmerca)
                FROM vs_vendas
                WHERE codcli = ANY(%s)
                GROUP BY codcli;
            """, (codigos_chunk,))
            for r in cur_pg.fetchall():
                vendas_map[r[0]] = {
                    "qtd": r[1],
                    "total": float(r[2] or 0.0)
                }

        # 2.1 Devoluções de Vendas
        devolucoes_map = {}
        if codigos_chunk:
            cur_pg.execute("""
                SELECT codcli, count(*), sum(vlmerca)
                FROM vs_devolucao_vendas
                WHERE codcli = ANY(%s)
                GROUP BY codcli;
            """, (codigos_chunk,))
            for r in cur_pg.fetchall():
                devolucoes_map[r[0]] = {
                    "qtd": r[1],
                    "total": float(r[2] or 0.0)
                }
                
        # 3. Pagamentos Baixados
        pagos_map = {}
        if codigos_chunk:
            cur_pg.execute("""
                SELECT 
                    ac.c_codcf,
                    count(*) as total_pagos,
                    sum(hp.c_valor) as total_valor,
                    avg(hp.c_data - ac.c_dtvenc) as media_atraso,
                    max(hp.c_data - ac.c_dtvenc) as max_atraso,
                    count(CASE WHEN hp.c_data - ac.c_dtvenc > 30 THEN 1 END) as atrasos_graves,
                    count(CASE WHEN hp.c_data <= ac.c_dtvenc THEN 1 END) as em_dia
                FROM a_contas ac
                JOIN a_hpcont hp ON hp.c_chave = ac.c_chave
                WHERE ac.c_tipo = 'R' AND ac.c_sit = 'BX'
                  AND ac.c_codcf = ANY(%s)
                GROUP BY ac.c_codcf;
            """, (codigos_chunk,))
            for r in cur_pg.fetchall():
                pagos_map[r[0]] = {
                    "qtd": r[1],
                    "total": float(r[2] or 0.0),
                    "media_atraso": float(r[3] or 0.0),
                    "max_atraso": r[4] or 0,
                    "atrasos_graves": r[5] or 0,
                    "em_dia": r[6] or 0
                }
                
        # 4. Cancelamentos
        cancel_map = {}
        if codigos_chunk:
            cur_pg.execute("""
                SELECT codcli, count(*)
                FROM vs_vendas_canceladas
                WHERE codcli = ANY(%s)
                GROUP BY codcli;
            """, (codigos_chunk,))
            for r in cur_pg.fetchall():
                cancel_map[r[0]] = r[1]
                
        for cli in chunk:
            cod = cli["codigo"]
            nome = cli["nome"]
            cpf = cli["cpf"]
            dtnasc = cli["dtnasc"]
            
            idade = calcular_idade_correta(dtnasc, hoje)
                
            inf_venc = vencidos_map.get(cod, {"qtd": 0, "total": 0.0, "max_dias": 0})
            inf_ven = vendas_map.get(cod, {"qtd": 0, "total": 0.0})
            inf_dev = devolucoes_map.get(cod, {"qtd": 0, "total": 0.0})
            inf_pag = pagos_map.get(cod, {"qtd": 0, "total": 0.0, "media_atraso": 0.0, "max_atraso": 0, "atrasos_graves": 0, "em_dia": 0})
            qtd_canc = cancel_map.get(cod, 0)
            
            qtd_vendas = inf_ven["qtd"]
            total_vendas = inf_ven["total"]
            qtd_devol = inf_dev["qtd"]
            total_devol = inf_dev["total"]
            
            # Compras líquidas/efetivas mantidas no iCompany (descontando as devoluções)
            qtd_compras_icomp_efetivas = max(0, qtd_vendas - qtd_devol)
            valor_compras_icomp_efetivo = max(0.0, total_vendas - total_devol)
            
            inf_legado = {"encontrado": False, "fonte": "NÃO", "qtd_compras": 0, "total_compras": 0.0, "qtd_duplicatas": 0, "media_atraso": 0.0, "qtd_atrasos_graves": 0}
            if qtd_compras_icomp_efetivas < min_compras or not idade:
                inf_legado = consultar_historico_legado(nome, cpf, cod)
                if not idade and inf_legado.get("dtnasc"):
                    try:
                        str_dtnasc = str(inf_legado["dtnasc"])[:10]
                        ano_my = int(str_dtnasc[:4])
                        if ano_my > hoje.year:
                            ano_my -= 100
                        calc_id = hoje.year - ano_my
                        if 10 <= calc_id <= 105:
                            idade = calc_id
                    except Exception:
                        pass
                        
            total_compras = qtd_compras_icomp_efetivas + inf_legado["qtd_compras"]
            valor_total_compras = valor_compras_icomp_efetivo + inf_legado["total_compras"]
            total_titulos_pagos = inf_pag["qtd"] + inf_legado["qtd_duplicatas"]
            
            if total_titulos_pagos > 0:
                soma_atraso_dias = (inf_pag["media_atraso"] * inf_pag["qtd"]) + (inf_legado["media_atraso"] * inf_legado["qtd_duplicatas"])
                media_geral_atraso = soma_atraso_dias / total_titulos_pagos
                atrasos_graves_total = inf_pag["atrasos_graves"] + inf_legado["qtd_atrasos_graves"]
                taxa_atraso_grave = (atrasos_graves_total / total_titulos_pagos) * 100.0
            else:
                media_geral_atraso = 0.0
                taxa_atraso_grave = 0.0
                
            motivos_reprovacao = []
            
            # A) Idade Máxima
            if idade and idade > max_idade:
                motivos_reprovacao.append(f"Idade avançada: {idade} anos (limite {max_idade} anos)")
                
            # B) Inadimplência Atual
            if inf_venc["qtd"] > 0:
                motivos_reprovacao.append(f"Possui débito vencido: R$ {inf_venc['total']:.2f} ({inf_venc['qtd']} título(s), atraso de {inf_venc['max_dias']} dias)")
                
            # C) Volume Mínimo de Compras e Tratamento de Devoluções
            if qtd_devol > 0:
                # O cliente possui mercadoria devolvida
                if total_compras < min_compras:
                    motivos_reprovacao.append(
                        f"Histórico insuficiente com devolução: apenas {total_compras} compra(s) efetiva(s) mantida(s) ({qtd_devol} devolução)"
                    )
                elif qtd_devol >= qtd_compras_icomp_efetivas:
                    # Devoluções representam 50% ou mais das compras realizadas
                    motivos_reprovacao.append(
                        f"Alto impacto de devolução: {qtd_devol} devolução(ões) em {qtd_vendas} compra(s) realizada(s)"
                    )
                elif total_titulos_pagos < 3:
                    # Teve devolução e não tem histórico sólido de pagamentos confirmados para compensar
                    motivos_reprovacao.append(
                        f"Teve devolução e poucos pagamentos confirmados ({total_titulos_pagos} título(s) pago(s))"
                    )
            else:
                # Sem devolução: regra padrão de compras mínimas
                if total_compras < min_compras:
                    motivos_reprovacao.append(f"Pouco histórico de compras ({total_compras} compra(s), mínimo {min_compras})")
                
            # D) Histórico Excessivo de Atrasos
            if total_titulos_pagos >= 3:
                if media_geral_atraso > max_media_atraso:
                    motivos_reprovacao.append(f"Histórico com média alta de atraso: {media_geral_atraso:.1f} dias (limite {max_media_atraso:.0f} dias)")
                elif taxa_atraso_grave > max_taxa_atraso_grave:
                    motivos_reprovacao.append(f"Frequência alta de atrasos graves: {taxa_atraso_grave:.1f}% das parcelas com >30d de atraso")
                    
            # E) Cancelamentos Excessivos
            if qtd_canc > 2 and qtd_canc >= qtd_vendas:
                motivos_reprovacao.append(f"Alto índice de cancelamentos de compras ({qtd_canc} canceladas)")
                
            item_resultado = {
                "codigo": cod,
                "nome": nome,
                "sexo": cli["sexo"],
                "apelido": cli["apelido"],
                "endereco": cli["endereco"],
                "complemento": cli["complemento"],
                "bairro": cli["bairro"],
                "cidade": cli["cidade"],
                "referencia": cli["referencia"],
                "fone": cli["fone"] or cli["celular"],
                "cpf": cpf,
                "idade": idade if idade else "-",
                "total_compras": total_compras,
                "valor_total_compras": valor_total_compras,
                "devolucoes": qtd_devol,
                "valor_devolucoes": total_devol,
                "titulos_pagos": total_titulos_pagos,
                "media_atraso_dias": round(media_geral_atraso, 1),
                "taxa_atraso_grave": round(taxa_atraso_grave, 1),
                "debito_vencido": inf_venc["total"],
                "respaldo_mysoft": f"SIM ({inf_legado['fonte']})" if inf_legado["encontrado"] else "NÃO",
                "motivos": "; ".join(motivos_reprovacao) if motivos_reprovacao else "APROVADO",
                "status": "APROVADO" if not motivos_reprovacao else "REPROVADO"
            }
            
            if not motivos_reprovacao:
                aprovados.append(item_resultado)
            else:
                reprovados.append(item_resultado)
                
        processados = min(idx_start + chunk_size, total_total)
        if callback_progresso:
            callback_progresso(processados, total_total, len(aprovados), len(reprovados))
            
    conn_pg.close()
    
    resumo = {
        "total_analisado": total_total,
        "aprovados": len(aprovados),
        "reprovados": len(reprovados),
        "percentual_aprovacao": round((len(aprovados) / total_total * 100.0) if total_total > 0 else 0, 1),
        "com_respaldo_mysoft": sum(1 for a in aprovados if a["respaldo_mysoft"] != "NÃO")
    }
    
    return aprovados, reprovados, resumo
