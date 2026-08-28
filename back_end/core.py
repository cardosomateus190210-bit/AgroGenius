import os
import requests
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime, timedelta
from groq import Groq
from dotenv import load_dotenv

# ── Firebase ─────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

CAMINHO_CHAVE = os.getenv("FIREBASE_CREDENTIALS_PATH", os.path.join(BASE_DIR, "chave.json"))
cred = credentials.Certificate(CAMINHO_CHAVE)

if not firebase_admin._apps:
    firebase_admin.initialize_app(cred)

db = firestore.client()

# ── Chaves ───────────────────────────────────────────────
OPENWEATHER_KEY = os.getenv("OPENWEATHER_KEY")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
client = Groq(api_key=GROQ_API_KEY)


# ── Função pra analisar temperatura, umidade e chuva ─────
def analisar_condicoes_agricolas(temp, umidade, chuva_24h, cultivo):
    cultivo = cultivo.lower()

    culturas = {
        "tomate": {
            "temp_min": 20,
            "temp_max": 30,
            "umidade_min": 60,
            "umidade_max": 80
        },
        "milho": {
            "temp_min": 18,
            "temp_max": 32,
            "umidade_min": 50,
            "umidade_max": 75
        },
        "feijão": {
            "temp_min": 20,
            "temp_max": 30,
            "umidade_min": 50,
            "umidade_max": 75
        },
        "morango": {
            "temp_min": 13,
            "temp_max": 26,
            "umidade_min": 60,
            "umidade_max": 80
        },
        "alface": {
            "temp_min": 15,
            "temp_max": 25,
            "umidade_min": 60,
            "umidade_max": 85
        }
    }

    if cultivo in culturas:
        ideal = culturas[cultivo]
    else:
        ideal = {
            "temp_min": 18,
            "temp_max": 30,
            "umidade_min": 50,
            "umidade_max": 80
        }

    alertas = []

    if temp < ideal["temp_min"]:
        alertas.append("A temperatura está abaixo do ideal para esse cultivo.")
    elif temp > ideal["temp_max"]:
        alertas.append("A temperatura está acima do ideal para esse cultivo.")
    else:
        alertas.append("A temperatura está dentro de uma faixa aceitável para esse cultivo.")

    if umidade < ideal["umidade_min"]:
        alertas.append("A umidade está baixa, podendo aumentar a necessidade de irrigação.")
    elif umidade > ideal["umidade_max"]:
        alertas.append("A umidade está alta, aumentando o risco de fungos e doenças.")
    else:
        alertas.append("A umidade está dentro de uma faixa adequada.")

    if chuva_24h > 10:
        alertas.append("Há previsão de chuva forte, então evite irrigar em excesso.")
    elif chuva_24h > 3:
        alertas.append("Há previsão de chuva moderada, então acompanhe o solo antes de irrigar.")
    else:
        alertas.append("Não há previsão de chuva significativa nas próximas horas.")

    if temp > ideal["temp_max"] and umidade < ideal["umidade_min"]:
        nivel = "Alto risco"
    elif umidade > ideal["umidade_max"] or chuva_24h > 10:
        nivel = "Atenção"
    else:
        nivel = "Condição controlada"

    return {
        "nivel": nivel,
        "alertas": alertas,
        "temp_ideal": f'{ideal["temp_min"]}°C a {ideal["temp_max"]}°C',
        "umidade_ideal": f'{ideal["umidade_min"]}% a {ideal["umidade_max"]}%'
    }


