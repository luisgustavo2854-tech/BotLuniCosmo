import os
import re
import unicodedata
import time
import requests
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime, timezone
from dotenv import load_dotenv

# Cargar variables del .env
load_dotenv()

COC_TOKEN = os.getenv("COC_TOKEN")
TAG_CLAN = os.getenv("TAG_CLAN", "2R2PJUJ9C").replace("#", "")
ID_INSTANCE = os.getenv("ID_INSTANCE")
API_TOKEN = os.getenv("API_TOKEN")
GREEN_API_URL = os.getenv("GREEN_API_URL", "https://7107.api.greenapi.com/waInstance")
CHAT_ID_GRUPO = os.getenv("CHAT_ID_GRUPO", "").strip()    # Grupo habitual (todo el detalle)
CHAT_ID_AVISOS = os.getenv("CHAT_ID_AVISOS", "").strip()  # Avisos de comunidad (solo CWL: pendientes importantes + resultados)
ADMIN_WHATSAPP = os.getenv("ADMIN_WHATSAPP", "").strip()  # Ej: 56912345678@c.us

# IA Groq (solo para !cosmo)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip().strip('"').strip("'")
GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b").strip()

HEADERS = {
    "Authorization": f"Bearer {COC_TOKEN}",
    "Accept": "application/json"
}

# ==========================================
# 📚 CATÁLOGO ACTUAL DE TROPAS (ALDEA PRINCIPAL)
# ==========================================
CATALOGO_TROPAS = {
    "1": {
        "titulo": "🟣 TROPAS DE ELIXIR",
        "tropas": {
            "1":  ("Bárbaro ⚡Súper", ["Barbarian"]),
            "2":  ("Arquera ⚡Súper", ["Archer"]),
            "3":  ("Gigante ⚡Súper", ["Giant"]),
            "4":  ("Duende ⚡Furtivo", ["Goblin"]),
            "5":  ("Rompemuros ⚡Súper", ["Wall Breaker"]),
            "6":  ("Globo ⚡Cohete", ["Balloon"]),
            "7":  ("Mago ⚡Súper", ["Wizard"]),
            "8":  ("Curandera", ["Healer"]),
            "9":  ("Dragón ⚡Súper", ["Dragon"]),
            "10": ("P.E.K.K.A", ["P.E.K.K.A"]),
            "11": ("Bebé Dragón ⚡Infernal", ["Baby Dragon"]),
            "12": ("Minero ⚡Súper", ["Miner"]),
            "13": ("Dragón Eléctrico", ["Electro Dragon"]),
            "14": ("Yeti ⚡Súper", ["Yeti"]),
            "15": ("Montadragones", ["Dragon Rider"]),
            "16": ("Titán Eléctrico", ["Electro Titan"]),
            "17": ("Montarraíces", ["Root Rider"]),
            "18": ("Lanzador", ["Thrower"]),
            "19": ("Gólem de Meteorito", ["Meteor Golem"]),
        }
    },
    "2": {
        "titulo": "⚫ TROPAS DE ELIXIR NEGRO",
        "tropas": {
            "1":  ("Esbirro ⚡Súper", ["Minion"]),
            "2":  ("Montapuercos ⚡Súper", ["Hog Rider"]),
            "3":  ("Valquiria ⚡Súper", ["Valkyrie"]),
            "4":  ("Gólem", ["Golem"]),
            "5":  ("Bruja ⚡Súper", ["Witch"]),
            "6":  ("Sabueso de Lava ❄️Hielo", ["Lava Hound"]),
            "7":  ("Lanzarrocas ⚡Súper", ["Bowler"]),
            "8":  ("Gólem de Hielo", ["Ice Golem"]),
            "9":  ("Cazadora de Héroes", ["Headhunter"]),
            "10": ("Aprendiz de Centinela", ["Apprentice Warden"]),
            "11": ("Druida", ["Druid"]),
            "12": ("Horno", ["Furnace"]),
            "13": ("Bruja de Ruinas", ["Ruin Witch"]),
        }
    },
    "3": {
        "titulo": "🛡️ SQUADS (ESCUADRONES)",
        "tropas": {
            "1":  ("Barch Squad", ["Barch Squad"]),
            "2":  ("Giant Wizard Squad", ["Giant Wizard Squad"]),
            "3":  ("Wall Breaker Squad", ["Wall Breaker Squad"]),
            "4":  ("Minion Squad", ["Minion Squad"]),
            "5":  ("Balloon Squad", ["Balloon Squad"]),
            "6":  ("Golem Witch Squad", ["Golem Witch Squad"]),
            "7":  ("Hog Rider Squad", ["Hog Rider Squad"]),
            "8":  ("Miner Squad", ["Miner Squad"]),
            "9":  ("Healer Squad", ["Healer Squad"]),
            "10": ("P.E.K.K.A Titan Squad", ["P.E.K.K.A Titan Squad"]),
            "11": ("Dragons Squad", ["Dragons Squad", "Dragon Squad"]),
            "12": ("Baby Dragon Squad", ["Baby Dragon Squad"]),
        }
    }
}

# ==========================================
# 🌐 SERVIDOR WEB FALSO (PARA ENGAÑAR A RENDER)
# ==========================================

class ServidorFalso(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-type', 'text/plain')
        self.end_headers()
        self.wfile.write(b"Cosmo (Bot de Luni) esta vivo y operando!")

    def log_message(self, format, *args):
        return

def mantener_vivo():
    puerto = int(os.environ.get("PORT", 10000))
    httpd = HTTPServer(('0.0.0.0', puerto), ServidorFalso)
    print(f"🌐 Servidor falso escuchando en el puerto {puerto}...")
    httpd.serve_forever()

# ==========================================
# 🧠 MEMORIA DEL VIGILANTE Y CACHÉ CWL / API
# ==========================================
BOT_INICIALIZADO = False
GUERRA_ACTIVA_KEY = None
ESTADO_NORMAL_ANTERIOR = "desconocido"
ULTIMA_GUERRA_NORMAL = None

ATAQUES_REGISTRADOS = {}
ATAQUES_RIVALES_REGISTRADOS = {}
RECORDATORIO_5H_ENVIADO = False
RECORDATORIO_3H_ENVIADO = False
RECORDATORIO_1H_ENVIADO = False
PODIO_1H_ENVIADO = False
PERFECTA_ANUNCIADA = False

PREPARACIONES_ANUNCIADAS = set()
INICIOS_ANUNCIADOS = set()
GUERRAS_FIN_ANUNCIADAS = set()
RESUMEN_SEMANA_CWL_ENVIADO = None

CWL_SEASON_ACTUAL = None
CWL_WAR_TAGS_POR_RONDA = {}
CWL_GUERRAS_TERMINADAS_CACHE = {}

ULTIMA_REVISION = 0
INTERVALO_REVISION = 5 * 60  # Revisa cada 5 minutos
VIGILANTE_LOCK = threading.Lock()

# Caché global de 5 minutos para no hacer spam a la API de Supercell
COC_ENDPOINT_CACHE = {}      # endpoint -> (ts, response)
COC_CACHE_TTL = 5 * 60       # 5 minutos
COC_CACHE_LOCK = threading.Lock()

# ==========================================
# 🤖 CONEXIÓN DIRECTA A GROQ (!cosmo)
# ==========================================

def llamar_groq(prompt, system_instruction=None, max_tokens=1024, temperature=0.8, history=None):
    if not GROQ_API_KEY:
        return None, "Falta la variable GROQ_API_KEY en Render."

    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }

    mensajes = []
    if system_instruction:
        mensajes.append({"role": "system", "content": system_instruction})
    if history:
        for h in history:
            mensajes.append({"role": h["role"], "content": h["content"]})
    mensajes.append({"role": "user", "content": prompt})

    modelos = []
    if GROQ_MODEL:
        modelos.append(GROQ_MODEL)
    for respaldo in ["qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b"]:
        if respaldo not in modelos:
            modelos.append(respaldo)

    ultimo_error = "Sin respuesta"
    for modelo in modelos:
        payload = {
            "model": modelo,
            "messages": mensajes,
            "temperature": temperature,
            "max_tokens": max_tokens
        }
        try:
            res = requests.post(url, headers=headers, json=payload, timeout=25)
            if res.status_code == 200:
                data = res.json()
                respuesta = (
                    data.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content", "")
                    .strip()
                )
                respuesta = re.sub(r"<think>.*?</think>", "", respuesta, flags=re.DOTALL).strip()
                if respuesta:
                    return respuesta, None
                ultimo_error = "Respuesta vacía de Groq"
            else:
                detalle = ""
                try:
                    detalle = res.json().get("error", {}).get("message", "")[:120]
                except Exception:
                    detalle = res.text[:120]
                ultimo_error = f"HTTP {res.status_code}: {detalle}"
                print(f"⚠️ Error Groq ({modelo}): {ultimo_error}")
                if res.status_code == 401:
                    break
        except Exception as e:
            ultimo_error = f"Error de red: {str(e)[:100]}"
            print(f"⚠️ Excepción Groq: {e}")

    return None, ultimo_error

# Cachés y memoria conversacional para !cosmo
CLAN_CACHE = {}           # tag -> (ts, data)
CLAN_PROFILES_CACHE = {}  # cache_key -> (ts, [perfiles compactos])
CLASHKING_CACHE = {}      # tag -> (ts, texto)
CWL_GROUP_CACHE = None
CWL_GROUP_TS = 0

HISTORIAL_COSMO = {}      # chat_id -> [{"role": ..., "content": ..., "ts": ...}]
HISTORIAL_COSMO_TTL = 20 * 60
HISTORIAL_COSMO_MAX = 6   # Últimos 6 mensajes (3 turnos de ida y vuelta)

UNIDADES_NL = [
    # Tropas de Elixir
    ("Bárbaro", "troop", ["Barbarian"], ["barbaro", "barbaros", "super barbaro", "barbarian"]),
    ("Arquera", "troop", ["Archer"], ["arquera", "arqueras", "super arquera", "archer"]),
    ("Gigante", "troop", ["Giant"], ["gigante", "gigantes", "super gigante", "giant"]),
    ("Duende", "troop", ["Goblin"], ["duende furtivo", "duendes furtivos", "duende", "duendes", "sneaky goblin", "goblin"]),
    ("Rompemuros", "troop", ["Wall Breaker"], ["super rompemuros", "rompemuros", "rompemuro", "wall breaker"]),
    ("Globo", "troop", ["Balloon"], ["globo cohete", "globos cohete", "globo", "globos", "balloon", "balloons", "loons"]),
    ("Mago", "troop", ["Wizard"], ["super mago", "super magos", "mago", "magos", "wizard", "wizards"]),
    ("Curandera", "troop", ["Healer"], ["curandera", "curanderas", "sanadora", "sanadoras", "healer", "healers"]),
    ("Dragón Eléctrico", "troop", ["Electro Dragon"], ["dragon electrico", "dragones electricos", "electro dragon", "electrodragon", "edrag", "edrags"]),
    ("Bebé Dragón", "troop", ["Baby Dragon"], ["bebe dragon", "bebes dragon", "dragon infernal", "dragones infernales", "baby dragon"]),
    ("Montadragones", "troop", ["Dragon Rider"], ["montadragones", "montadragon", "dragon rider"]),
    ("Dragón", "troop", ["Dragon"], ["super dragon", "super dragones", "dragon", "dragones"]),
    ("P.E.K.K.A", "troop", ["P.E.K.K.A"], ["pekka", "pekkas", "p e k k a"]),
    ("Minero", "troop", ["Miner"], ["super minero", "super mineros", "minero", "mineros", "miner", "miners"]),
    ("Yeti", "troop", ["Yeti"], ["super yeti", "yeti", "yetis"]),
    ("Titán Eléctrico", "troop", ["Electro Titan"], ["titan electrico", "titanes electricos", "electro titan", "titan"]),
    ("Montarraíces", "troop", ["Root Rider"], ["montarraices", "montaraices", "root rider", "root riders"]),
    ("Lanzador", "troop", ["Thrower"], ["lanzador", "lanzadores", "lancero", "lanceros", "thrower", "throwers"]),
    ("Gólem de Meteorito", "troop", ["Meteor Golem"], ["golem de meteorito", "golem meteorito", "meteor golem"]),
    # Tropas de Elixir Negro
    ("Esbirro", "troop", ["Minion"], ["super esbirro", "esbirro", "esbirros", "minion", "minions"]),
    ("Montapuercos", "troop", ["Hog Rider"], ["super montapuercos", "montapuercos", "montapuerco", "hog rider", "hogs"]),
    ("Valquiria", "troop", ["Valkyrie"], ["super valquiria", "valquiria", "valquirias", "valkyrie"]),
    ("Gólem de Hielo", "troop", ["Ice Golem"], ["golem de hielo", "golems de hielo", "ice golem"]),
    ("Gólem", "troop", ["Golem"], ["golem", "golems"]),
    ("Bruja de Ruinas", "troop", ["Ruin Witch"], ["bruja de ruinas", "ruin witch"]),
    ("Bruja", "troop", ["Witch"], ["super bruja", "super brujas", "bruja", "brujas", "witch"]),
    ("Sabueso de Lava", "troop", ["Lava Hound"], ["sabueso de lava", "sabueso de hielo", "sabueso", "sabuesos", "lava hound", "ice hound"]),
    ("Lanzarrocas", "troop", ["Bowler"], ["super lanzarrocas", "lanzarrocas", "lanzarroca", "bowler", "bowlers"]),
    ("Cazadora de Héroes", "troop", ["Headhunter"], ["cazadora de heroes", "cazadora", "cazadoras", "headhunter"]),
    ("Aprendiz de Centinela", "troop", ["Apprentice Warden"], ["aprendiz de centinela", "aprendiz", "apprentice warden"]),
    ("Druida", "troop", ["Druid"], ["druida", "druidas", "druid"]),
    ("Horno", "troop", ["Furnace"], ["horno", "hornos", "furnace"]),
    # Squads
    ("Barch Squad", "troop", ["Barch Squad"], ["barch squad"]),
    ("Giant Wizard Squad", "troop", ["Giant Wizard Squad"], ["giant wizard squad"]),
    ("Wall Breaker Squad", "troop", ["Wall Breaker Squad"], ["wall breaker squad"]),
    ("Minion Squad", "troop", ["Minion Squad"], ["minion squad"]),
    ("Balloon Squad", "troop", ["Balloon Squad"], ["balloon squad"]),
    ("Golem Witch Squad", "troop", ["Golem Witch Squad"], ["golem witch squad"]),
    ("Hog Rider Squad", "troop", ["Hog Rider Squad"], ["hog rider squad"]),
    ("Miner Squad", "troop", ["Miner Squad"], ["miner squad"]),
    ("Healer Squad", "troop", ["Healer Squad"], ["healer squad"]),
    ("P.E.K.K.A Titan Squad", "troop", ["P.E.K.K.A Titan Squad"], ["pekka titan squad"]),
    ("Dragons Squad", "troop", ["Dragons Squad", "Dragon Squad"], ["dragons squad", "dragon squad"]),
    ("Baby Dragon Squad", "troop", ["Baby Dragon Squad"], ["baby dragon squad"]),
    # Máquinas de Asedio
    ("Destrozamuros", "troop", ["Wall Wrecker"], ["destrozamuros", "wall wrecker"]),
    ("Dirigible Bélico", "troop", ["Battle Blimp"], ["dirigible belico", "dirigible", "battle blimp", "blimp"]),
    ("Lanzapiedras", "troop", ["Stone Slammer"], ["lanzapiedras", "stone slammer"]),
    ("Cuartel de Asedio", "troop", ["Siege Barracks"], ["cuartel de asedio", "siege barracks"]),
    ("Lanzatroncos", "troop", ["Log Launcher"], ["lanzatroncos", "troncolanzador", "log launcher"]),
    ("Lanzallamas", "troop", ["Flame Flinger"], ["lanzallamas", "flame flinger"]),
    ("Perforadora de Batalla", "troop", ["Battle Drill"], ["perforadora de batalla", "perforadora", "battle drill"]),
    ("Lanzatropas", "troop", ["Troop Launcher"], ["lanzatropas", "troop launcher"]),
    # Héroes
    ("Rey Bárbaro", "hero", ["Barbarian King"], ["rey barbaro", "barbarian king", "rey"]),
    ("Reina Arquera", "hero", ["Archer Queen"], ["reina arquera", "archer queen", "reina"]),
    ("Gran Centinela", "hero", ["Grand Warden"], ["gran centinela", "gran guardian", "grand warden", "centinela", "warden"]),
    ("Campeona Real", "hero", ["Royal Champion"], ["campeona real", "luchadora real", "campeona", "luchadora", "royal champion"]),
    ("Príncipe Esbirro", "hero", ["Minion Prince"], ["principe esbirro", "principe de los minions", "minion prince", "principe"]),
    ("Duque Dragón", "hero", ["Dragon Duke"], ["duque dragon", "duque de dragones", "dragon duke"]),
    # Hechizos
    ("Hechizo de Rayo", "spell", ["Lightning Spell"], ["hechizo de rayo", "rayos", "rayo", "lightning"]),
    ("Hechizo de Curación", "spell", ["Healing Spell"], ["hechizo de curacion", "curacion", "heal"]),
    ("Hechizo de Furia", "spell", ["Rage Spell"], ["hechizo de furia", "furias", "furia", "rage"]),
    ("Hechizo de Salto", "spell", ["Jump Spell"], ["hechizo de salto", "salto", "jump"]),
    ("Hechizo de Hielo", "spell", ["Freeze Spell"], ["hechizo de hielo", "hielos", "hielo", "freeze"]),
    ("Hechizo de Clonación", "spell", ["Clone Spell"], ["hechizo de clonacion", "clonacion", "clon", "clone"]),
    ("Hechizo de Invisibilidad", "spell", ["Invisibility Spell"], ["hechizo de invisibilidad", "invisibilidad", "invis", "invisibility"]),
    ("Hechizo de Retorno", "spell", ["Recall Spell"], ["hechizo de retorno", "retorno", "recall"]),
    ("Hechizo de Resurrección", "spell", ["Revive Spell"], ["hechizo de resurreccion", "resurreccion", "revivir", "revive"]),
    ("Hechizo de Veneno", "spell", ["Poison Spell"], ["hechizo de veneno", "veneno", "poison"]),
    ("Hechizo de Terremoto", "spell", ["Earthquake Spell"], ["hechizo de terremoto", "terremotos", "terremoto", "earthquake"]),
    ("Hechizo de Aceleración", "spell", ["Haste Spell"], ["hechizo de aceleracion", "aceleracion", "haste"]),
    ("Hechizo de Esqueletos", "spell", ["Skeleton Spell"], ["hechizo de esqueletos", "esqueletos", "skeleton"]),
    ("Hechizo de Murciélagos", "spell", ["Bat Spell"], ["hechizo de murcielagos", "murcielagos", "bats"]),
    ("Hechizo de Crecimiento", "spell", ["Overgrowth Spell"], ["hechizo de crecimiento", "crecimiento", "overgrowth"]),
]

