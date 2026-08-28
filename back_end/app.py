import os
import sys
import sqlite3
from contextlib import contextmanager
from datetime import datetime
import mysql.connector
import requests
from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from core import gerar_resposta
from twilio.rest import Client
import firebase_admin
from firebase_admin import credentials, firestore, auth as firebase_auth
from twilio.twiml.messaging_response import MessagingResponse

# Pega o caminho da pasta onde o app.py está
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOJA_PAGE_DIR = os.path.join(os.path.dirname(BASE_DIR), "Front_end", "Loja_page")

if LOJA_PAGE_DIR not in sys.path:
    sys.path.insert(0, LOJA_PAGE_DIR)

from ceasa_scraper import fetch_ceasa_prices

# Carrega o .env da pasta back_end
load_dotenv(os.path.join(BASE_DIR, ".env"))

# Configurações do WhatsApp/Meta
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")

# Configurações da Twilio/SMS
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_PHONE_NUMBER = os.getenv("TWILIO_PHONE_NUMBER")
CHAVE_DEMO = os.getenv("CHAVE_DEMO")

# Inicializa o cliente da Twilio
twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

# Inicializa o Firebase Admin
CAMINHO_FIREBASE = os.getenv("FIREBASE_CREDENTIALS_PATH", os.path.join(BASE_DIR, "chave.json"))

db_firestore = None
try:
    if not firebase_admin._apps:
        cred = credentials.Certificate(CAMINHO_FIREBASE)
        firebase_admin.initialize_app(cred)
    db_firestore = firestore.client()
except Exception as e:
    print(f"Aviso: Não foi possível inicializar Firebase: {e}")
    print("A aplicação continuará funcionando sem Firebase.")

# Cria o servidor Flask
app = Flask(__name__)
CORS(app)

# Banco local persistente: o arquivo é criado automaticamente no HD externo.
MARKET_DB_PATH = os.getenv("AGROGENIUS_DB_PATH", r"E:\AgroGenius\agrogenius.db")
MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "root")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "agro_genius")
USE_MYSQL = os.getenv("MARKET_DATABASE", "mysql").lower() == "mysql"