# ── Função principal ─────────────────────────────────────
def gerar_resposta(nome, email, cultivo, cidade, estado, pergunta_usuario=""):

    if not cultivo or cultivo == "não informado":
        cultivo = "não informado"

    if not cidade or cidade == "não informada":
        cidade = "não informada"

    if not estado or estado == "não informado":
        estado = "não informado"

    if cidade == "não informada" or estado == "não informado":
        return "Para usar os dados climáticos reais, preencha cidade e estado no perfil. O cultivo não é obrigatório."
    
    
    # ── Dicionário de estados ──
    estados_sigla = {
        "acre": "AC", "alagoas": "AL", "amapá": "AP", "amazonas": "AM",
        "bahia": "BA", "ceará": "CE", "distrito federal": "DF",
        "espírito santo": "ES", "goiás": "GO", "maranhão": "MA",
        "mato grosso": "MT", "mato grosso do sul": "MS", "minas gerais": "MG",
        "pará": "PA", "paraíba": "PB", "paraná": "PR", "pernambuco": "PE",
        "piauí": "PI", "rio de janeiro": "RJ", "rio grande do norte": "RN",
        "rio grande do sul": "RS", "rondônia": "RO", "roraima": "RR",
        "santa catarina": "SC", "são paulo": "SP", "sergipe": "SE",
        "tocantins": "TO"
    }

    estado_formatado = estado.strip().upper()

    if len(estado_formatado) > 2:
        estado_formatado = estados_sigla.get(estado.strip().lower(), estado_formatado)

    # ── OpenWeather: clima atual ──
    res = requests.get(
        "https://api.openweathermap.org/data/2.5/weather",
        params={
            "q": f"{cidade},{estado_formatado},BR",
            "appid": OPENWEATHER_KEY,
            "units": "metric",
            "lang": "pt_br"
        },
        timeout=10
    )

    if res.status_code != 200:
        res = requests.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={
                "q": f"{cidade},BR",
                "appid": OPENWEATHER_KEY,
                "units": "metric",
                "lang": "pt_br"
            },
            timeout=10
        )

    if res.status_code != 200:
        return f"❌ Erro ao buscar clima (código {res.status_code}). Verifique a chave da API."
    
    dados = res.json()

    temp = dados["main"]["temp"]
    umidade = dados["main"]["humidity"]
    sensacao = dados["main"]["feels_like"]
    descricao = dados["weather"][0]["description"]

    lat = dados["coord"]["lat"]
    lon = dados["coord"]["lon"]

    print("\n=== CONFIRMAÇÃO DOS DADOS DA OPENWEATHER ===")
    print("Cidade pesquisada:", cidade, estado)
    print("Cidade retornada pela API:", dados.get("name"))
    print("País retornado:", dados.get("sys", {}).get("country"))
    print("Latitude retornada:", lat)
    print("Longitude retornada:", lon)
    print("Temperatura retornada:", temp)
    print("Sensação térmica retornada:", sensacao)
    print("Umidade retornada:", umidade)
    print("Clima retornado:", descricao)
    print("===========================================\n")

    print("\n=== DADOS REAIS DA OPENWEATHER ===")
    print("Cidade retornada:", dados.get("name"))
    print("Temperatura:", temp)
    print("Sensação:", sensacao)
    print("Umidade:", umidade)
    print("Clima:", descricao)
    print("=================================\n")

    # ── OpenWeather: previsão próximas 24h ──
    previsao_req = requests.get(
        "https://api.openweathermap.org/data/2.5/forecast",
        params={
            "q": f"{cidade},{estado_formatado},BR",
            "appid": OPENWEATHER_KEY,
            "units": "metric",
            "lang": "pt_br"
        },
        timeout=10
    )

    chuva_proximas_24h = 0
    previsoes_chuva = []

    if previsao_req.status_code == 200:
        for item in previsao_req.json()["list"][:8]:
            chuva_mm = item.get("rain", {}).get("3h", 0)
            chuva_proximas_24h += chuva_mm

            previsoes_chuva.append({
                "data": item["dt_txt"],
                "clima": item["weather"][0]["description"],
                "chuva_mm": chuva_mm
            })

    # ── NASA POWER: histórico 7 dias ──
    hoje = datetime.today()
    inicio = (hoje - timedelta(days=7)).strftime("%Y%m%d")
    fim = hoje.strftime("%Y%m%d")

    nasa_req = requests.get(
        "https://power.larc.nasa.gov/api/temporal/daily/point",
        params={
            "parameters": "PRECTOTCORR",
            "community": "AG",
            "longitude": lon,
            "latitude": lat,
            "start": inicio,
            "end": fim,
            "format": "JSON"
        },
        timeout=15
    )

    try:
        nasa = nasa_req.json()["properties"]["parameter"]["PRECTOTCORR"]
        chuva_7d = round(sum(nasa.values()), 1)
    except:
        chuva_7d = 0

    # ── Análise de risco agrícola ──
    if umidade > 85 and chuva_proximas_24h > 5:
        risco = "Alto risco de fungos e doenças por excesso de umidade."
    elif temp > 32 and umidade < 45:
        risco = "Alto risco de estresse hídrico por calor e baixa umidade."
    elif chuva_proximas_24h > 10:
        risco = "Atenção: possibilidade de solo encharcado nas próximas horas."
    elif 24 <= temp <= 30 and 50 <= umidade <= 80:
        risco = "Condições favoráveis para o cultivo."
    else:
        risco = "Risco moderado. Acompanhe as condições climáticas."

    # ── Diagnóstico calculado depois dos dados existirem ──
    diagnostico = analisar_condicoes_agricolas(
        temp=temp,
        umidade=umidade,
        chuva_24h=chuva_proximas_24h,
        cultivo=cultivo
    )

    # ── Salvar consulta no Firebase ──
    db.collection("consultas").add({
        "email": email,
        "nome": nome,
        "cultivo": cultivo,
        "cidade": cidade,
        "estado": estado,
        "temperatura": temp,
        "umidade": umidade,
        "ceu": descricao,
        "chuva_7d": chuva_7d,
        "chuva_24h": round(chuva_proximas_24h, 1),
        "risco": risco,
        "data": datetime.now().isoformat()
    })

    print("✅ Consulta salva no Firebase")
    # ── IA pelo Groq ──

    prompt = f"""
        Você é um assistente agrícola especializado na agricultura brasileira responda apenas o que pergutarem e seja direto e objetivo e curto e não diga os dados da região , se apresente somente uma vez durante o inicio da conversa se o agricultor não tiver pedido diretamente como clima responde a pergunta!. Seu nome é Chico byte.
        e responda todas as perguntas do agricultor TODAS AS PERGUNTAS ,  O CULTIVO NÃO E OBRIGADO NO PERFIL , ENTÃO INFORME AS INFORMAÇOES SEM A NECESSIDADE DO CULTIVO .

        pergunta do agricultor:
        {pergunta_usuario}
        
        Local confirmado pela API:
        Cidade retornada pela OpenWeather: {dados.get("name")}
        País: {dados.get("sys", {}).get("country")}
        Latitude: {lat}
        Longitude: {lon}

        Dados reais consultados nas APIs:
        Cidade retornada pela OpenWeather: {dados.get("name")}
        País: {dados.get("sys", {}).get("country")}
        Latitude: {lat}
        Longitude: {lon}
        Temperatura atual: {temp}°C
        Sensação térmica: {sensacao}°C
        Umidade atual: {umidade}%
        Clima atual: {descricao}
        Chuva acumulada nos últimos 7 dias: {chuva_7d}mm
        Chuva prevista nas próximas 24h: {round(chuva_proximas_24h, 1)}mm
        Condição calculada: {risco}

        Dados reais consultados nas APIs:
        Temperatura atual: {temp}°C
        Sensação térmica: {sensacao}°C
        Umidade atual: {umidade}%
        Clima atual: {descricao}
        Chuva acumulada nos últimos 7 dias: {chuva_7d}mm
        Chuva prevista nas próximas 24h: {round(chuva_proximas_24h, 1)}mm
        Condição calculada: {risco}

        Dados do agricultor:
        Nome: {nome}
        Cultivo: {cultivo}
        Cidade: {cidade} - {estado}

        Responda diretamente a pergunta do agricultor.
        Use os dados reais acima.
        Não invente números.
        Não recomende agrotóxicos.
        resonda a pergunta do agricultor totalmente baseada onde ele mora o clima dessa região e o cultivo. O cultivo não é obrigatório.
        Se o usuário não informar um cultivo específico, responda de forma geral considerando a cidade e o estado dele.
        Se a pergunta depender muito do cultivo, peça essa informação de forma natural, mas sem bloquear o chat.
 
        responda qualquer pergunta seja sobre solo ou sobre clima cultivo , como evitar agrotóxicos e de passo a passo de como fazer cada coisa e seja direto e responda de forma
        Organize a resposta em parágrafos curtos.



        Não escreva tudo em um bloco só.
        Não coloque dois tópicos na mesma linha.
        Separe cada tópico com uma linha em branco.
        Não use tabela..
        Separe cada parte com uma linha em branco.

        Diagnóstico calculado pelo sistema:
        Nível: {diagnostico["nivel"]}
        Temperatura ideal para o cultivo: {diagnostico["temp_ideal"]}
        Umidade ideal para o cultivo: {diagnostico["umidade_ideal"]}
        Alertas:
        - {diagnostico["alertas"][0]}
        - {diagnostico["alertas"][1]}
        - {diagnostico["alertas"][2]}

        Responda com base:
        - na pergunta do agricultor;
        - no cultivo dele;
        - na temperatura atual;
        - na umidade atual;
        - na previsão de chuva;
        - no diagnóstico calculado.

        Organize em parágrafos curtos.
        Não escreva tudo em um bloco só.
"""

            
    try:
        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="openai/gpt-oss-120b"
        )
        resposta_ia = chat.choices[0].message.content

        # Salvar resposta da IA no Firebase
        db.collection("respostas_ia").add({
            "email":       email,
            "cultivo":     cultivo,
            "resposta_ia": resposta_ia,
            "data":        datetime.now().isoformat()
        })

        return resposta_ia

    except Exception as e:
        return f"❌ Erro na IA: {e}"


# ── Executar no terminal ─────────────────────────────────
if __name__ == "__main__":
    print("=" * 40)
    print("       BEM-VINDO AO AGROGENIUS")
    print("=" * 40)

    nome    = input("\nSeu nome: ")
    email   = input("Seu e-mail: ")
    cultivo = input("O que você cultiva? (ex: milho, feijão): ")
    cidade  = input("Sua cidade (ex:Tianguá): ")
    estado  = input("Seu estado (ex: CE): ")

    print("\n⏳ Analisando dados... aguarde.\n")

    resposta = gerar_resposta(
        nome=nome,
        email=email,
        cultivo=cultivo,
        cidade=cidade,
        estado=estado
    )

    print("\n🤖 Orientação da IA:")
    print(resposta)