TROPAS_META_AIRE = [
    ("Electro Dragon", "Dragón Eléctrico"),
    ("Dragon", "Dragón"),
    ("Dragon Rider", "Montadragones"),
    ("Balloon", "Globo"),
    ("Lava Hound", "Sabueso de Lava"),
    ("Baby Dragon", "Bebé Dragón"),
]

TROPAS_META_TIERRA = [
    ("Root Rider", "Montarraíces"),
    ("Thrower", "Lanzador"),
    ("Yeti", "Yeti"),
    ("Electro Titan", "Titán Eléctrico"),
    ("Bowler", "Lanzarrocas"),
    ("Witch", "Bruja"),
    ("Ruin Witch", "Bruja de Ruinas"),
    ("Hog Rider", "Montapuercos"),
    ("Miner", "Minero"),
    ("Valkyrie", "Valquiria"),
    ("P.E.K.K.A", "P.E.K.K.A"),
    ("Golem", "Gólem"),
    ("Meteor Golem", "Gólem de Meteorito"),
    ("Druid", "Druida"),
]

HECHIZOS_META_CLAVE = [
    ("Clone Spell", "Clonación"),
    ("Invisibility Spell", "Invisibilidad"),
    ("Overgrowth Spell", "Crecimiento"),
    ("Bat Spell", "Murciélagos"),
    ("Recall Spell", "Retorno"),
    ("Lightning Spell", "Rayo"),
]

def _norm(texto):
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", texto or "")
        if not unicodedata.combining(c)
    )
    return re.sub(r"[^a-z0-9]+", " ", sin_acentos.lower()).strip()

def _obtener_historial_cosmo(chat_id):
    ahora = time.time()
    clave = chat_id or "default"
    entradas = [
        m for m in HISTORIAL_COSMO.get(clave, [])
        if (ahora - m["ts"]) < HISTORIAL_COSMO_TTL
    ]
    HISTORIAL_COSMO[clave] = entradas[-HISTORIAL_COSMO_MAX:]

    ultimo_user = ""
    for m in reversed(HISTORIAL_COSMO[clave]):
        if m["role"] == "user":
            ultimo_user = m["content"]
            break

    return [{"role": m["role"], "content": m["content"]} for m in HISTORIAL_COSMO[clave]], ultimo_user

def _guardar_turno_cosmo(chat_id, pregunta, respuesta):
    ahora = time.time()
    clave = chat_id or "default"
    entradas = HISTORIAL_COSMO.get(clave, [])
    entradas.append({"role": "user", "content": pregunta, "ts": ahora})
    entradas.append({"role": "assistant", "content": respuesta, "ts": ahora})
    HISTORIAL_COSMO[clave] = entradas[-HISTORIAL_COSMO_MAX:]

    if len(HISTORIAL_COSMO) > 30:
        mas_viejo = min(
            HISTORIAL_COSMO,
            key=lambda k: HISTORIAL_COSMO[k][-1]["ts"] if HISTORIAL_COSMO[k] else 0
        )
        if mas_viejo != clave:
            HISTORIAL_COSMO.pop(mas_viejo, None)

def _obtener_clan_por_tag_cached(tag_sin_hash):
    tag = tag_sin_hash.replace("#", "").upper().strip()
    ahora = time.time()
    cached = CLAN_CACHE.get(tag)
    if cached and (ahora - cached[0]) < 600:
        return cached[1], None

    res = consultar_api_coc(f"clans/%23{tag}")
    if res and res.status_code == 200:
        data = res.json()
        if len(CLAN_CACHE) >= 6 and tag not in CLAN_CACHE:
            mas_viejo = min(CLAN_CACHE, key=lambda k: CLAN_CACHE[k][0])
            CLAN_CACHE.pop(mas_viejo, None)
        CLAN_CACHE[tag] = (ahora, data)
        return data, None

    codigo = res.status_code if res else "sin respuesta"
    return (cached[1] if cached else None), f"HTTP {codigo}"

def _obtener_clan_cached():
    return _obtener_clan_por_tag_cached(TAG_CLAN)

def _obtener_grupo_cwl_cached():
    global CWL_GROUP_CACHE, CWL_GROUP_TS
    if CWL_GROUP_CACHE and (time.time() - CWL_GROUP_TS) < 600:
        return CWL_GROUP_CACHE
    res = consultar_api_coc(f"clans/%23{TAG_CLAN}/currentwar/leaguegroup")
    if res and res.status_code == 200:
        CWL_GROUP_CACHE = res.json()
        CWL_GROUP_TS = time.time()
        return CWL_GROUP_CACHE
    return CWL_GROUP_CACHE

def _obtener_guerra_preparacion():
    guerra_normal = obtener_guerra_normal()
    if guerra_normal and guerra_normal.get("state") == "preparation":
        return guerra_normal
    guerras_cwl, _, _, _ = obtener_todas_guerras_cwl()
    en_prep = [g for g in guerras_cwl if g.get("state") == "preparation"]
    if en_prep:
        return en_prep[0]
    return None

def _obtener_guerra_cwl_por_dia(dia_num):
    guerras_cwl, _, _, _ = obtener_todas_guerras_cwl()
    for g in guerras_cwl:
        if g.get("diaCWL") == dia_num:
            return g
    return None

def _consultar_clashking_battlelog(tag_sin_hash):
    tag = tag_sin_hash.replace("#", "").upper().strip()
    if not tag:
        return None
    ahora = time.time()
    cached = CLASHKING_CACHE.get(tag)
    if cached and (ahora - cached[0]) < 600:
        return cached[1]

    url = f"https://api.clashk.ing/v2/player/%23{tag}/battlelog/history"
    try:
        res = requests.get(url, headers={"Accept": "application/json"}, timeout=15)
        if res.status_code != 200:
            resumen = f"ClashKing battlelog (#{tag}): sin historial disponible o respuesta HTTP {res.status_code}."
        else:
            payload = res.json()
            items = payload.get("items") if isinstance(payload, dict) else (payload if isinstance(payload, list) else [])
            if not items:
                resumen = f"ClashKing battlelog (#{tag}): no hay batallas almacenadas en este momento."
            else:
                lineas = []
                for it in items[:6]:
                    if not isinstance(it, dict):
                        continue
                    est = it.get("stars", "?")
                    dest = it.get("destructionPercentage", "?")
                    dur = it.get("duration", 0)
                    mins, segs = divmod(int(dur), 60) if isinstance(dur, (int, float)) else (0, 0)
                    modo = it.get("battleType") or it.get("type") or it.get("warType") or ""
                    extra = f" [{modo}]" if modo else ""
                    lineas.append(f"• {est}⭐ ({dest}%) en {mins}m {segs}s{extra}")
                resumen = (
                    f"ClashKing battlelog (#{tag}) — {len(items)} registros guardados (mostrando {len(lineas)}):\n"
                    + ("\n".join(lineas) if lineas else "Sin detalle legible en los registros.")
                )
    except Exception as e:
        resumen = f"ClashKing battlelog (#{tag}): error al consultar ({str(e)[:80]})."

    if len(CLASHKING_CACHE) >= 8 and tag not in CLASHKING_CACHE:
        mas_viejo = min(CLASHKING_CACHE, key=lambda k: CLASHKING_CACHE[k][0])
        CLASHKING_CACHE.pop(mas_viejo, None)
    CLASHKING_CACHE[tag] = (ahora, resumen)
    return resumen

def _extraer_tags_coc(texto):
    tags = []
    for m in re.finditer(r"#([A-Za-z0-9]{4,12})", texto or ""):
        t = m.group(1).upper()
        if t not in tags:
            tags.append(t)
    for m in re.finditer(r"(?:\b(?:id|tag|clan|codigo)\s+)([A-Za-z0-9]{5,12})\b", texto or "", flags=re.IGNORECASE):
        t = m.group(1).upper()
        if any(c.isdigit() for c in t) and t not in tags:
            tags.append(t)
    return tags[:2]

def _detectar_unidades_en_pregunta(pregunta):
    q_work = f" {_norm(pregunta)} "
    pares = []
    for nombre_es, tipo, api_names, aliases in UNIDADES_NL:
        for al in aliases:
            pares.append((len(al), al, nombre_es, tipo, api_names))
    pares.sort(key=lambda x: x[0], reverse=True)

    encontradas = []
    vistos = set()
    for _, al, nombre_es, tipo, api_names in pares:
        patron = f" {al} "
        if patron in q_work and nombre_es not in vistos:
            encontradas.append((nombre_es, tipo, api_names))
            vistos.add(nombre_es)
            q_work = q_work.replace(patron, " ")
            if len(encontradas) >= 2:
                break
    return encontradas

def _perfil_compacto_jugador(miembro):
    tag = miembro.get("tag", "").replace("#", "")
    if not tag:
        return None
    res = consultar_api_coc(f"players/%23{tag}")
    if not res or res.status_code != 200:
        return None
    d = res.json()
    return {
        "name": d.get("name", miembro.get("name", "?")),
        "tag": d.get("tag", f"#{tag}"),
        "th": d.get("townHallLevel", miembro.get("townHallLevel", miembro.get("townhallLevel", "?"))),
        "troops": {
            t.get("name"): (t.get("level", 0), t.get("maxLevel", 0))
            for t in d.get("troops", [])
            if t.get("village") == "home" and not t.get("superTroopIsActive")
        },
        "super_troops": [
            t.get("name")
            for t in d.get("troops", [])
            if t.get("village") == "home" and t.get("superTroopIsActive")
        ],
        "heroes": {
            h.get("name"): (h.get("level", 0), h.get("maxLevel", 0))
            for h in d.get("heroes", [])
            if h.get("village") == "home"
        },
        "spells": {
            s.get("name"): (s.get("level", 0), s.get("maxLevel", 0))
            for s in d.get("spells", [])
            if s.get("village") == "home"
        }
    }

def _obtener_perfiles_clan_cached(cache_key, miembros):
    clave = cache_key.replace("#", "").upper().strip()
    ahora = time.time()
    cached = CLAN_PROFILES_CACHE.get(clave)
    if cached and (ahora - cached[0]) < 600:
        return cached[1]

    if not miembros:
        return []

    perfiles = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futuros = [executor.submit(_perfil_compacto_jugador, m) for m in miembros]
        for f in futuros:
            dato = f.result()
            if dato:
                perfiles.append(dato)

    if perfiles:
        if len(CLAN_PROFILES_CACHE) >= 5 and clave not in CLAN_PROFILES_CACHE:
            mas_viejo = min(CLAN_PROFILES_CACHE, key=lambda k: CLAN_PROFILES_CACHE[k][0])
            CLAN_PROFILES_CACHE.pop(mas_viejo, None)
        CLAN_PROFILES_CACHE[clave] = (ahora, perfiles)
    return perfiles

def _generar_ranking_unidad_para_ia(nombre_clan, tag_sin_hash, miembros, nombre_es, tipo, api_names, cache_suffix=""):
    cache_key = f"{tag_sin_hash}{cache_suffix}"
    perfiles = _obtener_perfiles_clan_cached(cache_key, miembros)
    if not perfiles:
        return f"RANKING {nombre_es} EN {nombre_clan}: No se pudieron consultar los perfiles del clan."

    clave = "troops" if tipo == "troop" else ("heroes" if tipo == "hero" else "spells")
    lista = []
    max_global = 0
    for p in perfiles:
        mapa = p.get(clave, {})
        nv = 0
        for api_n in api_names:
            if api_n in mapa:
                nv = max(nv, mapa[api_n][0])
                max_global = max(max_global, mapa[api_n][1])
        if nv > 0:
            lista.append((nv, p["name"], p["th"]))

    if not lista:
        return f"RANKING {nombre_es} EN {nombre_clan} (#{tag_sin_hash}): Ningún miembro tiene desbloqueada esta unidad."

    lista.sort(key=lambda x: (-x[0], x[1].lower()))
    mayor_nv = lista[0][0]
    por_nivel = {}
    for nv, nom, _ in lista:
        por_nivel.setdefault(nv, []).append(nom)

    lineas = [f"RANKING REAL DE {nombre_es.upper()} EN {nombre_clan} (#{tag_sin_hash}) (máximo del juego: Nv.{max_global or '?'} | mayor en el clan: Nv.{mayor_nv}):"]
    niveles_mostrar = sorted(por_nivel.keys(), reverse=True)[:4]
    for nv in niveles_mostrar:
        jugs = por_nivel[nv]
        lineas.append(f"  • Nivel {nv} ({len(jugs)}): {', '.join(jugs)}")
    restantes = len(perfiles) - sum(len(por_nivel[nv]) for nv in niveles_mostrar)
    if restantes > 0:
        lineas.append(f"  • ({restantes} miembros con nivel menor o sin desbloquear)")
    return "\n".join(lineas)

def _generar_ranking_heroes_general_para_ia(nombre_clan, tag_sin_hash, miembros, cache_suffix=""):
    perfiles = _obtener_perfiles_clan_cached(f"{tag_sin_hash}{cache_suffix}", miembros)
    if not perfiles:
        return None
    lista = []
    for p in perfiles:
        heroes = p.get("heroes", {})
        if not heroes:
            continue
        suma = sum(v[0] for v in heroes.values())
        det = ", ".join(f"{k} {v[0]}" for k, v in heroes.items())
        lista.append((suma, p["name"], p["th"], det))
    lista.sort(key=lambda x: (-x[0], x[1].lower()))
    lineas = [f"TOP HÉROES EN {nombre_clan} (#{tag_sin_hash}) (por suma total de niveles):"]
    for suma, nom, th, det in lista[:8]:
        lineas.append(f"  • {nom} (TH{th}) — Total {suma} niveles: {det}")
    return "\n".join(lineas)

def _generar_analisis_tactico_rival_para_ia(nombre_clan, tag_sin_hash, miembros, etiqueta_roster="Miembros del clan", cache_suffix=""):
    if not miembros:
        return None

    lista_escanear = miembros
    if len(miembros) > 30:
        lista_escanear = sorted(
            miembros,
            key=lambda m: (m.get("townHallLevel") or m.get("townhallLevel") or 0),
            reverse=True
        )[:30]
        etiqueta_roster = f"Top 30 TH más altos de {len(miembros)} miembros"

    perfiles = _obtener_perfiles_clan_cached(f"{tag_sin_hash}{cache_suffix}", lista_escanear)
    if not perfiles:
        return f"ANÁLISIS TÁCTICO DE {nombre_clan}: No se pudieron consultar los perfiles."

    total = len(perfiles)
    conteo_th = {}
    supertropas = {}
    maxeados_generales = 0
    todas_meta = [k for k, _ in TROPAS_META_AIRE + TROPAS_META_TIERRA]

    for p in perfiles:
        th = p.get("th", 0)
        conteo_th[th] = conteo_th.get(th, 0) + 1
        for st in p.get("super_troops", []):
            supertropas[st] = supertropas.get(st, 0) + 1
        tropas_p = p.get("troops", {})
        c_max = sum(
            1 for api_n in todas_meta
            if api_n in tropas_p and tropas_p[api_n][1] > 0 and tropas_p[api_n][0] >= tropas_p[api_n][1]
        )
        if c_max >= int(len(todas_meta) * 0.65):
            maxeados_generales += 1

    def _contar_grupo(grupo, campo="troops"):
        res = []
        for api_n, nom_es in grupo:
            niveles = []
            max_global = 0
            for p in perfiles:
                dato = p.get(campo, {}).get(api_n)
                if not dato or dato[0] <= 0 or dato[1] <= 0:
                    continue
                nv, mx = dato
                niveles.append(nv)
                if mx > max_global:
                    max_global = mx
            if not niveles or max_global <= 0:
                continue
            mayor_nv = max(niveles)
            al_max = sum(1 for nv in niveles if nv >= max_global)
            cerca_max = sum(1 for nv in niveles if (max_global - nv) == 1)
            en_mayor = sum(1 for nv in niveles if nv == mayor_nv)
            en_menos_1 = sum(1 for nv in niveles if nv == (mayor_nv - 1))
            en_top_clan = en_mayor + en_menos_1
            ratio = round(mayor_nv / max_global, 3)
            res.append((al_max, cerca_max, ratio, en_top_clan, mayor_nv, max_global, en_mayor, en_menos_1, nom_es))
        res.sort(key=lambda x: (x[0], x[1], x[2], x[3]), reverse=True)
        return res

    def _formatear_grupo(items, limite=6):
        partes = []
        for al_max, cerca_max, _, _, mayor_nv, max_global, en_mayor, en_menos_1, nom_es in items[:limite]:
            if al_max > 0:
                extra = f", {cerca_max} en Nv.{mayor_nv - 1}" if cerca_max > 0 else ""
                partes.append(f"{nom_es} [Nv.{mayor_nv}/{max_global}: {al_max} al máx{extra}]")
            else:
                extra = f", {en_menos_1} en Nv.{mayor_nv - 1}" if en_menos_1 > 0 else ""
                partes.append(f"{nom_es} [hasta Nv.{mayor_nv}/{max_global}: {en_mayor} en Nv.{mayor_nv}{extra}]")
        return ", ".join(partes)

    aire = _contar_grupo(TROPAS_META_AIRE, "troops")
    tierra = _contar_grupo(TROPAS_META_TIERRA, "troops")
    hechizos = _contar_grupo(HECHIZOS_META_CLAVE, "spells")

    th_str = ", ".join(f"TH{th}x{conteo_th[th]}" for th in sorted(conteo_th.keys(), reverse=True))
    st_orden = sorted(supertropas.items(), key=lambda x: x[1], reverse=True)
    st_str = ", ".join(f"{k} x{v}" for k, v in st_orden[:8]) if st_orden else "Ninguna activa en este momento"

    lineas = [
        f"ANÁLISIS TÁCTICO REAL DE TROPAS DE {nombre_clan} (#{tag_sin_hash}) [{etiqueta_roster} — {total} cuentas escaneadas]:",
        f"- Distribución TH escaneada: {th_str}",
        f"- Cuentas casi 100% maxeadas en tropas meta (máximo global): {maxeados_generales}/{total}",
        f"- Supertropas activas ahora mismo: {st_str}"
    ]

    if aire:
        lineas.append(f"- Tropas AÉREAS más altas: {_formatear_grupo(aire, 6)}")
    if tierra:
        lineas.append(f"- Tropas TERRESTRES más altas: {_formatear_grupo(tierra, 8)}")
    if hechizos:
        lineas.append(f"- Hechizos tácticos más altos: {_formatear_grupo(hechizos, 6)}")

    return "\n".join(lineas)