class MySQLConnection:
    """Compatibiliza consultas parametrizadas do mercado com mysql-connector."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, params=()):
        cursor = self.connection.cursor(dictionary=True)
        cursor.execute(query.replace("?", "%s"), params)
        return cursor

    def commit(self):
        self.connection.commit()

    def close(self):
        self.connection.close()


@contextmanager
def market_db():
    if USE_MYSQL:
        connection = MySQLConnection(mysql.connector.connect(
            host=MYSQL_HOST, port=MYSQL_PORT, user=MYSQL_USER,
            password=MYSQL_PASSWORD, database=MYSQL_DATABASE,
        ))
    else:
        os.makedirs(os.path.dirname(MARKET_DB_PATH), exist_ok=True)
        connection = sqlite3.connect(MARKET_DB_PATH)
        connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def init_market_db():
    if USE_MYSQL:
        bootstrap = mysql.connector.connect(host=MYSQL_HOST, port=MYSQL_PORT, user=MYSQL_USER, password=MYSQL_PASSWORD)
        cursor = bootstrap.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{MYSQL_DATABASE}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        bootstrap.commit()
        cursor.close()
        bootstrap.close()
        with market_db() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS account_registry (
                    uid VARCHAR(128) PRIMARY KEY, nome VARCHAR(100) NOT NULL UNIQUE, email VARCHAR(255) NOT NULL UNIQUE,
                    telefone VARCHAR(30), criado_em VARCHAR(32) NOT NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS market_profiles (
                    uid VARCHAR(128) PRIMARY KEY, nome VARCHAR(100) NOT NULL, email VARCHAR(255), telefone VARCHAR(30),
                    cidade VARCHAR(80), estado CHAR(2), bio VARCHAR(500), contato_publico BOOLEAN NOT NULL DEFAULT FALSE,
                    atualizado_em VARCHAR(32) NOT NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS market_listings (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY, owner_uid VARCHAR(128) NOT NULL, produto VARCHAR(80) NOT NULL,
                    quantidade DECIMAL(12,2) NOT NULL, preco DECIMAL(12,2) NOT NULL, cidade VARCHAR(80) NOT NULL,
                    estado CHAR(2), tipo ENUM('venda','compra') NOT NULL, observacoes VARCHAR(500),
                    status ENUM('ativo','pausado') NOT NULL DEFAULT 'ativo', criado_em VARCHAR(32) NOT NULL, atualizado_em VARCHAR(32) NOT NULL,
                    INDEX idx_listings_owner (owner_uid), INDEX idx_listings_city_status (cidade, status)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS farms (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY, owner_uid VARCHAR(128) NOT NULL,
                    nome VARCHAR(100) NOT NULL, localizacao VARCHAR(120) NOT NULL, tamanho VARCHAR(60) NOT NULL,
                    cultivo VARCHAR(100) NOT NULL, criado_em VARCHAR(32) NOT NULL,
                    INDEX idx_farms_owner (owner_uid)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
        return

    with market_db() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS account_registry (
                uid TEXT PRIMARY KEY, nome TEXT NOT NULL UNIQUE, email TEXT NOT NULL UNIQUE,
                telefone TEXT, criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS market_profiles (
                uid TEXT PRIMARY KEY,
                nome TEXT NOT NULL,
                email TEXT,
                telefone TEXT,
                cidade TEXT,
                estado TEXT,
                bio TEXT,
                contato_publico INTEGER NOT NULL DEFAULT 0,
                atualizado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS market_listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_uid TEXT NOT NULL,
                produto TEXT NOT NULL,
                quantidade REAL NOT NULL CHECK(quantidade > 0),
                preco REAL NOT NULL CHECK(preco >= 0),
                cidade TEXT NOT NULL,
                estado TEXT,
                tipo TEXT NOT NULL CHECK(tipo IN ('venda', 'compra')),
                observacoes TEXT,
                status TEXT NOT NULL DEFAULT 'ativo' CHECK(status IN ('ativo', 'pausado')),
                criado_em TEXT NOT NULL,
                atualizado_em TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_listings_owner ON market_listings(owner_uid);
            CREATE INDEX IF NOT EXISTS idx_listings_city_status ON market_listings(cidade, status);
            CREATE TABLE IF NOT EXISTS farms (
                id INTEGER PRIMARY KEY AUTOINCREMENT, owner_uid TEXT NOT NULL, nome TEXT NOT NULL,
                localizacao TEXT NOT NULL, tamanho TEXT NOT NULL, cultivo TEXT NOT NULL, criado_em TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_farms_owner ON farms(owner_uid);
        """)


def market_user():
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        return None
    try:
        return firebase_auth.verify_id_token(authorization.removeprefix("Bearer "))
    except Exception:
        return None


def require_market_user():
    user = market_user()
    if not user:
        return None, (jsonify({"erro": "Faça login para acessar o mercado."}), 401)
    return user, None


@app.route("/api/auth/availability", methods=["POST"])
def account_availability():
    data = request.get_json(silent=True) or {}
    try:
        nome = clean_text(data.get("nome"), "seu nome", 100, True)
        email = clean_text(data.get("email"), "seu e-mail", 255, True).lower()
    except ValueError as exc:
        return jsonify({"erro": str(exc)}), 400
    with market_db() as connection:
        found = connection.execute("SELECT uid FROM account_registry WHERE nome=? OR email=? LIMIT 1", (nome, email)).fetchone()
    return jsonify({"disponivel": not bool(found)})