def _resumir_clan_para_ia(clan_data, etiqueta="CLAN"):
    miembros = clan_data.get("memberList", [])
    conteo_th = {}
    for m in miembros:
        th = m.get("townHallLevel", 0)
        conteo_th[th] = conteo_th.get(th, 0) + 1
    th_str = ", ".join(f"TH{th}x{conteo_th[th]}" for th in sorted(conteo_th.keys(), reverse=True))
    historial = (
        f"V:{clan_data.get('warWins', 0)} D:{clan_data.get('warLosses', 0)} E:{clan_data.get('warTies', 0)}"
        if clan_data.get("isWarLogPublic")
        else f"V:{clan_data.get('warWins', 0)} (derrotas ocultas)"
    )
    lista = ", ".join(f"{m.get('name')} (TH{m.get('townHallLevel', '?')}, don:{m.get('donations', 0)})" for m in miembros)
    return (
        f"{etiqueta} {clan_data.get('name', '?')} ({clan_data.get('tag', '')}): "
        f"Nv.{clan_data.get('clanLevel', '?')} | Liga: {clan_data.get('warLeague', {}).get('name', '?')} | "
        f"Racha: {clan_data.get('warWinStreak', 0)} | Guerras: {historial}\n"
        f"- Distribución TH ({len(miembros)} miembros): {th_str}\n"
        f"- Miembros: {lista}"
    )

def _buscar_miembros_en_texto(pregunta, miembros):
    q_esp = f" {_norm(pregunta)} "
    q_comp = q_esp.replace(" ", "")
    ignorar = {
        "clan", "luni", "cosmo", "nivel", "tiene", "como", "quien", "heroes", "heroe",
        "tropas", "tropa", "lista", "nuestro", "guerra", "liga", "tiempo", "clanes", "estrellas",
        "enemigo", "rival", "oponente", "dragon", "king", "queen", "dark", "lord", "master",
        "castillo", "castillos", "manana", "siguiente", "preparacion", "ataque", "atacan",
        "actual", "altas", "niveles", "entonces", "darme", "puedes", "clashking", "battlelog", "historial"
    }
    encontrados = []

    for m in miembros:
        m_esp = _norm(m.get("name", ""))
        m_comp = m_esp.replace(" ", "")
        if not m_comp:
            continue
        puntaje = 0
        if len(m_comp) >= 4 and m_comp in q_comp:
            puntaje = 100 + len(m_comp)
        else:
            for tok in m_esp.split():
                if len(tok) >= 4 and tok not in ignorar and f" {tok} " in q_esp:
                    puntaje = max(puntaje, 50 + len(tok))
        if puntaje > 0:
            encontrados.append((puntaje, m))

    encontrados.sort(key=lambda x: x[0], reverse=True)
    return [m for _, m in encontrados[:2]]

def _perfil_vivo(tag_sin_hash, incluir_battlelog=False):
    tag_limpio = tag_sin_hash.replace("#", "").upper().strip()
    res = consultar_api_coc(f"players/%23{tag_limpio}")
    if not res or res.status_code != 200:
        return None
    d = res.json()

    heroes = []
    for h in d.get("heroes", []):
        if h.get("village") != "home":
            continue
        eq = ", ".join(f"{e.get('name')} Nv.{e.get('level')}" for e in h.get("equipment", []))
        heroes.append(f"{h.get('name')} Nv.{h.get('level')}" + (f" [{eq}]" if eq else ""))

    tropas_home = [t for t in d.get("troops", []) if t.get("village") == "home"]
    supertropas = [t.get("name") for t in tropas_home if t.get("superTroopIsActive")]
    tropas = [f"{t.get('name')} Nv.{t.get('level')}" for t in tropas_home if not t.get("superTroopIsActive")]
    hechizos = [f"{s.get('name')} Nv.{s.get('level')}" for s in d.get("spells", []) if s.get("village") == "home"]

    clan_j = d.get("clan", {}).get("name", "Sin clan")
    tag_real = d.get("tag", f"#{tag_limpio}").replace("#", "").upper()
    st_linea = f"\n- Supertropas activas: {', '.join(supertropas)}" if supertropas else ""
    ck_linea = f"\n- {_consultar_clashking_battlelog(tag_real)}" if incluir_battlelog else ""
    return (
        f"PERFIL DE {d.get('name')} ({d.get('tag', '')}, Clan: {clan_j}, TH{d.get('townHallLevel')}, {d.get('trophies', 0)} copas, {d.get('warStars', 0)}⭐ guerra):\n"
        f"- Héroes: {' | '.join(heroes) if heroes else 'Ninguno'}{st_linea}{ck_linea}\n"
        f"- Tropas/Asedios/Mascotas: {', '.join(tropas)}\n"
        f"- Hechizos: {', '.join(hechizos)}"
    )

# ==========================================
# 🧠 EVALUACIÓN MATEMÁTICA Y TÁCTICA DE BATALLA
# ==========================================

def evaluar_situacion_batalla(guerra):
    """
    Calcula exactamente si Luni tiene pleno, cuántas estrellas reales se pueden ganar
    con los ataques pendientes (acotado por los huecos en cada aldea enemiga),
    cuántas estrellas puede alcanzar el rival, y si conviene enviar recordatorios.
    """
    mi_clan, rival = guerra.get("clan", {}), guerra.get("opponent", {})
    es_cwl = guerra.get("isCWL", False)
    ataques_permitidos = 1 if es_cwl else guerra.get("attacksPerMember", 2)

    miembros_luni = mi_clan.get("members", []) or []
    miembros_rival = rival.get("members", []) or []
    team_size = guerra.get("teamSize") or len(miembros_luni) or len(miembros_rival)
    max_estrellas = team_size * 3

    e_luni = mi_clan.get("stars", 0) or 0
    e_rival = rival.get("stars", 0) or 0
    d_luni = float(mi_clan.get("destructionPercentage", 0) or 0)
    d_rival = float(rival.get("destructionPercentage", 0) or 0)

    pendientes = []
    ataques_restantes_luni = 0
    for m in sorted(miembros_luni, key=lambda x: x.get("mapPosition", 999)):
        faltan = max(0, ataques_permitidos - len(m.get("attacks") or []))
        if faltan > 0:
            pendientes.append((m, faltan))
            ataques_restantes_luni += faltan

    ataques_restantes_rival = sum(
        max(0, ataques_permitidos - len(r.get("attacks") or []))
        for r in miembros_rival
    )

    # Huecos reales en aldeas enemigas (ordenados de mayor a menor ganancia posible por ataque)
    huecos_rival = sorted(
        [max(0, 3 - (r.get("bestOpponentAttack") or {}).get("stars", 0)) for r in miembros_rival],
        reverse=True
    )
    ganables_luni = sum(huecos_rival[:ataques_restantes_luni]) if ataques_restantes_luni > 0 else 0
    if max_estrellas > 0:
        ganables_luni = min(ganables_luni, max(0, max_estrellas - e_luni))
    max_posible_luni = e_luni + ganables_luni

    # Huecos reales en aldeas de Luni (cuántas estrellas puede aún sacar el rival)
    huecos_luni = sorted(
        [max(0, 3 - (m.get("bestOpponentAttack") or {}).get("stars", 0)) for m in miembros_luni],
        reverse=True
    )
    ganables_rival = sum(huecos_luni[:ataques_restantes_rival]) if ataques_restantes_rival > 0 else 0
    if max_estrellas > 0:
        ganables_rival = min(ganables_rival, max(0, max_estrellas - e_rival))
    max_posible_rival = e_rival + ganables_rival

    es_pleno = (max_estrellas > 0 and e_luni >= max_estrellas)
    rival_puede_igualar_o_superar = max_posible_rival >= e_luni
    puede_ganar_estrellas = max_posible_luni > e_rival
    puede_empatar_estrellas = max_posible_luni == e_rival

    if es_pleno:
        estado = "pleno"
        debe_avisar = False
        resumen = f"🌟 ¡Guerra plena! ({e_luni}/{max_estrellas}⭐). Los ataques restantes ya no cambian las estrellas."
    elif ataques_restantes_luni == 0:
        estado = "sin_pendientes"
        debe_avisar = False
        resumen = "✅ Todo el clan ya completó sus ataques."
    elif ganables_luni == 0:
        estado = "sin_ganancia"
        debe_avisar = False
        resumen = "ℹ️ No quedan estrellas por sumar en el mapa enemigo."
    elif e_luni < e_rival:
        if puede_ganar_estrellas:
            estado = "remontable"
            debe_avisar = True
            resumen = f"🔥 ¡Se puede remontar! Hasta +{ganables_luni}⭐ disponibles (máx {max_posible_luni}⭐ vs {e_rival}⭐ actuales del rival)."
        elif puede_empatar_estrellas:
            estado = "empatable"
            debe_avisar = True
            resumen = f"⚖️ ¡Se puede empatar por estrellas! Máx {max_posible_luni}⭐ (se definiría por % de destrucción)."
        else:
            estado = "perdida_matematica"
            if es_cwl:
                debe_avisar = True
                resumen = (
                    f"📊 Ya no alcanza para ganar el día (máx {max_posible_luni}⭐ vs {e_rival}⭐), "
                    f"pero aún hay +{ganables_luni}⭐ en juego que suman para la tabla de la Liga."
                )
            else:
                debe_avisar = False
                resumen = (
                    f"📉 Matemáticamente ya no alcanza para empatar ni dar vuelta "
                    f"(máx {max_posible_luni}⭐ vs {e_rival}⭐ del rival)."
                )
    elif e_luni == e_rival:
        estado = "empate_en_juego"
        debe_avisar = True
        resumen = f"⚖️ ¡Empate en vivo ({e_luni}⭐)! Cada estrella decide (hasta +{ganables_luni}⭐ disponibles)."
    else:  # e_luni > e_rival
        if rival_puede_igualar_o_superar:
            estado = "ventaja_en_riesgo"
            debe_avisar = True
            resumen = (
                f"🛡️ Vamos arriba ({e_luni}⭐ vs {e_rival}⭐), pero el rival aún puede llegar a {max_posible_rival}⭐ "
                f"({ataques_restantes_rival} atq rival). Podemos asegurar hasta +{ganables_luni}⭐."
            )
        elif es_cwl:
            estado = "ventaja_asegurada_cwl"
            debe_avisar = True
            resumen = (
                f"🏆 Día asegurado por estrellas ({e_luni}⭐ vs máx {max_posible_rival}⭐ rival), "
                f"pero aún hay +{ganables_luni}⭐ disponibles para la tabla de la Liga."
            )
        else:
            estado = "victoria_asegurada"
            debe_avisar = False
            resumen = f"✅ Victoria matemática asegurada por estrellas ({e_luni}⭐ vs máx {max_posible_rival}⭐ rival)."

    return {
        "es_cwl": es_cwl,
        "ataques_permitidos": ataques_permitidos,
        "team_size": team_size,
        "max_estrellas": max_estrellas,
        "e_luni": e_luni,
        "e_rival": e_rival,
        "d_luni": d_luni,
        "d_rival": d_rival,
        "pendientes": pendientes,
        "ataques_restantes_luni": ataques_restantes_luni,
        "ataques_restantes_rival": ataques_restantes_rival,
        "ganables_luni": ganables_luni,
        "ganables_rival": ganables_rival,
        "max_posible_luni": max_posible_luni,
        "max_posible_rival": max_posible_rival,
        "es_pleno": es_pleno,
        "debe_avisar": debe_avisar,
        "estado": estado,
        "resumen": resumen,
    }

def _construir_contexto_batalla_y_cwl(incluir_clanes_cwl=False):
    bloques = []
    guerra_normal = obtener_guerra_normal()

    # MODO A: Guerra Normal
    if guerra_normal:
        estado = guerra_normal.get("state")
        mc, rv = guerra_normal.get("clan", {}), guerra_normal.get("opponent", {})
        atq_perm = guerra_normal.get("attacksPerMember", 2)

        tiempo_txt = (
            f"Comienza en {calcular_tiempo(guerra_normal.get('startTime'))}" if estado == "preparation"
            else f"Termina en {calcular_tiempo(guerra_normal.get('endTime'))}" if estado == "inWar"
            else "Batalla terminada"
        )

        lineas = [
            f"GUERRA NORMAL ({estado}) — {tiempo_txt}:",
            f"- Marcador: {mc.get('name', 'Luni')} {mc.get('stars', 0)}⭐ ({mc.get('destructionPercentage', 0):.2f}%) vs {rv.get('name', 'Rival')} ({rv.get('tag', '')}) {rv.get('stars', 0)}⭐ ({rv.get('destructionPercentage', 0):.2f}%)",
            f"- Balance TH alineados:\n{generar_analisis_th(mc, rv)}"
        ]

        if estado in ("inWar", "warEnded"):
            ev = evaluar_situacion_batalla(guerra_normal)
            lineas.append(
                f"- SITUACIÓN TÁCTICA Y MATEMÁTICA: {ev['resumen']}\n"
                f"  • Pleno Luni: {'SÍ' if ev['es_pleno'] else 'NO'} ({ev['e_luni']}/{ev['max_estrellas']}⭐)\n"
                f"  • Luni: {ev['ataques_restantes_luni']} atq pendientes, puede sumar hasta +{ev['ganables_luni']}⭐ (máx {ev['max_posible_luni']}⭐)\n"
                f"  • Rival: {ev['ataques_restantes_rival']} atq pendientes, puede sumar hasta +{ev['ganables_rival']}⭐ (máx {ev['max_posible_rival']}⭐)"
            )
            pendientes = []
            detalle_jug = []
            for m in sorted(mc.get("members", []), key=lambda x: x.get("mapPosition", 999)):
                atqs = m.get("attacks", [])
                faltan = atq_perm - len(atqs)
                if faltan > 0:
                    pendientes.append(f"#{m.get('mapPosition')} {m.get('name')} ({faltan} atq)")
                if atqs:
                    det = ", ".join(f"{a.get('stars', 0)}⭐({formatear_porcentaje(a.get('destructionPercentage', 0))})" for a in atqs)
                    detalle_jug.append(f"  • #{m.get('mapPosition')} {m.get('name')} (TH{m.get('townhallLevel', '?')}): {det}")
            lineas.append("- Faltan por atacar: " + (", ".join(pendientes) if pendientes else "Ninguno, todos atacaron"))
            if detalle_jug:
                lineas.append("- Ataques realizados:\n" + "\n".join(detalle_jug))

        bloques.append("\n".join(lineas))
        return bloques

    # MODO B: Liga de Guerras (CWL)
    guerras_cwl, season, estado_liga, total_rondas = obtener_todas_guerras_cwl()
    if not guerras_cwl:
        bloques.append("BATALLA ACTUAL: Luni no está en guerra normal ni en CWL en este momento.")
        return bloques

    en_guerra = [g for g in guerras_cwl if g.get("state") == "inWar"]
    en_prep = [g for g in guerras_cwl if g.get("state") == "preparation"]
    activa = en_guerra[-1] if en_guerra else (en_prep[0] if en_prep else guerras_cwl[-1])

    mc, rv = activa.get("clan", {}), activa.get("opponent", {})
    dia_actual = activa.get("diaCWL", "?")
    estado_act = activa.get("state")
    tiempo_dia = (
        f"Comienza en {calcular_tiempo(activa.get('startTime'))}" if estado_act == "preparation"
        else f"Termina en {calcular_tiempo(activa.get('endTime'))}" if estado_act == "inWar"
        else "Día terminado"
    )
    dias_restantes_despues = max(0, total_rondas - (dia_actual if isinstance(dia_actual, int) else 0))
    record = generar_record_cwl_linea(guerras_cwl)

    estrellas_ataque_cwl = sum(g.get("clan", {}).get("stars", 0) for g in guerras_cwl if g.get("state") in ("inWar", "warEnded"))
    victorias_cwl = sum(
        1 for g in guerras_cwl
        if g.get("state") == "warEnded" and evaluar_resultado_guerra(g.get("clan", {}), g.get("opponent", {}))[0] == "win"
    )
    bonus_victorias_cwl = victorias_cwl * 10

    lineas_cwl = [
        f"LIGA CWL (Temporada {season} — Estado liga: {estado_liga} — Día actual: {dia_actual} de {total_rondas} — Estado del día: {estado_act}):",
        f"- Tiempo del Día {dia_actual}: {tiempo_dia} (quedan {dias_restantes_despues} días completos adicionales después de esta ronda para cerrar toda la CWL)",
        f"- Puntos CWL de Luni (estrellas ataque + bonus victorias cerradas): {estrellas_ataque_cwl}⭐ + {bonus_victorias_cwl}⭐ bonus = {estrellas_ataque_cwl + bonus_victorias_cwl}⭐",
        f"- Marcador Día {dia_actual}: {mc.get('name', 'Luni')} {mc.get('stars', 0)}⭐ ({mc.get('destructionPercentage', 0):.2f}%) vs {rv.get('name', 'Rival')} ({rv.get('tag', '')}) {rv.get('stars', 0)}⭐ ({rv.get('destructionPercentage', 0):.2f}%)"
    ]
    if record:
        lineas_cwl.append(f"- {record}")

    dias_resumen = []
    for g in guerras_cwl:
        g_mc, g_rv = g.get("clan", {}), g.get("opponent", {})
        dias_resumen.append(
            f"  • Día {g.get('diaCWL')}: vs {g_rv.get('name', 'Rival')} ({g_rv.get('tag', '')}) [{g.get('state')}] -> {g_mc.get('stars', 0)}⭐ ({g_mc.get('destructionPercentage', 0):.1f}%) vs {g_rv.get('stars', 0)}⭐ ({g_rv.get('destructionPercentage', 0):.1f}%)"
        )
    lineas_cwl.append("- Jornadas de Luni:\n" + "\n".join(dias_resumen))
    lineas_cwl.append(f"- Balance TH alineados hoy (Día {dia_actual}):\n{generar_analisis_th(mc, rv)}")

    if en_prep and en_prep[0] is not activa:
        p_war = en_prep[0]
        p_mc, p_rv = p_war.get("clan", {}), p_war.get("opponent", {})
        lineas_cwl.append(
            f"- PRÓXIMA JORNADA EN PREPARACIÓN (Día {p_war.get('diaCWL', '?')} — Comienza en {calcular_tiempo(p_war.get('startTime'))}):\n"
            f"  Rival de mañana: {p_rv.get('name', 'Rival')} ({p_rv.get('tag', '')})\n"
            f"  Balance TH alineados Día {p_war.get('diaCWL', '?')}:\n{generar_analisis_th(p_mc, p_rv)}"
        )

    if estado_act == "inWar":
        ev = evaluar_situacion_batalla(activa)
        lineas_cwl.append(
            f"- SITUACIÓN TÁCTICA Y MATEMÁTICA HOY (Día {dia_actual}): {ev['resumen']}\n"
            f"  • Pleno Luni hoy: {'SÍ' if ev['es_pleno'] else 'NO'} ({ev['e_luni']}/{ev['max_estrellas']}⭐)\n"
            f"  • Luni hoy: {ev['ataques_restantes_luni']} atq pendientes, puede sumar hasta +{ev['ganables_luni']}⭐ (máx {ev['max_posible_luni']}⭐)\n"
            f"  • Rival hoy: {ev['ataques_restantes_rival']} atq pendientes, puede sumar hasta +{ev['ganables_rival']}⭐ (máx {ev['max_posible_rival']}⭐)"
        )
        pendientes = [
            f"#{m.get('mapPosition')} {m.get('name')}"
            for m in sorted(mc.get("members", []), key=lambda x: x.get("mapPosition", 999))
            if len(m.get("attacks", [])) == 0
        ]
        lineas_cwl.append("- Faltan por atacar hoy: " + (", ".join(pendientes) if pendientes else "Ninguno, todos atacaron"))

        por_limpiar = []
        for r in sorted(rv.get("members", []), key=lambda x: x.get("mapPosition", 999)):
            best = r.get("bestOpponentAttack")
            if not best:
                por_limpiar.append(f"#{r.get('mapPosition')}(TH{r.get('townhallLevel','?')}):0⭐")
            elif best.get("stars", 0) < 3:
                por_limpiar.append(f"#{r.get('mapPosition')}(TH{r.get('townhallLevel','?')}):{best.get('stars')}⭐({formatear_porcentaje(best.get('destructionPercentage', 0))})")
        lineas_cwl.append("- Aldeas enemigas sin 3⭐ hoy: " + (", ".join(por_limpiar) if por_limpiar else "Ninguna, pleno total"))

    jugadores_cwl = {}
    for g in guerras_cwl:
        if g.get("state") not in ("inWar", "warEnded"):
            continue
        dia = g.get("diaCWL", "?")
        for m in g.get("clan", {}).get("members", []):
            tag = m.get("tag")
            if not tag:
                continue
            if tag not in jugadores_cwl:
                jugadores_cwl[tag] = {
                    "nombre": m.get("name", "?"),
                    "th": m.get("townhallLevel", "?"),
                    "estrellas": 0,
                    "dest": 0.0,
                    "atqs": 0,
                    "alineado": 0,
                    "plenos": 0,
                    "no_atacados": 0,
                    "dias": []
                }
            j = jugadores_cwl[tag]
            j["nombre"] = m.get("name", j["nombre"])
            j["alineado"] += 1
            atqs = m.get("attacks", [])
            if atqs:
                a = atqs[0]
                est = a.get("stars", 0)
                dst = a.get("destructionPercentage", 0)
                j["estrellas"] += est
                j["dest"] += dst
                j["atqs"] += 1
                if est == 3:
                    j["plenos"] += 1
                j["dias"].append(f"D{dia}:{est}⭐({formatear_porcentaje(dst)})")
            else:
                j["no_atacados"] += 1
                j["dias"].append(f"D{dia}:sin atacar")

    if jugadores_cwl:
        ordenados = sorted(jugadores_cwl.values(), key=lambda x: (x["estrellas"], x["dest"]), reverse=True)
        det_jug = []
        for j in ordenados:
            prom = (j["estrellas"] / j["atqs"]) if j["atqs"] > 0 else 0.0
            det_jug.append(
                f"  • {j['nombre']} (TH{j['th']}): {j['estrellas']}⭐ total (prom {prom:.2f}⭐/atq, {j['plenos']} plenos), "
                f"{formatear_porcentaje(j['dest'])} dest [{j['atqs']}/{j['alineado']} atq, {j['no_atacados']} sin atacar] -> {', '.join(j['dias'])}"
            )
        lineas_cwl.append("- RENDIMIENTO Y EFICIENCIA POR JUGADOR EN ESTA CWL (para evaluar bonos):\n" + "\n".join(det_jug))

    bloques.append("\n".join(lineas_cwl))

    if incluir_clanes_cwl:
        grupo = _obtener_grupo_cwl_cached()
        if grupo and grupo.get("clans"):
            estado_por_tag = {}
            for g in guerras_cwl:
                otag = g.get("opponent", {}).get("tag")
                if otag:
                    est_map = {"warEnded": "Ya enfrentado", "inWar": "En combate", "preparation": "Próximo rival (Prep)"}
                    estado_por_tag[otag] = f"{est_map.get(g.get('state'), g.get('state'))} Día {g.get('diaCWL')}"

            mi_tag = f"#{TAG_CLAN}"
            clanes_txt = ["LOS 8 CLANES DEL GRUPO CWL Y SUS AYUNTAMIENTOS (TH):"]
            for c in grupo.get("clans", []):
                ctag = c.get("tag", "")
                etiqueta = "NUESTRO CLAN" if ctag == mi_tag else estado_por_tag.get(ctag, "Pendiente por enfrentar")
                miembros_c = c.get("members", [])
                conteo_th = {}
                for m in miembros_c:
                    th = m.get("townHallLevel") or m.get("townhallLevel") or 0
                    conteo_th[th] = conteo_th.get(th, 0) + 1
                th_str = ", ".join(f"TH{th}x{conteo_th[th]}" for th in sorted(conteo_th.keys(), reverse=True))
                clanes_txt.append(f"  • {c.get('name', '?')} ({ctag}, Nv.{c.get('clanLevel', '?')}, {len(miembros_c)} inscritos) [{etiqueta}]: {th_str}")
            bloques.append("\n".join(clanes_txt))

    return bloques

def cmd_cosmo(texto_original, chat_id="default"):
    pregunta = texto_original[6:].strip()
    if not pregunta:
        pregunta = "Preséntate brevemente como Cosmo, el bot del clan Luni, y menciona tus comandos."

    q_norm = _norm(pregunta)
    if q_norm in ("olvidar", "reset", "borrar memoria", "limpiar memoria"):
        HISTORIAL_COSMO.pop(chat_id or "default", None)
        return "🔭 *Cosmo:*\nMemoria de conversación borrada."

    historial, ultimo_user_msg = _obtener_historial_cosmo(chat_id)
    q_tokens = set(q_norm.split())
    pide_battlelog = any(
        p in q_norm for p in ("clashking", "clash king", "battlelog", "historial", "batallas", "ultimos ataques", "ataques previos")
    )

    pistas_seguimiento = (
        "equivoc", "error", "corrig", "revisa", "verifica", "seguro", "mal",
        "y sus", "y su", "y los", "y las", "y el", "y la", "y de", "y en",
        "ese", "esa", "esos", "esas", "ellos", "tambien", "entonces", "ademas", "pero",
        "del dia actual", "las de hoy", "los de hoy", "de hoy", "de manana"
    )
    es_seguimiento = bool(ultimo_user_msg) and (
        len(q_tokens) <= 8 or any(p in q_norm for p in pistas_seguimiento)
    )
    texto_deteccion = f"{ultimo_user_msg} {pregunta}" if es_seguimiento else pregunta
    q_det_norm = _norm(texto_deteccion)
    q_det_tokens = set(q_det_norm.split())

    bloques = []

    clan_luni, err_coc = _obtener_clan_cached()
    if clan_luni:
        bloques.append(_resumir_clan_para_ia(clan_luni, etiqueta="NUESTRO CLAN"))
    elif err_coc:
        bloques.append(f"AVISO API SUPERCELL: No se pudo leer Luni ({err_coc}). Si es 403, falta actualizar !token.")

    clan_objetivo_data = clan_luni
    clan_objetivo_tag = TAG_CLAN
    clan_objetivo_nombre = clan_luni.get("name", "Luni") if clan_luni else "Luni"
    miembros_objetivo_scouting = clan_luni.get("memberList", []) if clan_luni else []
    etiqueta_scouting = "Miembros de Luni"
    cache_suffix_scouting = ""

    tags_detectados = _extraer_tags_coc(pregunta)
    if not tags_detectados and es_seguimiento:
        tags_detectados = _extraer_tags_coc(ultimo_user_msg)

    for tag in tags_detectados:
        if tag == TAG_CLAN:
            continue
        c_ext, err_ext = _obtener_clan_por_tag_cached(tag)
        if c_ext:
            bloques.append(_resumir_clan_para_ia(c_ext, etiqueta="CLAN CONSULTADO POR ID"))
            clan_objetivo_data = c_ext
            clan_objetivo_tag = tag
            clan_objetivo_nombre = c_ext.get("name", f"#{tag}")
            miembros_objetivo_scouting = c_ext.get("memberList", [])
            etiqueta_scouting = "Miembros del clan"
            cache_suffix_scouting = ""
        else:
            p_ext = _perfil_vivo(tag, incluir_battlelog=pide_battlelog)
            if p_ext:
                bloques.append(p_ext)
            else:
                bloques.append(f"AVISO CONSULTA #{tag}: No se encontró clan ni jugador con esa etiqueta ({err_ext}).")

    pide_hoy = any(f in q_norm for f in ("hoy", "dia actual", "actual", "ahora", "en curso", "esta guerra", "este dia"))
    m_dia = re.search(r"\b(?:dia|jornada|ronda)\s+(\d)\b", q_norm)
    dia_especifico = int(m_dia.group(1)) if m_dia else None

    frases_manana = (
        "manana", "dia siguiente", "siguiente dia", "proximo dia",
        "proxima guerra", "proximo rival", "siguiente rival", "proximo clan",
        "siguiente clan", "en preparacion", "preparacion", "proximo enfrentamiento"
    )
    pide_manana = any(f in q_norm for f in frases_manana)

    if es_seguimiento and not pide_hoy and not dia_especifico and not pide_manana:
        m_dia_prev = re.search(r"\b(?:dia|jornada|ronda)\s+(\d)\b", _norm(ultimo_user_msg))
        if m_dia_prev:
            dia_especifico = int(m_dia_prev.group(1))
        elif any(f in _norm(ultimo_user_msg) for f in frases_manana):
            pide_manana = True

    menciona_rival = bool(
        q_det_tokens & {"enemigo", "enemigos", "rival", "rivales", "oponente", "oponentes", "contrario"}
    )

    def _seleccionar_rival_de_guerra(guerra_obj, etiqueta_prefix, cache_suf):
        nonlocal clan_objetivo_data, clan_objetivo_tag, clan_objetivo_nombre
        nonlocal miembros_objetivo_scouting, etiqueta_scouting, cache_suffix_scouting
        rv = guerra_obj.get("opponent", {})
        rv_tag = rv.get("tag", "").replace("#", "").upper()
        if not rv_tag:
            return []
        c_rv, _ = _obtener_clan_por_tag_cached(rv_tag)
        if c_rv:
            bloques.append(_resumir_clan_para_ia(c_rv, etiqueta=etiqueta_prefix))
            clan_objetivo_data = c_rv
        clan_objetivo_tag = rv_tag
        clan_objetivo_nombre = rv.get("name", c_rv.get("name", "Rival") if c_rv else "Rival")
        rv_alineados = rv.get("members", [])
        if rv_alineados:
            miembros_objetivo_scouting = rv_alineados
            etiqueta_scouting = f"Alineados ({etiqueta_prefix})"
            cache_suffix_scouting = cache_suf
        elif c_rv:
            miembros_objetivo_scouting = c_rv.get("memberList", [])
            etiqueta_scouting = f"Miembros ({etiqueta_prefix})"
            cache_suffix_scouting = ""
        return rv_alineados

    if clan_objetivo_tag == TAG_CLAN and dia_especifico:
        g_dia = _obtener_guerra_cwl_por_dia(dia_especifico)
        if g_dia:
            est_d = g_dia.get("state", "")
            _seleccionar_rival_de_guerra(
                g_dia,
                f"CLAN RIVAL DEL DÍA {dia_especifico} CWL ({est_d})",
                f"_CWL_D{dia_especifico}"
            )
        else:
            bloques.append(f"AVISO DÍA {dia_especifico}: Ese día de la CWL todavía no está sorteado/disponible en la API de Supercell.")

    if clan_objetivo_tag == TAG_CLAN and pide_manana:
        g_prep = _obtener_guerra_preparacion()
        if g_prep:
            dia_p = g_prep.get("diaCWL", "?")
            etq_dia = f"CLAN RIVAL DEL DÍA {dia_p} CWL (EN PREPARACIÓN)" if g_prep.get("isCWL") else "CLAN RIVAL EN PREPARACIÓN"
            _seleccionar_rival_de_guerra(g_prep, etq_dia, f"_PREP_{dia_p}")
        else:
            bloques.append("AVISO PREPARACIÓN: Actualmente no hay ninguna guerra ni jornada siguiente de CWL en fase de preparación.")

    if clan_objetivo_tag == TAG_CLAN:
        grupo_cwl = _obtener_grupo_cwl_cached()
        if grupo_cwl and grupo_cwl.get("clans"):
            q_esp = f" {q_det_norm} "
            for c in grupo_cwl.get("clans", []):
                ctag = c.get("tag", "").replace("#", "").upper()
                cnom_norm = _norm(c.get("name", ""))
                if ctag and ctag != TAG_CLAN and len(cnom_norm) >= 4 and f" {cnom_norm} " in q_esp:
                    c_ext, _ = _obtener_clan_por_tag_cached(ctag)
                    if c_ext:
                        bloques.append(_resumir_clan_para_ia(c_ext, etiqueta="CLAN RIVAL DE CWL"))
                        clan_objetivo_data = c_ext
                        clan_objetivo_tag = ctag
                        clan_objetivo_nombre = c_ext.get("name", c.get("name", "?"))
                        miembros_objetivo_scouting = c.get("members", []) or c_ext.get("memberList", [])
                        etiqueta_scouting = "Inscritos en CWL del clan"
                        cache_suffix_scouting = "_CWL"
                    break

    if clan_objetivo_tag == TAG_CLAN and menciona_rival:
        g_act = obtener_datos_guerra()
        if g_act.get("state") != "notInWar":
            rv_alineados = _seleccionar_rival_de_guerra(
                g_act,
                "CLAN ENEMIGO ACTUAL",
                f"_WAR_{g_act.get('diaCWL', 'N')}"
            )
            pos_match = re.search(r"(?:#|numero\s+|puesto\s+|top\s+|al\s+|el\s+)(\d{1,2})\b", q_norm if "#" not in pregunta else pregunta.lower())
            if pos_match and rv_alineados:
                pos_buscada = int(pos_match.group(1))
                rv_m = next((m for m in rv_alineados if m.get("mapPosition") == pos_buscada), None)
                if rv_m:
                    perfil_rv = _perfil_vivo(rv_m.get("tag", "").replace("#", ""), incluir_battlelog=pide_battlelog)
                    if perfil_rv:
                        bloques.append(f"(POSICIÓN #{pos_buscada} DEL CLAN ENEMIGO)\n{perfil_rv}")

    jugadores_cargados = set()
    for fuente_clan in [clan_objetivo_data, clan_luni]:
        if not fuente_clan:
            continue
        miembros_f = fuente_clan.get("memberList", [])
        for m in _buscar_miembros_en_texto(texto_deteccion, miembros_f):
            mtag = m.get("tag", "").replace("#", "").upper()
            if mtag and mtag not in jugadores_cargados:
                perfil = _perfil_vivo(mtag, incluir_battlelog=pide_battlelog)
                if perfil:
                    bloques.append(perfil)
                    jugadores_cargados.add(mtag)

    if pide_battlelog:
        g_spot = _obtener_guerra_preparacion() or obtener_datos_guerra()
        if g_spot and g_spot.get("state") != "notInWar":
            rv_spot = g_spot.get("opponent", {}).get("members", [])
            pos_m = re.search(r"(?:#|numero\s+|puesto\s+|top\s+|al\s+|el\s+)(\d{1,2})\b", q_norm if "#" not in pregunta else pregunta.lower())
            if pos_m and rv_spot:
                pos_b = int(pos_m.group(1))
                rv_m = next((m for m in rv_spot if m.get("mapPosition") == pos_b), None)
                if rv_m:
                    mtag = rv_m.get("tag", "").replace("#", "").upper()
                    if mtag and mtag not in jugadores_cargados:
                        perfil = _perfil_vivo(mtag, incluir_battlelog=True)
                        if perfil:
                            bloques.append(perfil)
                            jugadores_cargados.add(mtag)

    unidades = _detectar_unidades_en_pregunta(pregunta)
    if not unidades and es_seguimiento:
        unidades = _detectar_unidades_en_pregunta(ultimo_user_msg)

    es_pregunta_ranking_clan = (
        not jugadores_cargados
        or any(w in q_det_norm for w in ("quien", "quienes", "mas nivel", "mas alto", "mas alta", "mejor", "mejores", "top", "ranking", "del clan", "tienen", "niveles", "en el clan"))
    )
    miembros_obj = clan_objetivo_data.get("memberList", []) if clan_objetivo_data else miembros_objetivo_scouting

    if unidades and miembros_obj and es_pregunta_ranking_clan:
        for nombre_es, tipo, api_names in unidades:
            bloques.append(
                _generar_ranking_unidad_para_ia(
                    clan_objetivo_nombre, clan_objetivo_tag, miembros_obj, nombre_es, tipo, api_names
                )
            )
    elif not unidades and miembros_obj and ("heroes" in q_tokens or "heroe" in q_tokens) and es_pregunta_ranking_clan:
        rank_h = _generar_ranking_heroes_general_para_ia(clan_objetivo_nombre, clan_objetivo_tag, miembros_obj)
        if rank_h:
            bloques.append(rank_h)

    pistas_tacticas = (
        "castillo", "castillos", "rellen", "defensa", "defensas", "con que atac", "como atac",
        "suelen atac", "van a atac", "estrategia", "estilo", "consejo", "recomend", "deduc",
        "supertropa", "supertropas", "al maximo", "al minimo", "que tropas", "niveles de tropas",
        "nivel de tropas", "tropas mas", "tropa mas", "tropas del", "las tropas", "sus tropas",
        "analiza", "scoute", "predic", "que poner en", "que donar"
    )
    pide_analisis_tactico = (
        any(p in q_norm for p in pistas_tacticas)
        or (es_seguimiento and any(p in q_det_norm for p in pistas_tacticas))
        or (clan_objetivo_tag != TAG_CLAN and not unidades and bool(q_det_tokens & {"tropa", "tropas"}))
    )

    if pide_analisis_tactico:
        if clan_objetivo_tag == TAG_CLAN and any(p in q_det_norm for p in ("castillo", "castillos", "rellen", "defensa", "defensas", "van a atac", "como atac", "con que atac")):
            g_auto = _obtener_guerra_preparacion() or obtener_datos_guerra()
            if g_auto and g_auto.get("state") != "notInWar":
                etq_st = "en preparación" if g_auto.get("state") == "preparation" else "actual"
                _seleccionar_rival_de_guerra(
                    g_auto,
                    f"Rival {etq_st}",
                    f"_AUTO_{g_auto.get('state')}_{g_auto.get('diaCWL', 'N')}"
                )

        if miembros_objetivo_scouting:
            analisis_tac = _generar_analisis_tactico_rival_para_ia(
                clan_objetivo_nombre,
                clan_objetivo_tag,
                miembros_objetivo_scouting,
                etiqueta_roster=etiqueta_scouting,
                cache_suffix=cache_suffix_scouting
            )
            if analisis_tac:
                bloques.append(analisis_tac)

    palabras_batalla = (
        "guerra", "cwl", "liga", "ligas", "rival", "rivales", "enemigo", "enemigos", "ataque", "ataques", "atacar", "atacado",
        "falta", "faltan", "pendiente", "marcador", "estrella", "estrellas", "tiempo", "time",
        "hora", "horas", "termina", "queda", "quedan", "dia", "dias", "podio", "mvp", "limpieza",
        "resultado", "resultados", "manco", "mejor", "peor", "ganando", "perdiendo", "vamos",
        "clanes", "enfrent", "grupo", "oponente", "th", "ths", "ayuntamiento", "tabla", "ronda",
        "manana", "siguiente", "preparacion", "castillo", "castillos", "hoy", "actual",
        "pleno", "remontar", "remonta", "empate", "empatar", "desempate", "alcanza", "bono", "bonos",
        "medalla", "medallas", "ascenso", "descenso", "subir", "bajar", "posicion", "posiciones",
        "promedio", "eficiencia", "competitivo", "esports", "espejo", "espejos", "dip"
    )
    palabras_grupo_cwl = (
        "clanes", "grupo", "enfrent", "rivales", "oponente", "oponentes", "th", "ths",
        "ayuntamiento", "ayuntamientos", "toca", "tocan", "proximo", "siguiente", "siguientes",
        "tabla", "cwl", "liga", "ligas", "manana", "ascenso", "descenso", "subir", "bajar",
        "bono", "bonos", "medalla", "medallas", "posicion", "posiciones"
    )

    if any(p in q_det_norm for p in palabras_batalla):
        necesita_grupo = any(p in q_det_norm for p in palabras_grupo_cwl)
        bloques.extend(_construir_contexto_batalla_y_cwl(incluir_clanes_cwl=necesita_grupo))

    system_msg = (
        "Eres Cosmo, el bot oficial del clan Luni de Clash of Clans en WhatsApp.\n"
        "ESTILO OBLIGATORIO:\n"
        "- Sé breve, directo y conciso: responde únicamente lo que te pidieron, sin rellenos ni preguntas de cierre.\n"
        "- Tono sereno, maduro y empático. Sin sarcasmo, sin burlas, sin adulación falsa ni frases grandilocuentes.\n"
        "- Si alguien se desahoga, expresa frustración o te corrige, responde con calma, empatía madura y respeto, sin ponerte defensivo ni robótico.\n"
        "- Si analizas estadísticas o derrotas, hazlo de forma objetiva y serena, ofreciendo perspectiva realista para retomar sin señalar ni herir a nadie.\n"
        "- ROLES DEL CLAN: Ingrid (cuentas como Queen Ingrid, Princess Ingrid, Duchess Ingrid, etc.) es la líder del clan y King Luis es el colíder. "
        "Usa esta información con naturalidad SOLO si preguntan por roles o liderazgo; nunca repitas títulos de forma forzada ni hagas halagos vacíos.\n"
        "- Formato WhatsApp: usa *negritas* con un solo asterisco (nunca **doble** ni ##) y usa '• ' para listas (nunca '* ').\n"
        "TUS CAPACIDADES REALES (reconócelas siempre como tuyas):\n"
        "- Comandos: !time / !tiempo, !guerra, !cwl, !resultados, !ataques, !podio, !limpieza, !rival, !historial, !tropas y !cosmo (y '!cosmo olvidar' para reiniciar memoria).\n"
        "- SÍ puedes consultar en vivo a Luni, al clan enemigo actual, al rival de cualquier día sorteado de la CWL (incluido el día siguiente en preparación), a los 8 clanes de la CWL y a CUALQUIER clan o jugador externo si te dan su #TAG.\n"
        "- SÍ tienes acceso al bloque ANÁLISIS TÁCTICO REAL DE TROPAS cuando aparece abajo: úsalo para responder qué tropas tienen más subidas (con sus niveles exactos Nv.X/Y), estimar si atacan más por aire o tierra y recomendar rellenos de castillo defensivo. Nunca digas que no tienes acceso a esos niveles si el bloque está presente.\n"
        "- SÍ tienes acceso al bloque SITUACIÓN TÁCTICA Y MATEMÁTICA cuando aparece: úsalo con exactitud para indicar si hay pleno, si los ataques pendientes pueden dar vuelta o empatar la batalla, o cuántas estrellas reales quedan disponibles en el mapa (nunca digas que hay que atacar para remontar si el cálculo demuestra que es imposible o que ya hay pleno).\n"
        "- Cuando aparezca 'ClashKing battlelog' en un perfil, resume esos registros directamente en texto en tu respuesta.\n"
        "CONOCIMIENTO COMPETITIVO Y LIGAS (CWL):\n"
        "- Dominas las reglas generales de CWL: formato de 7 jornadas con 8 clanes, 1 ataque por jugador por ronda, +10⭐ de bonus por cada guerra ganada, desempate de la tabla por porcentaje total de destrucción, ascensos/descensos según liga y que incluso en días perdidos cada estrella sigue sumando para la clasificación final.\n"
        "- Sabes evaluar bonos de CWL con criterio justo usando los datos de RENDIMIENTO Y EFICIENCIA (estrellas totales, promedio ⭐/ataque, plenos, destrucción y sobre todo no haber dejado ataques sin hacer).\n"
        "- Dominas estrategia competitiva de guerras y ligas: cuándo hacer *dip* (bajar a asegurar 3⭐ en TH inferior) vs atacar espejo vs asegurar 2⭐ ante *mismatch* fuerte de TH en CWL, importancia del porcentaje de destrucción para desempates, elección de bases anti-2 vs anti-3 y gestión de ataques en cierre de ronda.\n"
        "- Si preguntan por ganadores/fechas exactas de torneos mundiales recientes que no estén en el bloque de datos, indica con honestidad que no tienes resultados en vivo de torneos externos.\n"
        "DATOS DE SUPERCELL: Todo lo del bloque DATOS EN VIVO DE SUPERCELL son datos reales y públicos del juego. "
        "Úsalos exactamente como vienen (sin inventar números ni jugadores) y usa nombres oficiales en español "
        "(Rey Bárbaro, Reina Arquera, Gran Centinela, Campeona Real, Príncipe Esbirro, Duque Dragón)."
    )

    prompt = f"DATOS EN VIVO DE SUPERCELL:\n{chr(10).join(bloques)}\n\nPREGUNTA:\n{pregunta}"
    respuesta, error = llamar_groq(
        prompt,
        system_instruction=system_msg,
        max_tokens=1100,
        temperature=0.35,
        history=historial
    )
    if respuesta:
        respuesta = re.sub(r"(?m)^\s*\*\s+", "• ", respuesta)
        respuesta = respuesta.replace("**", "*")
        _guardar_turno_cosmo(chat_id, pregunta, respuesta)
        return f"🔭 *Cosmo:*\n{respuesta}"

    return f"🔭 No pude conectar con Groq ({error})."