@app.route("/api/auth/sync", methods=["POST"])
def sync_account():
    user, error = require_market_user()
    if error:
        return error
    data = request.get_json(silent=True) or {}
    try:
        nome = clean_text(data.get("nome"), "seu nome", 100, True)
        telefone = clean_text(data.get("telefone"), "o telefone", 30)
        email = clean_text(user.get("email"), "seu e-mail", 255, True).lower()
    except ValueError as exc:
        return jsonify({"erro": str(exc)}), 400
    now = datetime.now().isoformat(timespec="seconds")
    with market_db() as connection:
        existing = connection.execute("SELECT uid FROM account_registry WHERE nome=? OR email=? LIMIT 1", (nome, email)).fetchone()
        if existing and existing["uid"] != user["uid"]:
            return jsonify({"erro": "Nome ou e-mail já está cadastrado."}), 409
        if USE_MYSQL:
            connection.execute("INSERT INTO account_registry (uid,nome,email,telefone,criado_em) VALUES (?,?,?,?,?) ON DUPLICATE KEY UPDATE nome=VALUES(nome), email=VALUES(email), telefone=VALUES(telefone)", (user["uid"], nome, email, telefone, now))
        else:
            connection.execute("INSERT INTO account_registry (uid,nome,email,telefone,criado_em) VALUES (?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET nome=excluded.nome,email=excluded.email,telefone=excluded.telefone", (user["uid"], nome, email, telefone, now))
    return jsonify({"ok": True})


def clean_text(value, field, max_length=160, required=False):
    value = str(value or "").strip()
    if required and not value:
        raise ValueError(f"Informe {field}.")
    if len(value) > max_length:
        raise ValueError(f"{field.capitalize()} excede o limite de {max_length} caracteres.")
    return value


def listing_payload(data):
    produto = clean_text(data.get("produto"), "o produto", 80, True)
    cidade = clean_text(data.get("cidade"), "a cidade", 80, True)
    estado = clean_text(data.get("estado"), "o estado", 2).upper()
    observacoes = clean_text(data.get("observacoes"), "as observações", 500)
    tipo = clean_text(data.get("tipo"), "o tipo", 10, True)
    if tipo not in ("venda", "compra"):
        raise ValueError("Tipo de anúncio inválido.")
    try:
        quantidade = float(data.get("quantidade"))
        preco = float(data.get("preco"))
    except (ValueError, TypeError):
        raise ValueError("Quantidade e preço devem ser numéricos.")
    if not 0 < quantidade <= 1_000_000 or not 0 <= preco <= 1_000_000:
        raise ValueError("Quantidade ou preço fora do limite permitido.")
    return produto, quantidade, preco, cidade, estado, tipo, observacoes


@app.route("/api/market/profile", methods=["GET", "PUT"])
def market_profile():
    user, error = require_market_user()
    if error:
        return error
    uid = user["uid"]
    if request.method == "GET":
        with market_db() as connection:
            profile = connection.execute("SELECT * FROM market_profiles WHERE uid = ?", (uid,)).fetchone()
        return jsonify(dict(profile) if profile else {"uid": uid, "email": user.get("email", "")})

    data = request.get_json(silent=True) or {}
    try:
        profile = (
            clean_text(data.get("nome"), "seu nome", 100, True),
            clean_text(data.get("telefone"), "o telefone", 30),
            clean_text(data.get("cidade"), "a cidade", 80, True),
            clean_text(data.get("estado"), "o estado", 2).upper(),
            clean_text(data.get("bio"), "a apresentação", 500),
            1 if data.get("contato_publico") else 0,
            datetime.now().isoformat(timespec="seconds"), uid, user.get("email", ""),
        )
    except ValueError as exc:
        return jsonify({"erro": str(exc)}), 400
    with market_db() as connection:
        if USE_MYSQL:
            connection.execute("""
                INSERT INTO market_profiles (nome, telefone, cidade, estado, bio, contato_publico, atualizado_em, uid, email)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON DUPLICATE KEY UPDATE nome=VALUES(nome), telefone=VALUES(telefone), cidade=VALUES(cidade), estado=VALUES(estado),
                bio=VALUES(bio), contato_publico=VALUES(contato_publico), atualizado_em=VALUES(atualizado_em)
            """, profile)
        else:
            connection.execute("""
                INSERT INTO market_profiles (nome, telefone, cidade, estado, bio, contato_publico, atualizado_em, uid, email)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(uid) DO UPDATE SET nome=excluded.nome, telefone=excluded.telefone, cidade=excluded.cidade,
                estado=excluded.estado, bio=excluded.bio, contato_publico=excluded.contato_publico, atualizado_em=excluded.atualizado_em
            """, profile)
    return jsonify({"ok": True})