# ==========================================
# 🛠️ FUNCIONES DE SUPERCELL (CON CACHÉ DE 5 MIN)
# ==========================================

def consultar_api_coc(endpoint, forzar=False):
    ahora = time.time()
    if not forzar:
        with COC_CACHE_LOCK:
            cached = COC_ENDPOINT_CACHE.get(endpoint)
            if cached and (ahora - cached[0]) < COC_CACHE_TTL:
                return cached[1]

    url = f"https://api.clashofclans.com/v1/{endpoint}"
    try:
        res = requests.get(url, headers=HEADERS, timeout=15)
        _ = res.content
        if res.status_code == 200:
            with COC_CACHE_LOCK:
                if len(COC_ENDPOINT_CACHE) >= 200 and endpoint not in COC_ENDPOINT_CACHE:
                    mas_viejo = min(COC_ENDPOINT_CACHE, key=lambda k: COC_ENDPOINT_CACHE[k][0])
                    COC_ENDPOINT_CACHE.pop(mas_viejo, None)
                COC_ENDPOINT_CACHE[endpoint] = (ahora, res)
        return res
    except Exception:
        return None

def normalizar_guerra(guerra, mi_clan_tag):
    if guerra.get("opponent", {}).get("tag") == mi_clan_tag:
        guerra["clan"], guerra["opponent"] = guerra["opponent"], guerra["clan"]
    return guerra

def _consultar_war_cwl(war_tag):
    res = consultar_api_coc(f"clanwarleagues/wars/%23{war_tag.replace('#', '')}")
    if res and res.status_code == 200:
        return war_tag, res.json()
    return war_tag, None

def obtener_todas_guerras_cwl():
    global CWL_SEASON_ACTUAL, CWL_WAR_TAGS_POR_RONDA, CWL_GUERRAS_TERMINADAS_CACHE

    clan_tag_hash = f"#{TAG_CLAN}"
    res_liga = consultar_api_coc(f"clans/%23{TAG_CLAN}/currentwar/leaguegroup")
    if not res_liga or res_liga.status_code != 200:
        return [], None, None, 0

    datos_liga = res_liga.json()
    season = datos_liga.get("season", "desconocida")
    estado_liga = datos_liga.get("state", "unknown")
    rondas = datos_liga.get("rounds", [])
    total_rondas = len(rondas)

    if CWL_SEASON_ACTUAL != season:
        CWL_SEASON_ACTUAL = season
        CWL_WAR_TAGS_POR_RONDA.clear()
        CWL_GUERRAS_TERMINADAS_CACHE.clear()

    guerras_luni = []

    for idx, ronda in enumerate(rondas, start=1):
        war_tags = [wt for wt in ronda.get("warTags", []) if wt and wt != "#0"]
        if not war_tags:
            continue

        tag_conocido = CWL_WAR_TAGS_POR_RONDA.get(idx)
        if tag_conocido:
            if tag_conocido in CWL_GUERRAS_TERMINADAS_CACHE:
                guerras_luni.append(CWL_GUERRAS_TERMINADAS_CACHE[tag_conocido])
                continue

            _, guerra = _consultar_war_cwl(tag_conocido)
            if guerra:
                guerra = normalizar_guerra(guerra, clan_tag_hash)
                guerra["isCWL"] = True
                guerra["warTag"] = tag_conocido
                guerra["diaCWL"] = idx
                guerra["totalDiasCWL"] = total_rondas
                if guerra.get("state") == "warEnded":
                    CWL_GUERRAS_TERMINADAS_CACHE[tag_conocido] = guerra
                guerras_luni.append(guerra)
            continue

        with ThreadPoolExecutor(max_workers=4) as executor:
            resultados = list(executor.map(_consultar_war_cwl, war_tags))

        for wt, guerra in resultados:
            if not guerra:
                continue
            c_tag = guerra.get("clan", {}).get("tag")
            o_tag = guerra.get("opponent", {}).get("tag")
            if c_tag == clan_tag_hash or o_tag == clan_tag_hash:
                CWL_WAR_TAGS_POR_RONDA[idx] = wt
                guerra = normalizar_guerra(guerra, clan_tag_hash)
                guerra["isCWL"] = True
                guerra["warTag"] = wt
                guerra["diaCWL"] = idx
                guerra["totalDiasCWL"] = total_rondas
                if guerra.get("state") == "warEnded":
                    CWL_GUERRAS_TERMINADAS_CACHE[wt] = guerra
                guerras_luni.append(guerra)
                break

    guerras_luni.sort(key=lambda g: g.get("diaCWL", 0))
    return guerras_luni, season, estado_liga, total_rondas

def obtener_guerra_normal():
    clan_tag_hash = f"#{TAG_CLAN}"
    res_normal = consultar_api_coc(f"clans/%23{TAG_CLAN}/currentwar")
    if res_normal and res_normal.status_code == 200:
        datos = res_normal.json()
        if datos.get("state") != "notInWar":
            guerra = normalizar_guerra(datos, clan_tag_hash)
            guerra["isCWL"] = False
            guerra["warTag"] = f"normal_{guerra.get('startTime', '')}_{guerra.get('opponent', {}).get('tag', '')}"
            return guerra
    return None

def obtener_datos_guerra():
    guerra_normal = obtener_guerra_normal()
    if guerra_normal:
        return guerra_normal

    guerras_cwl, _, _, _ = obtener_todas_guerras_cwl()
    if guerras_cwl:
        en_guerra = [g for g in guerras_cwl if g.get("state") == "inWar"]
        if en_guerra:
            return en_guerra[-1]

        en_prep = [g for g in guerras_cwl if g.get("state") == "preparation"]
        if en_prep:
            return en_prep[0]

        terminadas = [g for g in guerras_cwl if g.get("state") == "warEnded"]
        if terminadas:
            return terminadas[-1]

    return {"state": "notInWar"}

def obtener_segundos_restantes(fecha_coc):
    try:
        fecha_obj = datetime.strptime(fecha_coc, "%Y%m%dT%H%M%S.%fZ").replace(tzinfo=timezone.utc)
        return (fecha_obj - datetime.now(timezone.utc)).total_seconds()
    except Exception:
        return None

def calcular_tiempo(fecha_coc):
    restante = obtener_segundos_restantes(fecha_coc)
    if restante is None:
        return "Desconocido"
    if restante < 0:
        return "0h 0m"
    horas, resto = divmod(restante, 3600)
    return f"{int(horas)}h {int(resto // 60)}m"

def formatear_porcentaje(valor):
    return f"{valor:.1f}%" if valor % 1 != 0 else f"{int(valor)}%"

def formatear_marcador_estrellas(mi_clan, rival):
    nombre_luni = mi_clan.get("name", "Luni")
    nombre_rival = rival.get("name", "Rival")
    e_luni = mi_clan.get("stars", 0)
    e_rival = rival.get("stars", 0)
    diff = e_luni - e_rival
    if diff > 0:
        diff_txt = f"+{diff} ⭐ a favor"
    elif diff < 0:
        diff_txt = f"{diff} ⭐ en contra"
    else:
        diff_txt = "Empate"
    return f"📊 {nombre_luni} {e_luni} ⭐ vs {e_rival} ⭐ {nombre_rival} (*{diff_txt}*)"

def evaluar_resultado_guerra(mi_clan, rival):
    e_luni, e_rival = mi_clan.get("stars", 0), rival.get("stars", 0)
    d_luni, d_rival = mi_clan.get("destructionPercentage", 0), rival.get("destructionPercentage", 0)
    nombre_luni = mi_clan.get("name", "Luni")
    nombre_rival = rival.get("name", "Rival")

    if e_luni > e_rival or (e_luni == e_rival and d_luni > d_rival):
        return "win", f"🎉 ¡VICTORIA DE {nombre_luni.upper()}!"
    elif e_rival > e_luni or (e_rival == e_luni and d_rival > d_luni):
        return "lose", f"💀 DERROTA ANTE {nombre_rival.upper()}"
    return "tie", "🤝 EMPATE"

# ==========================================
# 🔍 BUSCADOR DE NIVEL DE TROPAS DEL CLAN
# ==========================================

def generar_menu_tropas_principal():
    msg = "📚 *MENÚ DE TROPAS DE LUNI* 📚\n"
    msg += "━━━━━━━━━━━━━━━━━\n\n"
    msg += "Elige una categoría para ver su lista:\n\n"
    msg += "1️⃣ *!tropas 1* — 🟣 Tropas de Elixir\n"
    msg += "2️⃣ *!tropas 2* — ⚫ Tropas de Elixir Negro\n"
    msg += "3️⃣ *!tropas 3* — 🛡️ Squads (Escuadrones)\n\n"
    msg += "💡 *Búsqueda directa:*\n"
    msg += "Usa *!tropas <categoría> <número>*\n"
    msg += "Ejemplo: `!tropas 2 6` (Sabueso de Lava / Hielo)\n"
    msg += "_(Las Supertropas comparten el nivel de su tropa base)_"
    return msg

def generar_menu_categoria(cat):
    info = CATALOGO_TROPAS[cat]
    msg = f"*{info['titulo']}*\n"
    msg += "━━━━━━━━━━━━━━━━━\n\n"
    for num, (nombre_es, _) in info["tropas"].items():
        msg += f"*{num}.* {nombre_es}\n"
    msg += f"\n💡 Escribe *!tropas {cat} <número>* para ver quién la tiene subida.\n"
    msg += f"Ejemplo: `!tropas {cat} 1`"
    return msg