@app.route("/api/market/profile", methods=["DELETE"])
def delete_market_profile():
    user, error = require_market_user()
    if error:
        return error
    uid = user["uid"]
    with market_db() as connection:
        connection.execute("DELETE FROM farms WHERE owner_uid=?", (uid,))
        connection.execute("DELETE FROM market_listings WHERE owner_uid=?", (uid,))
        connection.execute("DELETE FROM market_profiles WHERE uid=?", (uid,))
        connection.execute("DELETE FROM account_registry WHERE uid=?", (uid,))
    try:
        db_firestore.collection("usuarios").document(uid).delete()
        firebase_auth.delete_user(uid)
    except Exception as exc:
        app.logger.exception("Falha ao remover identidade Firebase")
        return jsonify({"erro": "Os dados locais foram removidos, mas não foi possível apagar a conta Firebase."}), 502
    return "", 204


@app.route("/api/market/farms", methods=["GET", "POST"])
def farms():
    user, error = require_market_user()
    if error:
        return error
    uid = user["uid"]
    if request.method == "GET":
        with market_db() as connection:
            rows = connection.execute("SELECT * FROM farms WHERE owner_uid=? ORDER BY criado_em DESC", (uid,)).fetchall()
        return jsonify([dict(row) for row in rows])
    data = request.get_json(silent=True) or {}
    try:
        nome = clean_text(data.get("nome"), "o nome da fazenda", 100, True)
        localizacao = clean_text(data.get("localizacao"), "a localização", 120, True)
        tamanho = clean_text(data.get("tamanho"), "o tamanho", 60, True)
        cultivo = clean_text(data.get("cultivo"), "o cultivo", 100, True)
    except ValueError as exc:
        return jsonify({"erro": str(exc)}), 400
    with market_db() as connection:
        cursor = connection.execute("INSERT INTO farms (owner_uid,nome,localizacao,tamanho,cultivo,criado_em) VALUES (?,?,?,?,?,?)", (uid, nome, localizacao, tamanho, cultivo, datetime.now().isoformat(timespec="seconds")))
    return jsonify({"id": cursor.lastrowid}), 201


@app.route("/api/market/farms/<int:farm_id>", methods=["DELETE"])
def delete_farm(farm_id):
    user, error = require_market_user()
    if error:
        return error
    with market_db() as connection:
        farm = connection.execute("SELECT owner_uid FROM farms WHERE id=?", (farm_id,)).fetchone()
        if not farm:
            return jsonify({"erro": "Fazenda não encontrada."}), 404
        if farm["owner_uid"] != user["uid"]:
            return jsonify({"erro": "Você não pode apagar esta fazenda."}), 403
        connection.execute("DELETE FROM farms WHERE id=?", (farm_id,))
    return "", 204


@app.route("/api/market/listings", methods=["GET", "POST"])
def market_listings():
    user, error = require_market_user()
    if error:
        return error
    uid = user["uid"]
    if request.method == "POST":
        try:
            values = listing_payload(request.get_json(silent=True) or {})
        except ValueError as exc:
            return jsonify({"erro": str(exc)}), 400
        now = datetime.now().isoformat(timespec="seconds")
        with market_db() as connection:
            cursor = connection.execute("""
                INSERT INTO market_listings (owner_uid, produto, quantidade, preco, cidade, estado, tipo, observacoes, criado_em, atualizado_em)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (uid, *values, now, now))
        return jsonify({"id": cursor.lastrowid}), 201

    mine = request.args.get("mine") == "1"
    with market_db() as connection:
        if mine:
            rows = connection.execute("SELECT * FROM market_listings WHERE owner_uid=? ORDER BY criado_em DESC", (uid,)).fetchall()
        else:
            rows = connection.execute("""
                SELECT l.*, p.nome AS vendedor_nome, p.telefone AS vendedor_telefone, p.contato_publico
                FROM market_listings l LEFT JOIN market_profiles p ON p.uid=l.owner_uid
                WHERE l.owner_uid != ? AND l.status='ativo' ORDER BY l.criado_em DESC LIMIT 100
            """, (uid,)).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/market/listings/<int:listing_id>", methods=["PUT", "PATCH", "DELETE"])
def market_listing(listing_id):
    user, error = require_market_user()
    if error:
        return error
    with market_db() as connection:
        listing = connection.execute("SELECT owner_uid FROM market_listings WHERE id=?", (listing_id,)).fetchone()
        if not listing:
            return jsonify({"erro": "Anúncio não encontrado."}), 404
        if listing["owner_uid"] != user["uid"]:
            return jsonify({"erro": "Você não pode alterar este anúncio."}), 403
        if request.method == "DELETE":
            connection.execute("DELETE FROM market_listings WHERE id=?", (listing_id,))
            return "", 204
        data = request.get_json(silent=True) or {}
        if request.method == "PATCH":
            status = data.get("status")
            if status not in ("ativo", "pausado"):
                return jsonify({"erro": "Status inválido."}), 400
            connection.execute("UPDATE market_listings SET status=?, atualizado_em=? WHERE id=?", (status, datetime.now().isoformat(timespec="seconds"), listing_id))
        else:
            try:
                values = listing_payload(data)
            except ValueError as exc:
                return jsonify({"erro": str(exc)}), 400
            connection.execute("""
                UPDATE market_listings SET produto=?, quantidade=?, preco=?, cidade=?, estado=?, tipo=?, observacoes=?, atualizado_em=? WHERE id=?
            """, (*values, datetime.now().isoformat(timespec="seconds"), listing_id))
    return jsonify({"ok": True})

# Rota simples para testar no navegador
@app.route("/")
def home():
    return "AgroGenius rodando!"


@app.route("/api/ceasa/precos", methods=["GET"])
def precos_ceasa():
    """Retorna as cotações públicas mais recentes do CEASA Cariri."""
    try:
        fonte = request.args.get("fonte", "cariri").strip().lower()
        itens = fetch_ceasa_prices(fonte)
        return jsonify({
            "fonte": itens[0].get("fonte", fonte) if itens else fonte,
            "itens": itens,
            "total": len(itens),
        })
    except Exception as erro:
        app.logger.exception("Não foi possível obter os preços do CEASA")
        return jsonify({
            "erro": "Não foi possível obter os preços do CEASA.",
            "detalhes": str(erro),
        }), 502

# Busca usuário no Firestore pelo UID do Firebase Auth
def buscar_usuario_por_uid(uid):
    documento = db_firestore.collection("usuarios").document(uid).get()

    if documento.exists:
        return documento.to_dict()

    return None

# Normaliza número de telefone para comparar com o Firestore
def normalizar_telefone(numero):
    numero = str(numero)
    numero = numero.replace("whatsapp:", "")
    numero = numero.replace("+", "")
    numero = "".join(filter(str.isdigit, numero))

    if not numero.startswith("55"):
        numero = "55" + numero

    return "+" + numero

# Busca usuário no Firestore pelo telefone
def buscar_usuario_por_telefone(telefone):
    telefone_formatado = normalizar_telefone(telefone)

    usuarios = db_firestore.collection("usuarios").where(
        "telefone", "==", telefone_formatado
    ).limit(1).stream()

    for usuario in usuarios:
        return usuario.to_dict()

    return None

@app.route("/chat", methods=["POST"])
def chat():
    dados = request.get_json()

    mensagem = dados.get("mensagem")

    if not mensagem:
        return jsonify({
            "erro": "Digite uma mensagem."
        }), 400

    token = request.headers.get("Authorization")

    if not token:
        return jsonify({
            "erro": "Usuário não autenticado."
        }), 401

    token = token.replace("Bearer ", "")

    try:
        token_decodificado = firebase_auth.verify_id_token(token)
        uid = token_decodificado["uid"]

        perfil = buscar_usuario_por_uid(uid)

        if not perfil:
            return jsonify({
                "erro": "Perfil do usuário não encontrado."
            }), 404

        def pegar_campo(nome_campo, padrao):
            valor = perfil.get(nome_campo)

            if valor is None:
                return padrao

            if str(valor).strip() == "":
                return padrao

            return str(valor).strip()

        resposta = gerar_resposta(
            nome=pegar_campo("nome", "usuário"),
            email=pegar_campo("email", "não informado"),
            cultivo=pegar_campo("cultivo", "não informado"),
            cidade=pegar_campo("cidade", "não informada"),
            estado=pegar_campo("estado", "não informado"),
            pergunta_usuario=mensagem
        )

        return jsonify({
            "resposta": resposta
        })

    except Exception as erro:
        print("Erro no chat:", erro)

        return jsonify({
            "erro": "Erro ao processar mensagem.",
            "detalhes": str(erro)
        }), 500

@app.route("/twilio-whatsapp", methods=["POST"])
def twilio_whatsapp():
    texto_usuario = request.form.get("Body", "")
    numero_usuario = request.form.get("From", "")

    if texto_usuario.strip() == "":
        resposta_twilio = MessagingResponse()
        resposta_twilio.message("Mensagem vazia. Envie uma pergunta para o Chico Byte.")
        return str(resposta_twilio)

    perfil = buscar_usuario_por_telefone(numero_usuario)

    if perfil:
        nome = perfil.get("nome", "usuário")
        email = perfil.get("email", numero_usuario)
        cultivo = perfil.get("cultivo", "não informado")
        cidade = perfil.get("cidade", "não informada")
        estado = perfil.get("estado", "não informado")
    else:
        nome = "Usuário WhatsApp"
        email = numero_usuario
        cultivo = "não informado"
        cidade = "não informada"
        estado = "não informado"

    resposta_ia = gerar_resposta(
        nome=nome,
        email=email,
        cultivo=cultivo,
        cidade=cidade,
        estado=estado,
        pergunta_usuario=texto_usuario
    )

    resposta_twilio = MessagingResponse()
    resposta_twilio.message(resposta_ia)

    return str(resposta_twilio)

# Verificação do webhook da Meta
@app.route("/webhook", methods=["GET"])
def verificar_webhook():
    mode = request.args.get("hub.mode")
    token = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        return challenge, 200

    return "Token inválido", 403

# Recebe mensagem do WhatsApp
@app.route("/webhook", methods=["POST"])
def receber_whatsapp():
    dados = request.get_json()

    try:
        value = dados["entry"][0]["changes"][0]["value"]

        if "messages" not in value:
            return "ok", 200

        mensagem = value["messages"][0]
        numero_usuario = mensagem["from"]

        if mensagem.get("type") != "text":
            enviar_whatsapp(numero_usuario, "Por enquanto, eu só consigo responder mensagens de texto.")
            return "ok", 200

        texto_usuario = mensagem["text"]["body"]

        resposta = processar_mensagem_whatsapp(texto_usuario, numero_usuario)

        enviar_whatsapp(numero_usuario, resposta)

    except Exception as erro:
        print("Erro ao processar mensagem:", erro)

    return "ok", 200

# Usa a mesma IA do chat no WhatsApp
def processar_mensagem_whatsapp(texto, numero_usuario):
    perfil = buscar_usuario_por_telefone(numero_usuario)

    if perfil:
        nome = perfil.get("nome", "usuário")
        email = perfil.get("email", numero_usuario)
        cultivo = perfil.get("cultivo", "não informado")
        cidade = perfil.get("cidade", "não informada")
        estado = perfil.get("estado", "não informado")
    else:
        nome = "Usuário WhatsApp"
        email = numero_usuario
        cultivo = "não informado"
        cidade = "não informada"
        estado = "não informado"

    resposta = gerar_resposta(
        nome=nome,
        email=email,
        cultivo=cultivo,
        cidade=cidade,
        estado=estado,
        pergunta_usuario=texto
    )

    return resposta

# Envia a resposta para o WhatsApp
def enviar_whatsapp(numero, texto):
    url = f"https://graph.facebook.com/v20.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }

    corpo = {
        "messaging_product": "whatsapp",
        "to": numero,
        "type": "text",
        "text": {
            "body": texto
        }
    }

    resposta = requests.post(url, headers=headers, json=corpo)

    print("Status envio WhatsApp:", resposta.status_code)
    print("Resposta Meta:", resposta.text)

# Garante que o banco do mercado exista tanto no Flask local quanto no Gunicorn.
try:
    init_market_db()
except Exception as e:
    print(f"Aviso: Não foi possível inicializar o banco de dados: {e}")
    print("A aplicação continuará funcionando sem banco de dados persistente.")

if __name__ == "__main__":
    app.run(debug=True, port=5000)