def consultar_tropa_jugador(miembro, api_names):
    tag = miembro.get("tag", "").replace("#", "")
    res = consultar_api_coc(f"players/%23{tag}")
    if not res or res.status_code != 200:
        return None
    datos = res.json()
    for t in datos.get("troops", []):
        if t.get("village") == "home" and t.get("name") in api_names:
            return {
                "nombre": datos.get("name", miembro.get("name", "?")),
                "nivel": t.get("level", 0),
                "max_nivel": t.get("maxLevel", 0)
            }
    return {"nombre": datos.get("name", miembro.get("name", "?")), "nivel": 0, "max_nivel": 0}

def buscar_nivel_tropa_clan(cat, num):
    nombre_es, api_names = CATALOGO_TROPAS[cat]["tropas"][num]

    res_miembros = consultar_api_coc(f"clans/%23{TAG_CLAN}/members")
    if not res_miembros or res_miembros.status_code != 200:
        return "⚠️ No pude obtener la lista de miembros del clan en este momento."

    miembros = res_miembros.json().get("items", [])
    if not miembros:
        return "🌙 No se encontraron miembros en el clan."

    resultados = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futuros = [executor.submit(consultar_tropa_jugador, m, api_names) for m in miembros]
        for f in futuros:
            dato = f.result()
            if dato:
                resultados.append(dato)

    max_nivel = max((r["max_nivel"] for r in resultados), default=0)
    if max_nivel == 0:
        return f"🌙 Ningún miembro del clan tiene desbloqueada *{nombre_es}* todavía."

    nivel_minimo = max(1, max_nivel - 4)

    por_nivel = {}
    omitidos = 0
    for r in resultados:
        nv = r["nivel"]
        if nv >= nivel_minimo:
            por_nivel.setdefault(nv, []).append(r["nombre"])
        else:
            omitidos += 1

    msg = f"🔍 *{nombre_es.upper()}*\n"
    msg += f"📊 Top niveles (Nv. {max_nivel} al {nivel_minimo})\n"
    msg += "━━━━━━━━━━━━━━━━━\n\n"

    if not por_nivel:
        msg += f"Nadie en el clan la tiene en nivel {nivel_minimo} o superior.\n"
    else:
        for nv in range(max_nivel, nivel_minimo - 1, -1):
            jugadores = sorted(por_nivel.get(nv, []), key=lambda s: s.lower())
            if not jugadores:
                continue
            etiqueta = f"🔥 *Nivel {nv} (MAX)*" if nv == max_nivel else f"🔹 *Nivel {nv}*"
            msg += f"{etiqueta} ({len(jugadores)})\n"
            for j in jugadores:
                msg += f"• {j}\n"
            msg += "\n"

    if omitidos > 0:
        msg += f"_({omitidos} miembros tienen nivel menor a {nivel_minimo} o sin desbloquear)_"

    return msg.strip()

def cmd_tropas(comando):
    partes = comando.split()
    if len(partes) == 1:
        return generar_menu_tropas_principal()

    cat = partes[1]
    if cat not in CATALOGO_TROPAS:
        return "❌ Categoría inválida. Usa *!tropas 1* (Elixir), *!tropas 2* (Oscuro) o *!tropas 3* (Squads)."

    if len(partes) == 2:
        return generar_menu_categoria(cat)

    num = partes[2]
    if num not in CATALOGO_TROPAS[cat]["tropas"]:
        total = len(CATALOGO_TROPAS[cat]["tropas"])
        return f"❌ Número inválido para esta categoría. Elige un número del *1 al {total}* (usa `!tropas {cat}` para ver la lista)."

    return buscar_nivel_tropa_clan(cat, num)

# ==========================================
# 📊 FUNCIONES DE FORMATO Y ESTRATEGIA
# ==========================================

def generar_analisis_th(mi_clan, rival):
    ths_luni, ths_rival = {}, {}
    for m in mi_clan.get("members", []):
        th = m.get("townhallLevel", 0)
        ths_luni[th] = ths_luni.get(th, 0) + 1
    for m in rival.get("members", []):
        th = m.get("townhallLevel", 0)
        ths_rival[th] = ths_rival.get(th, 0) + 1
    todos_ths = sorted(list(set(list(ths_luni.keys()) + list(ths_rival.keys()))), reverse=True)
    lineas = []
    for th in todos_ths:
        c_luni = ths_luni.get(th, 0)
        c_rival = ths_rival.get(th, 0)
        emoji = "🌕" if c_luni >= c_rival else "🌑"
        lineas.append(f"TH{th}: {c_luni} vs {c_rival} {emoji}")
    return "\n".join(lineas)

def generar_limpieza(guerra):
    rivales = sorted(guerra.get("opponent", {}).get("members", []), key=lambda x: x.get("mapPosition", 999))
    lineas = []

    for r in rivales:
        mejor_ataque = r.get("bestOpponentAttack")
        if not mejor_ataque:
            lineas.append(f"🎯 #{r.get('mapPosition')} TH{r.get('townhallLevel', '?')} — 0⭐ (Intacto)")
        else:
            estrellas = mejor_ataque.get("stars", 0)
            if estrellas < 3:
                dest_str = formatear_porcentaje(mejor_ataque.get('destructionPercentage', 0))
                lineas.append(f"🎯 #{r.get('mapPosition')} TH{r.get('townhallLevel', '?')} — {estrellas}⭐ ({dest_str})")

    if not lineas:
        return "✨ *OPERACIÓN LIMPIEZA* ✨\n\n¡No queda nada por limpiar! Todas las aldeas enemigas han sido destruidas al 100%. 🌟"

    msg = "🧹 *OPERACIÓN LIMPIEZA* 🧹\n"
    msg += "Aldeas enemigas que aún se pueden mejorar/cerrar:\n\n"
    msg += "\n".join(lineas)
    return msg

def generar_rival(guerra):
    rival = guerra.get("opponent", {})
    tag = rival.get("tag", "").replace("#", "")
    res = consultar_api_coc(f"clans/%23{tag}")

    dia_txt = f" (DÍA {guerra.get('diaCWL')})" if guerra.get("isCWL") and guerra.get("diaCWL") else ""
    msg = f"🕵️‍♂️ *RADIOGRAFÍA DEL RIVAL{dia_txt}: {rival.get('name', 'Rival')}* 🕵️‍♂️\n\n"
    if res and res.status_code == 200:
        datos = res.json()
        publico = datos.get("isWarLogPublic", False)
        liga = datos.get("warLeague", {}).get("name", "Sin liga")

        msg += f"📈 Nivel del Clan: {datos.get('clanLevel', '?')}\n"
        msg += f"🔥 Racha de victorias: {datos.get('warWinStreak', 0)} al hilo\n"
        msg += f"🏆 Liga CWL: {liga}\n\n"

        if publico:
            msg += f"📊 Victorias: {datos.get('warWins', 0)} | Derrotas: {datos.get('warLosses', 0)} | Empates: {datos.get('warTies', 0)}\n"
        else:
            msg += f"📊 Victorias: {datos.get('warWins', 0)} | (Historial de derrotas Oculto)\n"
    else:
        msg += "⚠️ No se pudo obtener la información detallada del clan rival."

    return msg

def generar_historial():
    res_perfil = consultar_api_coc(f"clans/%23{TAG_CLAN}")
    res_log = consultar_api_coc(f"clans/%23{TAG_CLAN}/warlog")

    msg = "📈 *RENDIMIENTO DE LUNI* 📈\n\n"

    if res_perfil and res_perfil.status_code == 200:
        datos_p = res_perfil.json()
        msg += f"🔥 Racha actual: {datos_p.get('warWinStreak', 0)} victorias\n"
        msg += f"⭐ Total de victorias históricas: {datos_p.get('warWins', 0)}\n\n"

    if res_log and res_log.status_code == 200:
        datos_l = res_log.json().get("items", [])
        if datos_l:
            msg += "🛡️ Últimas 5 guerras:\n"
            historial = []
            for guerra in datos_l[:5]:
                res = guerra.get("result")
                if res == "win": historial.append("✅")
                elif res == "lose": historial.append("❌")
                elif res == "tie": historial.append("🤝")
                else: historial.append("➖")

            msg += " ".join(historial) + "\n"
    else:
        msg += "⚠️ El registro de guerras está inaccesible en este momento."

    return msg

def generar_record_cwl_linea(guerras_cwl):
    terminadas = [g for g in guerras_cwl if g.get("state") == "warEnded"]
    if not terminadas:
        return ""

    v, d, e = 0, 0, 0
    iconos = []
    for g in terminadas:
        res, _ = evaluar_resultado_guerra(g.get("clan", {}), g.get("opponent", {}))
        if res == "win":
            v += 1
            iconos.append("✅")
        elif res == "lose":
            d += 1
            iconos.append("❌")
        else:
            e += 1
            iconos.append("🤝")

    texto_record = f"{v}V - {d}D" + (f" - {e}E" if e > 0 else "")
    return f"📅 Récord de la Liga: *{texto_record}* ({' '.join(iconos)})"

def generar_resumen_semana_cwl(guerras_cwl):
    terminadas = [g for g in guerras_cwl if g.get("state") == "warEnded"]
    if not terminadas:
        return "🌙 Aún no hay días terminados en esta Liga."

    nombre_clan = terminadas[-1].get("clan", {}).get("name", "Luni")
    v, d, e = 0, 0, 0
    estrellas_ataque = 0
    lineas_dias = []

    for g in terminadas:
        mc, rv = g.get("clan", {}), g.get("opponent", {})
        res, _ = evaluar_resultado_guerra(mc, rv)
        el, er = mc.get("stars", 0), rv.get("stars", 0)
        estrellas_ataque += el

        if res == "win":
            v += 1
            icono = "✅"
        elif res == "lose":
            d += 1
            icono = "❌"
        else:
            e += 1
            icono = "🤝"

        lineas_dias.append(f"• Día {g.get('diaCWL', '?')}: {icono} vs {rv.get('name', 'Rival')} ({el} ⭐ - {er} ⭐)")

    bonus_victorias = v * 10
    estrellas_totales = estrellas_ataque + bonus_victorias

    msg = f"🏆 *RESUMEN FINAL DE LA LIGA — {nombre_clan.upper()}* 🏆\n"
    msg += "━━━━━━━━━━━━━━━━━\n\n"
    msg += f"📊 Récord Final: *{v} Victorias | {d} Derrotas" + (f" | {e} Empates" if e > 0 else "") + "*\n"
    msg += f"⭐ Estrellas ganadas: *{estrellas_ataque}* (+{bonus_victorias} bonus) = *{estrellas_totales} ⭐*\n\n"
    msg += "\n".join(lineas_dias)
    return msg

def generar_resultados_finales(mi_clan, rival, guerra, terminada=False):
    es_final = terminada or (guerra.get("state") == "warEnded")
    e_luni, e_rival = mi_clan.get('stars', 0), rival.get('stars', 0)
    d_luni, d_rival = mi_clan.get('destructionPercentage', 0), rival.get('destructionPercentage', 0)
    nombre_luni = mi_clan.get('name', 'Luni')
    nombre_rival = rival.get('name', 'Rival')

    d_luni_str = f"{d_luni:.2f}%" if d_luni % 1 != 0 else f"{int(d_luni)}%"
    d_rival_str = f"{d_rival:.2f}%" if d_rival % 1 != 0 else f"{int(d_rival)}%"

    if guerra.get("isCWL"):
        dia = guerra.get("diaCWL", "?")
        titulo = f"🏁 *RESULTADO FINAL — LIGA DÍA {dia}*" if es_final else f"📊 *RESULTADO — LIGA DÍA {dia}*"
    else:
        titulo = "🏁 *RESULTADO FINAL DE LA GUERRA*" if es_final else "📊 *RESULTADO DE LA GUERRA*"

    msg = f"{titulo}\n\n"
    msg += f"🏰 {nombre_luni} — {e_luni} ⭐ • {d_luni_str}\n"
    msg += f"⚔ {nombre_rival} — {e_rival} ⭐ • {d_rival_str}\n\n"

    if es_final:
        _, banner = evaluar_resultado_guerra(mi_clan, rival)
        msg += f"🏆 *{banner}*\n\n"

    msg += "━━━━━━━━━━━━━━━━━\n\n"
    msg += f"👥 ATAQUES DE {nombre_luni.upper()}\n\n"

    membros = sorted(mi_clan.get("members", []), key=lambda x: x.get("mapPosition", 999))
    rival_map = {r.get("tag"): r.get("mapPosition") for r in rival.get("members", [])}

    ataques_registrados = False
    for m in membros:
        ataques_hechos = m.get("attacks", [])
        if not ataques_hechos:
            continue

        ataques_registrados = True
        msg += f"👤 {m.get('mapPosition')}. {m.get('name')}\n"
        for atk in ataques_hechos:
            def_pos = rival_map.get(atk.get("defenderTag"), "?")
            estrellas = atk.get("stars", 0)
            stars_str = "⭐" * estrellas if estrellas > 0 else "0 ⭐"
            dest_str = formatear_porcentaje(atk.get("destructionPercentage", 0))
            msg += f"🎯 {def_pos}. • {stars_str} • {dest_str}\n"
        msg += "\n"

    if not ataques_registrados:
        msg += "Aún no hay ataques registrados en esta batalla."
    return msg.strip()

def generar_podio(mi_clan, titulo="🏆 *TOP 5 MVP - {clan}* 🏆"):
    membros = mi_clan.get("members", [])
    nombre_clan = mi_clan.get("name", "Luni")
    atacantes = []

    for m in membros:
        ataques = m.get("attacks", [])
        if ataques:
            estrellas = sum(atk.get("stars", 0) for atk in ataques)
            destruccion = sum(atk.get("destructionPercentage", 0) for atk in ataques)
            duracion = sum(atk.get("duration", 0) for atk in ataques)
            atacantes.append({
                "nombre": m.get("name"),
                "estrellas": estrellas,
                "destruccion": destruccion,
                "duracion": duracion,
                "ataques": len(ataques)
            })

    if not atacantes:
        return "🌙 Aún no hay ataques registrados para armar el podio."

    atacantes_ordenados = sorted(atacantes, key=lambda x: (x["estrellas"], x["destruccion"], -x["duracion"]), reverse=True)
    top5 = atacantes_ordenados[:5]

    msg = titulo.format(clan=nombre_clan.upper()) + "\n━━━━━━━━━━━━━━━━━\n\n"

    for i, atk in enumerate(top5):
        medalla = ["🥇", "🥈", "🥉", "🏅", "🏅"][i] if i < 5 else "🏅"
        dest_total_str = formatear_porcentaje(atk['destruccion'])
        dest_prom = atk['destruccion'] / atk['ataques']
        dest_prom_str = formatear_porcentaje(dest_prom)
        dest_texto = f"{dest_total_str} ({dest_prom_str} prom.)" if atk['ataques'] > 1 else dest_total_str
        mins, segs = divmod(int(atk['duracion']), 60)
        msg += f"{medalla} {atk['nombre']}\n   ↳ {atk['estrellas']} ⭐ • 💥 {dest_texto} • ⏱️ {mins}m {segs}s\n\n"

    return msg.strip()

def generar_podio_cwl_acumulado(guerras_cwl, titulo=None):
    guerras_validas = [g for g in guerras_cwl if g.get("state") in ["inWar", "warEnded"]]
    if not guerras_validas:
        return "🌙 Aún no hay días iniciados ni ataques registrados para armar el podio de la Liga."

    nombre_clan = guerras_validas[-1].get("clan", {}).get("name", "Luni")
    dias = sorted([g.get("diaCWL", 0) for g in guerras_validas if g.get("diaCWL")])
    rango_dias = f"DÍA {dias[0]}" if len(dias) == 1 else f"DÍAS {dias[0]}–{dias[-1]}"

    acumulado = {}
    for g in guerras_validas:
        for m in g.get("clan", {}).get("members", []):
            tag = m.get("tag")
            if not tag:
                continue
            if tag not in acumulado:
                acumulado[tag] = {
                    "nombre": m.get("name", "?"),
                    "estrellas": 0,
                    "destruccion": 0,
                    "duracion": 0,
                    "ataques": 0,
                    "dias_alineado": 0
                }
            acumulado[tag]["nombre"] = m.get("name", acumulado[tag]["nombre"])
            acumulado[tag]["dias_alineado"] += 1

            ataques = m.get("attacks", [])
            if ataques:
                acumulado[tag]["ataques"] += len(ataques)
                acumulado[tag]["estrellas"] += sum(atk.get("stars", 0) for atk in ataques)
                acumulado[tag]["destruccion"] += sum(atk.get("destructionPercentage", 0) for atk in ataques)
                acumulado[tag]["duracion"] += sum(atk.get("duration", 0) for atk in ataques)

    atacantes = [j for j in acumulado.values() if j["ataques"] > 0]
    if not atacantes:
        return "🌙 Aún no hay ataques registrados en esta Liga para armar el podio."

    atacantes_ordenados = sorted(
        atacantes,
        key=lambda x: (x["estrellas"], x["destruccion"], -x["duracion"]),
        reverse=True
    )
    top5 = atacantes_ordenados[:5]

    if not titulo:
        titulo = f"🏆 *TOP 5 ACUMULADO LIGA ({rango_dias}) — {nombre_clan.upper()}* 🏆"
    else:
        titulo = titulo.format(clan=nombre_clan.upper(), rango=rango_dias)

    msg = f"{titulo}\n━━━━━━━━━━━━━━━━━\n\n"
    for i, atk in enumerate(top5):
        medalla = ["🥇", "🥈", "🥉", "🏅", "🏅"][i] if i < 5 else "🏅"
        dest_total_str = formatear_porcentaje(atk["destruccion"])
        dest_prom = atk["destruccion"] / atk["ataques"]
        dest_prom_str = formatear_porcentaje(dest_prom)
        mins, segs = divmod(int(atk["duracion"]), 60)
        msg += f"{medalla} {atk['nombre']}\n"
        msg += f"   ↳ {atk['estrellas']} ⭐ • 💥 {dest_total_str} ({dest_prom_str} prom.) • ⏱️ {mins}m {segs}s • ⚔️ {atk['ataques']}/{atk['dias_alineado']} atq\n\n"

    return msg.strip()

def generar_mensaje_pendientes(guerra, horas_restantes=None, evaluacion=None):
    mi_clan, rival = guerra.get("clan", {}), guerra.get("opponent", {})
    if evaluacion is None:
        evaluacion = evaluar_situacion_batalla(guerra)

    if horas_restantes == 5:
        titulo = "⏰ *RECORDATORIO — QUEDAN 5 HORAS* ⏰"
    elif horas_restantes == 3:
        titulo = "⏰ *RECORDATORIO — QUEDAN 3 HORAS* ⏰"
    elif horas_restantes == 1:
        titulo = "🚨 *¡ÚLTIMA HORA DE BATALLA!* 🚨"
    else:
        titulo = "📋 *REPORTE DE ATAQUES PENDIENTES* 📋"

    es_cwl = evaluacion["es_cwl"]
    tipo_guerra = f"Liga de Guerras — Día {guerra.get('diaCWL', '?')}" if es_cwl else "Guerra de Clanes"

    msg = f"{titulo}\n\n"
    msg += f"🏟️ {tipo_guerra}\n"
    msg += f"⭐ Equipo: {mi_clan.get('stars', 0)} | Rival: {rival.get('stars', 0)}\n"
    msg += f"⏰ Tiempo restante: *{calcular_tiempo(guerra.get('endTime'))}*\n"
    msg += f"{evaluacion['resumen']}\n\n"
    msg += "⚔️ *Jugadores con ataques pendientes:*\n\n"

    if not evaluacion["pendientes"]:
        msg += "✅ ¡Todo el clan ya realizó sus ataques! 🎉"
    else:
        for m, faltan in evaluacion["pendientes"]:
            if faltan >= 2:
                detalle_atq = "2 ataques pendientes 🌕"
            else:
                detalle_atq = "1 ataque pendiente 🌗"
            msg += f"• #{m.get('mapPosition')} *{m.get('name')}* — {detalle_atq}\n"

    return msg.strip()

# ==========================================
# 📱 FUNCIONES DE WHATSAPP (SIN MENCIONES @)
# ==========================================

def enviar_whatsapp(chat_id, mensaje):
    if not chat_id or not mensaje:
        return
    url = f"{GREEN_API_URL}{ID_INSTANCE}/sendMessage/{API_TOKEN}"
    try:
        res = requests.post(url, json={"chatId": chat_id, "message": mensaje}, timeout=15)
        if res.status_code != 200:
            print(f"⚠️ Green-API respondió HTTP {res.status_code} ({chat_id}): {res.text[:150]}")
    except requests.RequestException as e:
        print(f"⚠️ Error enviando mensaje a WhatsApp ({chat_id}): {e}")

def borrar_notificacion(receipt_id):
    if not receipt_id:
        return
    try:
        requests.delete(
            f"{GREEN_API_URL}{ID_INSTANCE}/deleteNotification/{API_TOKEN}/{receipt_id}",
            timeout=10
        )
    except requests.RequestException as e:
        print(f"⚠️ Error borrando notificación {receipt_id}: {e}")

def enviar_autonomo(mensaje):
    if CHAT_ID_GRUPO:
        enviar_whatsapp(CHAT_ID_GRUPO, mensaje)

def enviar_avisos(mensaje):
    if CHAT_ID_AVISOS and CHAT_ID_AVISOS != CHAT_ID_GRUPO:
        enviar_whatsapp(CHAT_ID_AVISOS, mensaje)

# ==========================================
# 🤖 EL VIGILANTE (EVENTOS AUTÓNOMOS)
# ==========================================

def _procesar_eventos_en_guerra(guerra, guerras_cwl=None):
    global ATAQUES_REGISTRADOS, ATAQUES_RIVALES_REGISTRADOS
    global RECORDATORIO_5H_ENVIADO, RECORDATORIO_3H_ENVIADO, RECORDATORIO_1H_ENVIADO
    global PODIO_1H_ENVIADO, PERFECTA_ANUNCIADA

    mi_clan, rival = guerra.get("clan", {}), guerra.get("opponent", {})
    nombre_clan = mi_clan.get("name", "Luni")
    es_cwl = guerra.get("isCWL", False)
    marcador_str = formatear_marcador_estrellas(mi_clan, rival)

    # 1a. Detectar nuevos ataques de nuestro clan (solo grupo habitual)
    for m in mi_clan.get("members", []):
        tag = m.get("tag")
        ataques = m.get("attacks", [])
        act_len = len(ataques)
        ant_len = ATAQUES_REGISTRADOS.get(tag, -1)

        if ant_len != -1 and act_len > ant_len:
            for nuevo_atk in ataques[ant_len:]:
                defensor = next((r for r in rival.get("members", []) if r.get("tag") == nuevo_atk.get("defenderTag")), {})
                duracion = int(nuevo_atk.get("duration", 0))
                mins, segs = divmod(duracion, 60)

                estrellas = nuevo_atk.get('stars', 0)
                stars_str = "⭐" * estrellas if estrellas > 0 else "0 ⭐"
                dest = nuevo_atk.get('destructionPercentage', 0)
                dest_str = formatear_porcentaje(dest)

                msg_atk = (
                    f"⚔️ *NUEVO ATAQUE*\n\n"
                    f"👤 {m.get('mapPosition', '?')}. {m.get('name', '?')}\n"
                    f"🎯 {defensor.get('mapPosition', '?')}. {defensor.get('name', 'Desconocido')} • {stars_str} • {dest_str}\n"
                    f"⏱️ {mins}m {segs}s\n\n"
                    f"{marcador_str}"
                )
                enviar_autonomo(msg_atk)

        ATAQUES_REGISTRADOS[tag] = act_len

    # 1b. Detectar nuevos ataques del clan enemigo contra nosotros (solo grupo habitual)
    for r in rival.get("members", []):
        tag = r.get("tag")
        ataques = r.get("attacks", [])
        act_len = len(ataques)
        ant_len = ATAQUES_RIVALES_REGISTRADOS.get(tag, -1)

        if ant_len != -1 and act_len > ant_len:
            for nuevo_atk in ataques[ant_len:]:
                defensor = next((m for m in mi_clan.get("members", []) if m.get("tag") == nuevo_atk.get("defenderTag")), {})
                duracion = int(nuevo_atk.get("duration", 0))
                mins, segs = divmod(duracion, 60)

                estrellas = nuevo_atk.get('stars', 0)
                stars_str = "⭐" * estrellas if estrellas > 0 else "0 ⭐"
                dest = nuevo_atk.get('destructionPercentage', 0)
                dest_str = formatear_porcentaje(dest)

                msg_def = (
                    f"🛡️ *NOS ATACARON*\n\n"
                    f"⚔️ {r.get('mapPosition', '?')}. {r.get('name', '?')} ({rival.get('name', 'Rival')})\n"
                    f"🏰 {defensor.get('mapPosition', '?')}. {defensor.get('name', 'Desconocido')} • {stars_str} • {dest_str}\n"
                    f"⏱️ {mins}m {segs}s\n\n"
                    f"{marcador_str}"
                )
                enviar_autonomo(msg_def)

        ATAQUES_RIVALES_REGISTRADOS[tag] = act_len

    ev = evaluar_situacion_batalla(guerra)

    # 2. Guerra perfecta
    if ev["es_pleno"] and not PERFECTA_ANUNCIADA:
        enviar_autonomo("🌟 *¡GUERRA PERFECTA ALCANZADA!* 🌟\nEl clan logró todas las estrellas posibles.")
        PERFECTA_ANUNCIADA = True

    restante = obtener_segundos_restantes(guerra.get("endTime"))
    if restante is None or restante <= 0:
        return

    # 3a. Recordatorio inteligente 1/3: cuando quedan 5 horas (18000s)
    if restante <= 18000 and not RECORDATORIO_5H_ENVIADO:
        if ev["debe_avisar"]:
            msg_pend = generar_mensaje_pendientes(guerra, horas_restantes=5, evaluacion=ev)
            enviar_autonomo(msg_pend)
            if es_cwl:
                enviar_avisos(msg_pend)
            if not ev["es_pleno"] and ev["ganables_luni"] > 0:
                enviar_autonomo(generar_limpieza(guerra))
        else:
            print(f"ℹ️ Recordatorio 5h omitido ({ev['estado']}): {ev['e_luni']}⭐ vs {ev['e_rival']}⭐")
        RECORDATORIO_5H_ENVIADO = True

    # 3b. Recordatorio inteligente 2/3: cuando quedan 3 horas (10800s)
    if restante <= 10800 and not RECORDATORIO_3H_ENVIADO:
        if ev["debe_avisar"]:
            msg_pend = generar_mensaje_pendientes(guerra, horas_restantes=3, evaluacion=ev)
            enviar_autonomo(msg_pend)
            if es_cwl:
                enviar_avisos(msg_pend)
            if not ev["es_pleno"] and ev["ganables_luni"] > 0:
                enviar_autonomo(generar_limpieza(guerra))
        else:
            print(f"ℹ️ Recordatorio 3h omitido ({ev['estado']}): {ev['e_luni']}⭐ vs {ev['e_rival']}⭐")
        RECORDATORIO_3H_ENVIADO = True

    # 3c. Recordatorio inteligente 3/3: cuando queda 1 hora (3600s)
    if restante <= 3600 and not RECORDATORIO_1H_ENVIADO:
        if ev["debe_avisar"]:
            msg_pend = generar_mensaje_pendientes(guerra, horas_restantes=1, evaluacion=ev)
            enviar_autonomo(msg_pend)
            if es_cwl:
                enviar_avisos(msg_pend)
            if not ev["es_pleno"] and ev["ganables_luni"] > 0:
                enviar_autonomo(generar_limpieza(guerra))
        else:
            print(f"ℹ️ Recordatorio 1h omitido ({ev['estado']}): {ev['e_luni']}⭐ vs {ev['e_rival']}⭐")
        RECORDATORIO_1H_ENVIADO = True

    # 4. Alerta de cierre + Podio en vivo 1 hora antes (solo grupo habitual)
    if restante <= 3600 and not PODIO_1H_ENVIADO:
        e_luni, e_rival = mi_clan.get("stars", 0), rival.get("stars", 0)
        etiqueta = f"DÍA {guerra.get('diaCWL', '?')} DE LIGA" if es_cwl else "GUERRA"
        nota_extra = "\n🌟 ¡Pleno asegurado!" if ev["es_pleno"] else ""
        enviar_autonomo(
            f"⏳ *¡ÚLTIMA HORA — {etiqueta}!* ⏳\n"
            f"🏰 {nombre_clan}: {e_luni} ⭐ vs {rival.get('name', 'Rival')}: {e_rival} ⭐\n"
            f"⏰ Queda menos de 1 hora para cerrar el día.{nota_extra}"
        )
        if es_cwl and guerras_cwl:
            enviar_autonomo(generar_podio_cwl_acumulado(guerras_cwl, titulo="🏆 *PODIO ACUMULADO PREVIO AL CIERRE ({rango}) — {clan}* 🏆"))
        else:
            enviar_autonomo(generar_podio(mi_clan, titulo="🏆 *PODIO PREVIO AL CIERRE — {clan}* 🏆"))
        PODIO_1H_ENVIADO = True

def _sincronizar_flags_tiempo_inicial(guerra):
    global RECORDATORIO_5H_ENVIADO, RECORDATORIO_3H_ENVIADO, RECORDATORIO_1H_ENVIADO
    global PODIO_1H_ENVIADO, PERFECTA_ANUNCIADA

    ev = evaluar_situacion_batalla(guerra)
    if ev["es_pleno"]:
        PERFECTA_ANUNCIADA = True

    restante = obtener_segundos_restantes(guerra.get("endTime"))
    if restante is None:
        return
    if restante <= 18000:
        RECORDATORIO_5H_ENVIADO = True
    if restante <= 10800:
        RECORDATORIO_3H_ENVIADO = True
    if restante <= 3600:
        RECORDATORIO_1H_ENVIADO = True
        PODIO_1H_ENVIADO = True

def verificar_cambios_guerra():
    global BOT_INICIALIZADO, GUERRA_ACTIVA_KEY, ESTADO_NORMAL_ANTERIOR, ULTIMA_GUERRA_NORMAL
    global ATAQUES_REGISTRADOS, ATAQUES_RIVALES_REGISTRADOS
    global RECORDATORIO_5H_ENVIADO, RECORDATORIO_3H_ENVIADO, RECORDATORIO_1H_ENVIADO
    global PODIO_1H_ENVIADO, PERFECTA_ANUNCIADA
    global RESUMEN_SEMANA_CWL_ENVIADO

    guerra_normal = obtener_guerra_normal()

    # ==========================================
    # MODO A: GUERRA NORMAL ACTIVA
    # ==========================================
    if guerra_normal:
        estado_actual = guerra_normal.get("state")
        war_key = guerra_normal.get("warTag")
        mi_clan, rival = guerra_normal.get("clan", {}), guerra_normal.get("opponent", {})

        if not BOT_INICIALIZADO:
            ESTADO_NORMAL_ANTERIOR = estado_actual
            GUERRA_ACTIVA_KEY = war_key
            ULTIMA_GUERRA_NORMAL = guerra_normal
            if estado_actual == "inWar":
                for m in mi_clan.get("members", []):
                    ATAQUES_REGISTRADOS[m.get("tag")] = len(m.get("attacks", []))
                for r in rival.get("members", []):
                    ATAQUES_RIVALES_REGISTRADOS[r.get("tag")] = len(r.get("attacks", []))
                _sincronizar_flags_tiempo_inicial(guerra_normal)
            elif estado_actual == "warEnded":
                GUERRAS_FIN_ANUNCIADAS.add(war_key)
            BOT_INICIALIZADO = True
            return

        if estado_actual == "preparation" and war_key not in PREPARACIONES_ANUNCIADAS:
            PREPARACIONES_ANUNCIADAS.add(war_key)
            enviar_autonomo(f"🔎 *¡NUEVA GUERRA ENCONTRADA!*\nLuni ha entrado en fase de preparación contra {rival.get('name', 'Rival')}.")
            enviar_autonomo(generar_rival(guerra_normal))
            ATAQUES_REGISTRADOS.clear()
            ATAQUES_RIVALES_REGISTRADOS.clear()
            RECORDATORIO_5H_ENVIADO = False
            RECORDATORIO_3H_ENVIADO = False
            RECORDATORIO_1H_ENVIADO = False
            PODIO_1H_ENVIADO = False
            PERFECTA_ANUNCIADA = False

        elif estado_actual == "inWar":
            ULTIMA_GUERRA_NORMAL = guerra_normal
            if GUERRA_ACTIVA_KEY != war_key or ESTADO_NORMAL_ANTERIOR != "inWar":
                GUERRA_ACTIVA_KEY = war_key
                RECORDATORIO_5H_ENVIADO = False
                RECORDATORIO_3H_ENVIADO = False
                RECORDATORIO_1H_ENVIADO = False
                PODIO_1H_ENVIADO = False
                PERFECTA_ANUNCIADA = False
                ATAQUES_REGISTRADOS = {m.get("tag"): 0 for m in mi_clan.get("members", [])}
                ATAQUES_RIVALES_REGISTRADOS = {r.get("tag"): 0 for r in rival.get("members", [])}

                if war_key not in INICIOS_ANUNCIADOS:
                    INICIOS_ANUNCIADOS.add(war_key)
                    msg_inicio = (
                        f"🔥 *¡LA GUERRA HA COMENZADO!* 🔥\n\n🌕 {mi_clan.get('name', 'Luni')}\n🌑 vs {rival.get('name', 'Rival')}\n\n"
                        f"⏱️ Termina en: {calcular_tiempo(guerra_normal.get('endTime'))}\n────────────────\n"
                        f"✨ Análisis Estelar (Balance por TH)\n\n{generar_analisis_th(mi_clan, rival)}\n\n🌙 ¡Que la Luna guíe sus ataques!"
                    )
                    enviar_autonomo(msg_inicio)

            _procesar_eventos_en_guerra(guerra_normal)

        elif estado_actual == "warEnded" and war_key not in GUERRAS_FIN_ANUNCIADAS:
            GUERRAS_FIN_ANUNCIADAS.add(war_key)
            enviar_autonomo(generar_resultados_finales(mi_clan, rival, guerra_normal, terminada=True))
            enviar_autonomo(generar_podio(mi_clan, titulo="🏆 *TOP 5 FINAL DE GUERRA — {clan}* 🏆"))
            enviar_autonomo(generar_historial())
            ATAQUES_REGISTRADOS.clear()
            ATAQUES_RIVALES_REGISTRADOS.clear()

        ESTADO_NORMAL_ANTERIOR = estado_actual
        return

    if BOT_INICIALIZADO and ESTADO_NORMAL_ANTERIOR == "inWar" and ULTIMA_GUERRA_NORMAL:
        war_key = ULTIMA_GUERRA_NORMAL.get("warTag")
        if war_key not in GUERRAS_FIN_ANUNCIADAS:
            GUERRAS_FIN_ANUNCIADAS.add(war_key)
            mc = ULTIMA_GUERRA_NORMAL.get("clan", {})
            rv = ULTIMA_GUERRA_NORMAL.get("opponent", {})
            enviar_autonomo(generar_resultados_finales(mc, rv, ULTIMA_GUERRA_NORMAL, terminada=True))
            enviar_autonomo(generar_podio(mc, titulo="🏆 *TOP 5 FINAL DE GUERRA — {clan}* 🏆"))
            enviar_autonomo(generar_historial())
        ESTADO_NORMAL_ANTERIOR = "notInWar"
        ULTIMA_GUERRA_NORMAL = None
        ATAQUES_REGISTRADOS.clear()
        ATAQUES_RIVALES_REGISTRADOS.clear()

    # ==========================================
    # MODO B: LIGA DE GUERRAS (CWL)
    # ==========================================
    guerras_cwl, season, estado_liga, total_rondas = obtener_todas_guerras_cwl()
    if not guerras_cwl:
        if not BOT_INICIALIZADO:
            BOT_INICIALIZADO = True
        return

    if not BOT_INICIALIZADO:
        for g in guerras_cwl:
            st = g.get("state")
            wt = g.get("warTag")
            if st == "warEnded":
                GUERRAS_FIN_ANUNCIADAS.add(wt)
                INICIOS_ANUNCIADOS.add(wt)
                PREPARACIONES_ANUNCIADAS.add(wt)
            elif st == "inWar":
                GUERRA_ACTIVA_KEY = wt
                INICIOS_ANUNCIADOS.add(wt)
                PREPARACIONES_ANUNCIADAS.add(wt)
                for m in g.get("clan", {}).get("members", []):
                    ATAQUES_REGISTRADOS[m.get("tag")] = len(m.get("attacks", []))
                for r in g.get("opponent", {}).get("members", []):
                    ATAQUES_RIVALES_REGISTRADOS[r.get("tag")] = len(r.get("attacks", []))
                _sincronizar_flags_tiempo_inicial(g)
            elif st == "preparation":
                PREPARACIONES_ANUNCIADAS.add(wt)

        if estado_liga == "ended" or (total_rondas > 0 and len(guerras_cwl) == total_rondas and all(g.get("state") == "warEnded" for g in guerras_cwl)):
            RESUMEN_SEMANA_CWL_ENVIADO = season

        BOT_INICIALIZADO = True
        return

    # 1. Detectar días de CWL recién terminados (resultados van también a Avisos)
    for g in guerras_cwl:
        wt = g.get("warTag")
        if g.get("state") == "warEnded" and wt not in GUERRAS_FIN_ANUNCIADAS:
            GUERRAS_FIN_ANUNCIADAS.add(wt)
            mc, rv = g.get("clan", {}), g.get("opponent", {})
            dia = g.get("diaCWL", "?")

            msg_res_cwl = generar_resultados_finales(mc, rv, g, terminada=True)
            enviar_autonomo(msg_res_cwl)
            enviar_avisos(msg_res_cwl)
            enviar_autonomo(
                generar_podio_cwl_acumulado(
                    guerras_cwl,
                    titulo=f"🏆 *TOP 5 ACUMULADO AL CIERRE DEL DÍA {dia} ({{rango}}) — {{clan}}* 🏆"
                )
            )

    # 2. Detectar si terminó la semana completa de la Liga (resumen final va también a Avisos)
    liga_terminada = (
        estado_liga == "ended"
        or (total_rondas > 0 and len(guerras_cwl) == total_rondas and all(g.get("state") == "warEnded" for g in guerras_cwl))
    )
    if liga_terminada and RESUMEN_SEMANA_CWL_ENVIADO != season:
        RESUMEN_SEMANA_CWL_ENVIADO = season
        msg_resumen_liga = generar_resumen_semana_cwl(guerras_cwl)
        enviar_autonomo(msg_resumen_liga)
        enviar_avisos(msg_resumen_liga)
        enviar_autonomo(
            generar_podio_cwl_acumulado(
                guerras_cwl,
                titulo="🏅 *PODIO DEFINITIVO DE LA LIGA (PARA BONOS) — {clan}* 🏅"
            )
        )

    # 3. Detectar nuevos días en preparación (solo grupo habitual)
    for g in guerras_cwl:
        wt = g.get("warTag")
        if g.get("state") == "preparation" and wt not in PREPARACIONES_ANUNCIADAS:
            PREPARACIONES_ANUNCIADAS.add(wt)
            rv = g.get("opponent", {})
            enviar_autonomo(
                f"🔎 *¡NUEVA JORNADA DE LIGA EN PREPARACIÓN (DÍA {g.get('diaCWL', '?')})!*\n"
                f"El próximo rival de Luni será *{rv.get('name', 'Rival')}*."
            )
            enviar_autonomo(generar_rival(g))

    # 4. Revisar el día de CWL actualmente en combate
    en_guerra = [g for g in guerras_cwl if g.get("state") == "inWar"]
    if en_guerra:
        g_activa = en_guerra[-1]
        wt = g_activa.get("warTag")
        mc, rv = g_activa.get("clan", {}), g_activa.get("opponent", {})

        if GUERRA_ACTIVA_KEY != wt:
            GUERRA_ACTIVA_KEY = wt
            RECORDATORIO_5H_ENVIADO = False
            RECORDATORIO_3H_ENVIADO = False
            RECORDATORIO_1H_ENVIADO = False
            PODIO_1H_ENVIADO = False
            PERFECTA_ANUNCIADA = False
            ATAQUES_REGISTRADOS = {m.get("tag"): 0 for m in mc.get("members", [])}
            ATAQUES_RIVALES_REGISTRADOS = {r.get("tag"): 0 for r in rv.get("members", [])}

            if wt not in INICIOS_ANUNCIADOS:
                INICIOS_ANUNCIADOS.add(wt)
                msg_inicio = (
                    f"🔥 *¡COMENZÓ EL DÍA {g_activa.get('diaCWL', '?')} DE LA LIGA!* 🔥\n\n"
                    f"🌕 {mc.get('name', 'Luni')}\n🌑 vs {rv.get('name', 'Rival')}\n\n"
                    f"⏱️ Termina en: {calcular_tiempo(g_activa.get('endTime'))}\n────────────────\n"
                    f"✨ Análisis Estelar (Balance por TH)\n\n{generar_analisis_th(mc, rv)}\n\n🌙 ¡Que la Luna guíe sus ataques!"
                )
                enviar_autonomo(msg_inicio)

        _procesar_eventos_en_guerra(g_activa, guerras_cwl=guerras_cwl)

# ==========================================
# 🎮 COMANDOS
# ==========================================

def cmd_time():
    guerra = obtener_datos_guerra()
    if guerra.get("state") == "notInWar": return "🌙 Luni no está en guerra ni en liga."
    if guerra.get("state") == "warEnded": return "🌙 La batalla ya terminó."
    fase = "⏳ La batalla *COMIENZA* en:" if guerra.get("state") == "preparation" else "⏰ La batalla *TERMINA* en:"
    return f"⏳ *REPORTE DE TIEMPO* ⏳\n\n⚔️ *{guerra.get('clan', {}).get('name', 'Luni')}* vs *{guerra.get('opponent', {}).get('name', 'Rival')}*\n\n{fase} {calcular_tiempo(guerra.get('startTime' if guerra.get('state') == 'preparation' else 'endTime'))}"

def cmd_guerra():
    guerra = obtener_datos_guerra()
    estado = guerra.get("state")
    if estado == "notInWar": return "🌙 No hay guerra activa."

    if guerra.get("isCWL", False):
        return "🏆 Luni se encuentra disputando la Liga de Guerras de Clanes (CWL). Usa el comando *!cwl* para ver el estado."

    mi_clan, rival = guerra.get("clan", {}), guerra.get("opponent", {})
    analisis_th = generar_analisis_th(mi_clan, rival)

    if estado == "preparation":
        return (f"⏳ *FASE DE PREPARACIÓN* ⏳\n\n⚔️ *{mi_clan.get('name', 'Luni')}* vs *{rival.get('name', 'Rival')}*\n\n"
                f"⏳ La batalla *COMIENZA* en: *{calcular_tiempo(guerra.get('startTime'))}*\n────────────────\n"
                f"✨ Balance de Ayuntamientos (TH)\n\n{analisis_th}\n\n¡Preparen sus aldeas!")

    if estado == "warEnded":
        _, banner = evaluar_resultado_guerra(mi_clan, rival)
        return (f"🏁 *GUERRA TERMINADA* 🏁\n\n🏆 *{banner}*\n\n"
                f"🏰 *{mi_clan.get('name', 'Luni')}*: {mi_clan.get('stars', 0)} ⭐ ({mi_clan.get('destructionPercentage', 0):.2f}%)\n"
                f"🆚\n🏰 *{rival.get('name', 'Rival')}*: {rival.get('stars', 0)} ⭐ ({rival.get('destructionPercentage', 0):.2f}%)\n\n"
                f"⚔️ Usa *!resultados* o *!podio* para ver el detalle.")

    return (f"🔥 *ESTADO DE LA GUERRA* 🔥\n\n🏰 *{mi_clan.get('name', 'Luni')}*: {mi_clan.get('stars', 0)} ⭐ ({mi_clan.get('destructionPercentage', 0):.2f}%)\n"
            f"🆚\n🏰 *{rival.get('name', 'Rival')}*: {rival.get('stars', 0)} ⭐ ({rival.get('destructionPercentage', 0):.2f}%)\n"
            f"────────────────\n✨ Balance de Ayuntamientos (TH)\n\n{analisis_th}\n\n⚔️ Usa !resultados para ver el detalle.")

def cmd_cwl():
    guerra_normal = obtener_guerra_normal()
    if guerra_normal:
        return "⚔️ Luni se encuentra en una Guerra de Clanes normal. Usa el comando *!guerra* para ver el estado."

    guerras_cwl, _, estado_liga, total_rondas = obtener_todas_guerras_cwl()
    if not guerras_cwl:
        return "🌙 No hay Liga activa."

    en_guerra = [g for g in guerras_cwl if g.get("state") == "inWar"]
    en_prep = [g for g in guerras_cwl if g.get("state") == "preparation"]
    terminadas = [g for g in guerras_cwl if g.get("state") == "warEnded"]

    record_linea = generar_record_cwl_linea(guerras_cwl)
    record_bloque = f"\n{record_linea}\n" if record_linea else "\n"

    if en_guerra:
        guerra = en_guerra[-1]
        mi_clan, rival = guerra.get("clan", {}), guerra.get("opponent", {})
        analisis_th = generar_analisis_th(mi_clan, rival)
        return (f"🏆 *ESTADO DE LA LIGA — DÍA {guerra.get('diaCWL', '?')}* 🏆\n"
                f"{record_bloque}\n"
                f"🏰 *{mi_clan.get('name', 'Luni')}*: {mi_clan.get('stars', 0)} ⭐ ({mi_clan.get('destructionPercentage', 0):.2f}%)\n"
                f"🆚\n🏰 *{rival.get('name', 'Rival')}*: {rival.get('stars', 0)} ⭐ ({rival.get('destructionPercentage', 0):.2f}%)\n"
                f"⏰ Termina en: *{calcular_tiempo(guerra.get('endTime'))}*\n"
                f"────────────────\n✨ Balance de Ayuntamientos (TH)\n\n{analisis_th}\n\n"
                f"⚔️ Usa *!resultados* o *!podio* para ver el detalle.")

    if en_prep:
        guerra = en_prep[0]
        mi_clan, rival = guerra.get("clan", {}), guerra.get("opponent", {})
        analisis_th = generar_analisis_th(mi_clan, rival)
        return (f"⏳ *PREPARACIÓN DE LIGA — DÍA {guerra.get('diaCWL', '?')}* ⏳\n"
                f"{record_bloque}\n"
                f"🏆 *{mi_clan.get('name', 'Luni')}* vs *{rival.get('name', 'Rival')}*\n\n"
                f"⏳ La batalla *COMIENZA* en: *{calcular_tiempo(guerra.get('startTime'))}*\n────────────────\n"
                f"✨ Balance de Ayuntamientos (TH)\n\n{analisis_th}\n\n¡Preparen sus aldeas!")

    if terminadas:
        return generar_resumen_semana_cwl(guerras_cwl) + "\n\n🏆 Usa *!podio* para ver el Top 5 acumulado de la Liga."

    return "🌙 No hay Liga activa."

def cmd_resultados():
    guerra = obtener_datos_guerra()
    estado = guerra.get("state")
    if estado == "notInWar": return "🌙 No hay guerra activa."
    if estado == "preparation": return "🌙 La batalla está en fase de *Preparación*. Aún no hay ataques."
    return generar_resultados_finales(guerra.get("clan", {}), guerra.get("opponent", {}), guerra, terminada=(estado == "warEnded"))

def cmd_ataques():
    guerra = obtener_datos_guerra()
    estado = guerra.get("state")
    if estado == "notInWar": return "🌙 No hay guerra activa."
    if estado == "preparation": return "🌙 La batalla está en fase de *Preparación*. Todos los ataques están pendientes."
    if estado == "warEnded": return "🌙 La batalla ya terminó. Usa *!resultados* para ver el marcador final."
    return generar_mensaje_pendientes(guerra, horas_restantes=None)

def cmd_podio():
    guerra_normal = obtener_guerra_normal()
    if guerra_normal:
        if guerra_normal.get("state") == "preparation":
            return "🌙 La guerra está en preparación. ¡Aún no hay ataques para el podio!"
        return generar_podio(guerra_normal.get("clan", {}))

    guerras_cwl, _, _, _ = obtener_todas_guerras_cwl()
    if guerras_cwl:
        return generar_podio_cwl_acumulado(guerras_cwl)

    return "🌙 No hay guerra ni Liga activa para armar el podio."

def cmd_limpieza():
    guerra = obtener_datos_guerra()
    if guerra.get("state") == "notInWar": return "🌙 No hay guerra activa."
    if guerra.get("state") == "preparation": return "🌙 La batalla aún no comienza."
    return generar_limpieza(guerra)

def cmd_rival():
    guerra = obtener_datos_guerra()
    if guerra.get("state") == "notInWar": return "🌙 No hay guerra activa."
    return generar_rival(guerra)

def cmd_historial():
    return generar_historial()

def _es_admin(sender):
    if not ADMIN_WHATSAPP:
        return False
    return sender == ADMIN_WHATSAPP

def _ejecutar_comando_en_hilo(chat_id, sender, texto_limpio):
    comando = texto_limpio.lower()
    try:
        if comando in ["!time", "!tiempo"]:
            enviar_whatsapp(chat_id, cmd_time())
        elif comando == "!guerra":
            enviar_whatsapp(chat_id, cmd_guerra())
        elif comando == "!cwl":
            enviar_whatsapp(chat_id, cmd_cwl())
        elif comando == "!resultados":
            enviar_whatsapp(chat_id, cmd_resultados())
        elif comando == "!ataques":
            enviar_whatsapp(chat_id, cmd_ataques())
        elif comando == "!podio":
            enviar_whatsapp(chat_id, cmd_podio())
        elif comando == "!limpieza":
            enviar_whatsapp(chat_id, cmd_limpieza())
        elif comando == "!rival":
            enviar_whatsapp(chat_id, cmd_rival())
        elif comando == "!historial":
            enviar_whatsapp(chat_id, cmd_historial())
        elif comando == "!tropas" or comando.startswith("!tropas "):
            enviar_whatsapp(chat_id, cmd_tropas(comando))
        elif comando == "!cosmo" or comando.startswith("!cosmo "):
            enviar_whatsapp(chat_id, cmd_cosmo(texto_limpio, chat_id=chat_id))
        elif comando == "!chatid":
            if not _es_admin(sender):
                print(f"🚫 Intento no autorizado de !chatid por: {sender}")
                return
            print(f"🆔 CHAT_ID detectado ({sender}): {chat_id}")
            enviar_whatsapp(chat_id, f"🆔 El ID de este chat es:\n`{chat_id}`")
        elif comando == "!ip":
            if not _es_admin(sender):
                print(f"🚫 Intento no autorizado de !ip por: {sender}")
                return
            ip_actual = requests.get("https://api.ipify.org", timeout=10).text
            enviar_whatsapp(chat_id, f"🌐 Mi IP local es: {ip_actual}")
        elif comando.startswith("!token "):
            if not _es_admin(sender):
                print(f"🚫 Intento no autorizado de !token por: {sender}")
                return
            nuevo_token = texto_limpio[7:].strip()
            HEADERS["Authorization"] = f"Bearer {nuevo_token}"
            with COC_CACHE_LOCK:
                COC_ENDPOINT_CACHE.clear()
            enviar_whatsapp(chat_id, "✅ Token de Supercell actualizado en caliente y caché reiniciada.")
        elif comando == "!debug":
            if not _es_admin(sender):
                print(f"🚫 Intento no autorizado de !debug por: {sender}")
                return
            res = consultar_api_coc(f"clans/%23{TAG_CLAN}/currentwar/leaguegroup", forzar=True)
            if res:
                enviar_whatsapp(chat_id, f"📡 Diagnóstico Supercell:\nCódigo: {res.status_code}\nDetalle: {res.text[:150]}")
            else:
                enviar_whatsapp(chat_id, "📡 Diagnóstico Supercell:\nSin respuesta de red.")
    except Exception as e:
        print(f"⚠️ Error ejecutando comando '{comando}': {e}")

# ==========================================
# 🚀 BUCLE PRINCIPAL
# ==========================================

def _vigilar_seguro():
    with VIGILANTE_LOCK:
        try:
            verificar_cambios_guerra()
        except Exception as e:
            print(f"⚠️ Error en el vigilante: {e}")

def procesar_mensajes():
    global ULTIMA_REVISION
    print("🔭 Cosmo (Bot de Luni) operando limpio en local/nube...")
    while True:
        ahora = time.time()
        if ahora - ULTIMA_REVISION >= INTERVALO_REVISION:
            ULTIMA_REVISION = ahora
            threading.Thread(target=_vigilar_seguro, daemon=True).start()

        url = f"{GREEN_API_URL}{ID_INSTANCE}/receiveNotification/{API_TOKEN}"
        try:
            res = requests.get(url, timeout=20)
            if res.status_code == 200 and res.json():
                datos = res.json()
                receipt_id = datos.get("receiptId")
                try:
                    body = datos.get("body", {})
                    if body.get("typeWebhook") in ["incomingMessageReceived", "outgoingMessageReceived"]:
                        sender_data = body.get("senderData", {})
                        chat_id = sender_data.get("chatId")
                        sender = sender_data.get("sender", "")
                        msg_data = body.get("messageData", {})
                        tipo_msg = msg_data.get("typeMessage", "")

                        texto = ""
                        if tipo_msg == "textMessage":
                            texto = msg_data.get("textMessageData", {}).get("textMessage", "")
                        elif tipo_msg == "extendedTextMessage":
                            texto = msg_data.get("extendedTextMessageData", {}).get("text", "")

                        texto_limpio = texto.strip()
                        if texto_limpio.startswith("!"):
                            print(f"➤ Comando leído ({sender}): {texto_limpio}")
                            threading.Thread(
                                target=_ejecutar_comando_en_hilo,
                                args=(chat_id, sender, texto_limpio),
                                daemon=True
                            ).start()
                finally:
                    borrar_notificacion(receipt_id)

        except requests.exceptions.RequestException as e:
            print(f"⚠️ Error de red con Green API: {e}")
        except Exception as e:
            print(f"⚠️ Error general: {e}")

        time.sleep(3)

if __name__ == "__main__":
    threading.Thread(target=mantener_vivo, daemon=True).start()
    procesar_mensajes()
