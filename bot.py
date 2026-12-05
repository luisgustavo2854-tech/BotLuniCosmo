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
CHAT_ID_GRUPO = os.getenv("CHAT_ID_GRUPO", "") # Se usa para los mensajes autónomos

# IA Groq (para !cosmo y comentarios de ataques)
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

def mantener_vivo():
    puerto = int(os.environ.get("PORT", 10000))
    httpd = HTTPServer(('0.0.0.0', puerto), ServidorFalso)
    print(f"🌐 Servidor falso escuchando en el puerto {puerto}...")
    httpd.serve_forever()

# ==========================================
# 🧠 MEMORIA DEL VIGILANTE Y CACHÉ CWL
# ==========================================
BOT_INICIALIZADO = False
GUERRA_ACTIVA_KEY = None
ESTADO_NORMAL_ANTERIOR = "desconocido"
ULTIMA_GUERRA_NORMAL = None

ATAQUES_REGISTRADOS = {}
RECORDATORIO_5H_ENVIADO = False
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

# ==========================================
# 🤖 CONEXIÓN DIRECTA A GROQ (!cosmo)
# ==========================================

def llamar_groq(prompt, system_instruction=None, max_tokens=1024, temperature=0.8):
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
                except:
                    detalle = res.text[:120]
                ultimo_error = f"HTTP {res.status_code}: {detalle}"
                print(f"⚠️ Error Groq ({modelo}): {ultimo_error}")
                if res.status_code == 401:
                    break
        except Exception as e:
            ultimo_error = f"Error de red: {str(e)[:100]}"
            print(f"⚠️ Excepción Groq: {e}")

    return None, ultimo_error

def generar_comentario_ataque(atacante, defensor, estrellas, dest, duracion):
    if not GROQ_API_KEY:
        return None
    mins, segs = divmod(int(duracion), 60)
    nombre_atk = atacante.get("name", "Jugador")
    es_ingrid = "ingrid" in nombre_atk.lower()

    system_msg = (
        "Eres Cosmo, el bot respetuoso y alentador del clan Luni de Clash of Clans en WhatsApp. "
        "Escribe UN solo comentario breve (máximo 16 palabras) en español latino, sin comillas y con máximo 1 emoji.\n"
        "Reglas obligatorias:\n"
        "- PROHIBIDO burlarte, usar sarcasmo, insultar, regañar o decir que alguien jugó mal.\n"
        "- Si sacó 3 estrellas: felicita con buena onda y destaca el resultado.\n"
        "- Si sacó 0, 1 o 2 estrellas: motiva con empatía, da ánimo y destaca algo positivo "
        "(las estrellas sumadas, el porcentaje de destrucción, la dificultad de la base rival o el compromiso de atacar). Nunca culpes al jugador.\n"
        "- REGLA DE LÍDER: Cualquier cuenta de Ingrid (Ingrid, Queen Ingrid, Princess Ingrid, etc.) es la líder del clan; "
        "trátala SIEMPRE con total respeto, admiración y apoyo."
    )
    nota_lider = "\nNota: Esta atacante es Ingrid, la líder del clan. Trátala con máximo respeto y apoyo." if es_ingrid else ""
    prompt = (
        f"Atacante: {nombre_atk} (TH{atacante.get('townhallLevel', '?')}) vs "
        f"Defensor: {defensor.get('name', 'Rival')} (TH{defensor.get('townhallLevel', '?')}). "
        f"Resultado: {estrellas} estrellas, {dest}% de destrucción en {mins}m {segs}s.{nota_lider}"
    )
    texto, _ = llamar_groq(prompt, system_instruction=system_msg, max_tokens=400, temperature=0.55)
    if texto:
        return texto.strip('"').strip("'").replace("**", "*").replace("\n", " ")
    return None

CLAN_CACHE_DATA = None
CLAN_CACHE_TS = 0
CWL_GROUP_CACHE = None
CWL_GROUP_TS = 0

def _norm(texto):
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", texto or "")
        if not unicodedata.combining(c)
    )
    return re.sub(r"[^a-z0-9]+", " ", sin_acentos.lower()).strip()

def _obtener_clan_cached():
    global CLAN_CACHE_DATA, CLAN_CACHE_TS
    if CLAN_CACHE_DATA and (time.time() - CLAN_CACHE_TS) < 600:
        return CLAN_CACHE_DATA, None
    res = consultar_api_coc(f"clans/%23{TAG_CLAN}")
    if res and res.status_code == 200:
        CLAN_CACHE_DATA = res.json()
        CLAN_CACHE_TS = time.time()
        return CLAN_CACHE_DATA, None
    codigo = res.status_code if res else "sin respuesta"
    return CLAN_CACHE_DATA, f"HTTP {codigo}"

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

def _buscar_miembros_en_texto(pregunta, miembros):
    q_esp = f" {_norm(pregunta)} "
    q_comp = q_esp.replace(" ", "")
    ignorar = {
        "clan", "luni", "cosmo", "nivel", "tiene", "como", "quien", "heroes", "heroe",
        "tropas", "tropa", "lista", "nuestro", "guerra", "liga", "tiempo", "clanes", "estrellas"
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

def _perfil_vivo(tag_sin_hash):
    res = consultar_api_coc(f"players/%23{tag_sin_hash}")
    if not res or res.status_code != 200:
        return None
    d = res.json()

    heroes = []
    for h in d.get("heroes", []):
        if h.get("village") != "home":
            continue
        eq = ", ".join(f"{e.get('name')} Nv.{e.get('level')}" for e in h.get("equipment", []))
        heroes.append(f"{h.get('name')} Nv.{h.get('level')}" + (f" [{eq}]" if eq else ""))

    tropas = [f"{t.get('name')} Nv.{t.get('level')}" for t in d.get("troops", []) if t.get("village") == "home" and not t.get("superTroopIsActive")]
    hechizos = [f"{s.get('name')} Nv.{s.get('level')}" for s in d.get("spells", []) if s.get("village") == "home"]

    return (
        f"PERFIL DE {d.get('name')} (TH{d.get('townHallLevel')}, {d.get('trophies', 0)} copas, {d.get('warStars', 0)}⭐ guerra):\n"
        f"- Héroes: {' | '.join(heroes) if heroes else 'Ninguno'}\n"
        f"- Tropas/Asedios/Mascotas: {', '.join(tropas)}\n"
        f"- Hechizos: {', '.join(hechizos)}"
    )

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
            f"- Marcador: {mc.get('name', 'Luni')} {mc.get('stars', 0)}⭐ ({mc.get('destructionPercentage', 0):.2f}%) vs {rv.get('name', 'Rival')} {rv.get('stars', 0)}⭐ ({rv.get('destructionPercentage', 0):.2f}%)",
            f"- Balance TH:\n{generar_analisis_th(mc, rv)}"
        ]

        if estado in ("inWar", "warEnded"):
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

    lineas_cwl = [
        f"LIGA CWL (Temporada {season} — Día actual: {dia_actual} de {total_rondas} — Estado del día: {estado_act}):",
        f"- Tiempo del Día {dia_actual}: {tiempo_dia} (quedan {dias_restantes_despues} días completos adicionales después de esta ronda para cerrar toda la CWL)",
        f"- Marcador Día {dia_actual}: {mc.get('name', 'Luni')} {mc.get('stars', 0)}⭐ ({mc.get('destructionPercentage', 0):.2f}%) vs {rv.get('name', 'Rival')} {rv.get('stars', 0)}⭐ ({rv.get('destructionPercentage', 0):.2f}%)"
    ]
    if record:
        lineas_cwl.append(f"- {record}")

    dias_resumen = []
    for g in guerras_cwl:
        g_mc, g_rv = g.get("clan", {}), g.get("opponent", {})
        dias_resumen.append(
            f"  • Día {g.get('diaCWL')}: vs {g_rv.get('name', 'Rival')} [{g.get('state')}] -> {g_mc.get('stars', 0)}⭐ ({g_mc.get('destructionPercentage', 0):.1f}%) vs {g_rv.get('stars', 0)}⭐ ({g_rv.get('destructionPercentage', 0):.1f}%)"
        )
    lineas_cwl.append("- Jornadas de Luni:\n" + "\n".join(dias_resumen))
    lineas_cwl.append(f"- Balance TH Día {dia_actual}:\n{generar_analisis_th(mc, rv)}")

    if estado_act == "inWar":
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

    # Desglose de estrellas por jugador a lo largo de toda la CWL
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
                j["dias"].append(f"D{dia}:{est}⭐({formatear_porcentaje(dst)})")
            else:
                j["dias"].append(f"D{dia}:sin atacar")

    if jugadores_cwl:
        ordenados = sorted(jugadores_cwl.values(), key=lambda x: (x["estrellas"], x["dest"]), reverse=True)
        det_jug = [
            f"  • {j['nombre']} (TH{j['th']}): {j['estrellas']}⭐ total, {formatear_porcentaje(j['dest'])} dest [{j['atqs']}/{j['alineado']} atq] -> {', '.join(j['dias'])}"
            for j in ordenados
        ]
        lineas_cwl.append("- ESTRELLAS POR JUGADOR EN ESTA CWL:\n" + "\n".join(det_jug))

    bloques.append("\n".join(lineas_cwl))

    # Lista de los 8 clanes del grupo CWL con su distribución de THs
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
                clanes_txt.append(f"  • {c.get('name', '?')} (Nv.{c.get('clanLevel', '?')}, {len(miembros_c)} inscritos) [{etiqueta}]: {th_str}")
            bloques.append("\n".join(clanes_txt))

    return bloques

def cmd_cosmo(texto_original):
    pregunta = texto_original[6:].strip()
    if not pregunta:
        pregunta = "Preséntate brevemente como Cosmo, el bot del clan Luni, y menciona algunos de tus comandos."

    bloques = []
    clan_data, err_coc = _obtener_clan_cached()

    if clan_data:
        miembros = clan_data.get("memberList", [])
        lista = ", ".join(f"{m.get('name')} (TH{m.get('townHallLevel', '?')}, don:{m.get('donations', 0)})" for m in miembros)
        bloques.append(
            f"CLAN {clan_data.get('name', 'Luni')} (Nv.{clan_data.get('clanLevel')}, Liga: {clan_data.get('warLeague', {}).get('name', '?')}, Racha: {clan_data.get('warWinStreak', 0)}):\n"
            f"Miembros ({len(miembros)}): {lista}"
        )

        for m in _buscar_miembros_en_texto(pregunta, miembros):
            perfil = _perfil_vivo(m.get("tag", "").replace("#", ""))
            if perfil:
                bloques.append(perfil)
    elif err_coc:
        bloques.append(f"AVISO API SUPERCELL: No se pudo leer el clan ({err_coc}). Si es 403, falta actualizar !token.")

    q_norm = _norm(pregunta)
    palabras_batalla = (
        "guerra", "cwl", "liga", "rival", "rivales", "ataque", "ataques", "atacar", "atacado",
        "falta", "faltan", "pendiente", "marcador", "estrella", "estrellas", "tiempo", "time",
        "hora", "horas", "termina", "queda", "quedan", "dia", "dias", "podio", "mvp", "limpieza",
        "resultado", "resultados", "manco", "mejor", "peor", "ganando", "perdiendo", "vamos",
        "clanes", "enfrent", "grupo", "oponente", "th", "ths", "ayuntamiento", "tabla", "ronda"
    )
    palabras_grupo_cwl = (
        "clanes", "grupo", "enfrent", "rivales", "oponente", "oponentes", "th", "ths",
        "ayuntamiento", "ayuntamientos", "toca", "tocan", "proximo", "siguiente", "siguientes",
        "tabla", "cwl", "liga"
    )

    if any(p in q_norm for p in palabras_batalla):
        necesita_grupo = any(p in q_norm for p in palabras_grupo_cwl)
        bloques.extend(_construir_contexto_batalla_y_cwl(incluir_clanes_cwl=necesita_grupo))

    system_msg = (
        "Eres Cosmo, el bot oficial del clan Luni de Clash of Clans en WhatsApp.\n"
        "ESTILO OBLIGATORIO:\n"
        "- Sé breve, directo y conciso. Responde ÚNICAMENTE lo que te pidieron, sin rodeos.\n"
        "- NO agregues saludos largos, chistes, comentarios extra, regaños ni preguntas de cierre.\n"
        "- PROHIBIDO burlarte, ser sarcástico, criticar jugadores o decir que alguien es malo o flojo.\n"
        "- Si analizas estadísticas o derrotas, hazlo de forma objetiva, constructiva y alentadora, sin señalar ni herir a nadie.\n"
        "- Si alguien hace una pregunta en tono de broma para señalar al 'peor' o 'más manco', responde breve y con respeto sin atacar a ningún miembro.\n"
        "- REGLA DE LÍDER: Cualquier cuenta de Ingrid (Ingrid, Queen Ingrid, Princess Ingrid, etc.) es la líder del clan. "
        "Trátala SIEMPRE con absoluto respeto, nunca bromeés sobre ella, nunca digas que debe carrear y NO la menciones si el usuario no preguntó por ella.\n"
        "- Formato WhatsApp: usa *negritas* con un solo asterisco (nunca **doble** ni ##) y usa '• ' para listas (nunca '* ').\n"
        "TUS COMANDOS REALES: !time / !tiempo, !guerra, !cwl, !resultados, !ataques, !podio, !limpieza, !rival, !historial, !tropas y !cosmo.\n"
        "DATOS DE SUPERCELL: Todo lo del bloque DATOS EN VIVO DE SUPERCELL son datos reales y públicos del juego. "
        "Úsalos exactamente como vienen (sin inventar números) y usa nombres oficiales en español "
        "(Rey Bárbaro, Reina Arquera, Gran Centinela, Campeona Real, Príncipe Esbirro, Duque Dragón)."
    )

    prompt = f"DATOS EN VIVO DE SUPERCELL:\n{chr(10).join(bloques)}\n\nPREGUNTA:\n{pregunta}"
    respuesta, error = llamar_groq(prompt, system_instruction=system_msg, max_tokens=900, temperature=0.35)
    if respuesta:
        respuesta = re.sub(r"(?m)^\s*\*\s+", "• ", respuesta)
        respuesta = respuesta.replace("**", "*")
        return f"🔭 *Cosmo:*\n{respuesta}"

    return f"🔭 No pude conectar con Groq ({error})."

# ==========================================
# 🛠️ FUNCIONES DE SUPERCELL
# ==========================================

def consultar_api_coc(endpoint):
    url = f"https://api.clashofclans.com/v1/{endpoint}"
    try:
        res = requests.get(url, headers=HEADERS, timeout=15)
        return res
    except:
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
    except:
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
        if not ataques_hechos: continue
        
        ataques_registrados = True
        msg += f"👤 {m.get('mapPosition')}. {m.get('name')}\n"
        for atk in ataques_hechos:
            def_pos = rival_map.get(atk.get("defenderTag"), "?")
            estrellas = atk.get("stars", 0)
            stars_str = "⭐" * estrellas if estrellas > 0 else "0 ⭐"
            dest_str = formatear_porcentaje(atk.get("destructionPercentage", 0))
            msg += f"🎯 {def_pos}. • {stars_str} • {dest_str}\n"
        msg += "\n"

    if not ataques_registrados: msg += "Aún no hay ataques registrados en esta batalla."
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
            
    if not atacantes: return "🌙 Aún no hay ataques registrados para armar el podio."
        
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

def generar_mensaje_pendientes(guerra, es_automatico=True):
    mi_clan, rival = guerra.get("clan", {}), guerra.get("opponent", {})
    titulo = "⏰ *¡ATENCIÓN! ÚLTIMAS 5 HORAS* ⏰" if es_automatico else "📋 *REPORTE DE ATAQUES PENDIENTES* 📋"
    
    es_cwl = guerra.get("isCWL", False)
    ataques_permitidos = 1 if es_cwl else guerra.get("attacksPerMember", 2)
    tipo_guerra = f"Liga de Guerras — Día {guerra.get('diaCWL', '?')}" if es_cwl else "Guerra de Clanes"
    
    msg = f"{titulo}\n\n🏆 Pendientes\n🏟️ {tipo_guerra}\n"
    msg += f"⭐ Equipo: {mi_clan.get('stars', 0)} | Rival: {rival.get('stars', 0)}\n"
    msg += f"⏰ Tiempo: {calcular_tiempo(guerra.get('endTime'))}\n\n⚔️ Faltan por atacar:\n\n"
    
    membros = sorted(mi_clan.get("members", []), key=lambda x: x.get("mapPosition", 999))
    todos_atacaron = True
    
    for m in membros:
        faltan = ataques_permitidos - len(m.get("attacks", []))
        if faltan > 0:
            todos_atacaron = False
            emoji = "🌕" if faltan == 2 or ataques_permitidos == 1 else "🌗"
            msg += f"#{m.get('mapPosition')} {m.get('name')} | {faltan}{emoji}\n"
            
    if todos_atacaron: msg += "¡Todo el clan ha hecho sus ataques! 🎉\n"
    return msg.strip()

# ==========================================
# 📱 FUNCIONES DE WHATSAPP
# ==========================================

def enviar_whatsapp(chat_id, mensaje):
    url = f"{GREEN_API_URL}{ID_INSTANCE}/sendMessage/{API_TOKEN}"
    requests.post(url, json={"chatId": chat_id, "message": mensaje})

def borrar_notificacion(receipt_id):
    requests.delete(f"{GREEN_API_URL}{ID_INSTANCE}/deleteNotification/{API_TOKEN}/{receipt_id}")

def enviar_autonomo(mensaje):
    if CHAT_ID_GRUPO: enviar_whatsapp(CHAT_ID_GRUPO, mensaje)

# ==========================================
# 🤖 EL VIGILANTE (EVENTOS AUTÓNOMOS)
# ==========================================

def _procesar_eventos_en_guerra(guerra, guerras_cwl=None):
    global ATAQUES_REGISTRADOS, RECORDATORIO_5H_ENVIADO, PODIO_1H_ENVIADO, PERFECTA_ANUNCIADA

    mi_clan, rival = guerra.get("clan", {}), guerra.get("opponent", {})
    nombre_clan = mi_clan.get("name", "Luni")
    es_cwl = guerra.get("isCWL", False)

    # 1. Detectar nuevos ataques y comentar con Groq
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

                comentario = generar_comentario_ataque(m, defensor, estrellas, dest, duracion)

                msg_atk = (
                    f"⚔️ *NUEVO ATAQUE*\n\n"
                    f"👤 {m.get('mapPosition', '?')}. {m.get('name', '?')}\n"
                    f"🎯 {defensor.get('mapPosition', '?')}. {defensor.get('name', 'Desconocido')} • {stars_str} • {dest_str}\n"
                    f"⏱️ {mins}m {segs}s"
                )
                if comentario:
                    msg_atk += f"\n\n💬 _{comentario}_"
                enviar_autonomo(msg_atk)

        ATAQUES_REGISTRADOS[tag] = act_len

    # 2. Guerra perfecta
    max_estrellas = guerra.get("teamSize", 0) * 3
    if mi_clan.get('stars', 0) == max_estrellas and max_estrellas > 0 and not PERFECTA_ANUNCIADA:
        enviar_autonomo("🌟 *¡GUERRA PERFECTA ALCANZADA!* 🌟\nEl clan logró todas las estrellas posibles.")
        PERFECTA_ANUNCIADA = True

    restante = obtener_segundos_restantes(guerra.get("endTime"))
    if restante is None or restante <= 0:
        return

    # 3. Recordatorio 5 horas (Pendientes + Limpieza)
    if restante <= 18000 and not RECORDATORIO_5H_ENVIADO:
        if mi_clan.get('stars', 0) < max_estrellas:
            enviar_autonomo(generar_mensaje_pendientes(guerra, es_automatico=True))
            enviar_autonomo(generar_limpieza(guerra))
        RECORDATORIO_5H_ENVIADO = True

    # 4. Alerta 1 hora antes de terminar (Marcador + Podio en vivo)
    if restante <= 3600 and not PODIO_1H_ENVIADO:
        e_luni, e_rival = mi_clan.get("stars", 0), rival.get("stars", 0)
        etiqueta = f"DÍA {guerra.get('diaCWL', '?')} DE LIGA" if es_cwl else "GUERRA"
        enviar_autonomo(
            f"⏳ *¡ÚLTIMA HORA — {etiqueta}!* ⏳\n"
            f"🏰 {nombre_clan}: {e_luni} ⭐ vs {rival.get('name', 'Rival')}: {e_rival} ⭐\n"
            f"⏰ Queda menos de 1 hora para cerrar el día."
        )
        if es_cwl and guerras_cwl:
            enviar_autonomo(generar_podio_cwl_acumulado(guerras_cwl, titulo="🏆 *PODIO ACUMULADO PREVIO AL CIERRE ({rango}) — {clan}* 🏆"))
        else:
            enviar_autonomo(generar_podio(mi_clan, titulo="🏆 *PODIO PREVIO AL CIERRE — {clan}* 🏆"))
        PODIO_1H_ENVIADO = True

def verificar_cambios_guerra():
    global BOT_INICIALIZADO, GUERRA_ACTIVA_KEY, ESTADO_NORMAL_ANTERIOR, ULTIMA_GUERRA_NORMAL
    global ATAQUES_REGISTRADOS, RECORDATORIO_5H_ENVIADO, PODIO_1H_ENVIADO, PERFECTA_ANUNCIADA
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
            elif estado_actual == "warEnded":
                GUERRAS_FIN_ANUNCIADAS.add(war_key)
            BOT_INICIALIZADO = True
            return

        if estado_actual == "preparation" and war_key not in PREPARACIONES_ANUNCIADAS:
            PREPARACIONES_ANUNCIADAS.add(war_key)
            enviar_autonomo(f"🔎 *¡NUEVA GUERRA ENCONTRADA!*\nLuni ha entrado en fase de preparación contra {rival.get('name', 'Rival')}.")
            enviar_autonomo(generar_rival(guerra_normal))
            ATAQUES_REGISTRADOS.clear()
            RECORDATORIO_5H_ENVIADO = False
            PODIO_1H_ENVIADO = False
            PERFECTA_ANUNCIADA = False

        elif estado_actual == "inWar":
            ULTIMA_GUERRA_NORMAL = guerra_normal
            if GUERRA_ACTIVA_KEY != war_key or ESTADO_NORMAL_ANTERIOR != "inWar":
                GUERRA_ACTIVA_KEY = war_key
                RECORDATORIO_5H_ENVIADO = False
                PODIO_1H_ENVIADO = False
                PERFECTA_ANUNCIADA = False
                ATAQUES_REGISTRADOS = {m.get("tag"): 0 for m in mi_clan.get("members", [])}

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
            elif st == "preparation":
                PREPARACIONES_ANUNCIADAS.add(wt)

        if estado_liga == "ended" or (total_rondas > 0 and len(guerras_cwl) == total_rondas and all(g.get("state") == "warEnded" for g in guerras_cwl)):
            RESUMEN_SEMANA_CWL_ENVIADO = season

        BOT_INICIALIZADO = True
        return

    # 1. Detectar días de CWL recién terminados
    for g in guerras_cwl:
        wt = g.get("warTag")
        if g.get("state") == "warEnded" and wt not in GUERRAS_FIN_ANUNCIADAS:
            GUERRAS_FIN_ANUNCIADAS.add(wt)
            mc, rv = g.get("clan", {}), g.get("opponent", {})
            dia = g.get("diaCWL", "?")

            enviar_autonomo(generar_resultados_finales(mc, rv, g, terminada=True))
            enviar_autonomo(
                generar_podio_cwl_acumulado(
                    guerras_cwl,
                    titulo=f"🏆 *TOP 5 ACUMULADO AL CIERRE DEL DÍA {dia} ({{rango}}) — {{clan}}* 🏆"
                )
            )

    # 2. Detectar si terminó la semana completa de la Liga
    liga_terminada = (
        estado_liga == "ended"
        or (total_rondas > 0 and len(guerras_cwl) == total_rondas and all(g.get("state") == "warEnded" for g in guerras_cwl))
    )
    if liga_terminada and RESUMEN_SEMANA_CWL_ENVIADO != season:
        RESUMEN_SEMANA_CWL_ENVIADO = season
        enviar_autonomo(generar_resumen_semana_cwl(guerras_cwl))
        enviar_autonomo(
            generar_podio_cwl_acumulado(
                guerras_cwl,
                titulo="🏅 *PODIO DEFINITIVO DE LA LIGA (PARA BONOS) — {clan}* 🏅"
            )
        )

    # 3. Detectar nuevos días en preparación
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
            PODIO_1H_ENVIADO = False
            PERFECTA_ANUNCIADA = False
            ATAQUES_REGISTRADOS = {m.get("tag"): 0 for m in mc.get("members", [])}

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
    return generar_mensaje_pendientes(guerra, es_automatico=False)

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

# ==========================================
# 🚀 BUCLE PRINCIPAL
# ==========================================

def procesar_mensajes():
    global ULTIMA_REVISION
    print("🔭 Cosmo (Bot de Luni) operando limpio en local/nube...")
    while True:
        ahora = time.time()
        if ahora - ULTIMA_REVISION > INTERVALO_REVISION:
            verificar_cambios_guerra()
            ULTIMA_REVISION = ahora

        url = f"{GREEN_API_URL}{ID_INSTANCE}/receiveNotification/{API_TOKEN}"
        try:
            res = requests.get(url, timeout=20)
            if res.status_code == 200 and res.json():
                datos = res.json()
                receipt_id = datos.get("receiptId")
                body = datos.get("body", {})

                if body.get("typeWebhook") in ["incomingMessageReceived", "outgoingMessageReceived"]:
                    chat_id = body.get("senderData", {}).get("chatId")
                    msg_data = body.get("messageData", {})
                    tipo_msg = msg_data.get("typeMessage", "")
                    
                    texto = ""
                    if tipo_msg == "textMessage": texto = msg_data.get("textMessageData", {}).get("textMessage", "")
                    elif tipo_msg == "extendedTextMessage": texto = msg_data.get("extendedTextMessageData", {}).get("text", "")

                    texto_limpio = texto.strip()
                    comando = texto_limpio.lower()
                    if comando:
                        print(f"➤ Comando leído: {comando}")
                        if comando in ["!time", "!tiempo"]: enviar_whatsapp(chat_id, cmd_time())
                        elif comando == "!guerra": enviar_whatsapp(chat_id, cmd_guerra())
                        elif comando == "!cwl": enviar_whatsapp(chat_id, cmd_cwl())
                        elif comando == "!resultados": enviar_whatsapp(chat_id, cmd_resultados())
                        elif comando == "!ataques": enviar_whatsapp(chat_id, cmd_ataques())
                        elif comando == "!podio": enviar_whatsapp(chat_id, cmd_podio())
                        elif comando == "!limpieza": enviar_whatsapp(chat_id, cmd_limpieza())
                        elif comando == "!rival": enviar_whatsapp(chat_id, cmd_rival())
                        elif comando == "!historial": enviar_whatsapp(chat_id, cmd_historial())
                        elif comando == "!tropas" or comando.startswith("!tropas "): enviar_whatsapp(chat_id, cmd_tropas(comando))
                        elif comando == "!cosmo" or comando.startswith("!cosmo "): enviar_whatsapp(chat_id, cmd_cosmo(texto_limpio))
                        elif comando == "!ip": enviar_whatsapp(chat_id, f"🌐 Mi IP local es: {requests.get('https://api.ipify.org').text}")
                        elif comando.startswith("!token "):
                            nuevo_token = texto_limpio[7:].strip()
                            HEADERS["Authorization"] = f"Bearer {nuevo_token}"
                            enviar_whatsapp(chat_id, "✅ Token de Supercell actualizado en caliente. Cosmo está listo para la guerra.")
                        elif comando == "!debug":
                            res = requests.get(f"https://api.clashofclans.com/v1/clans/%23{TAG_CLAN}/currentwar/leaguegroup", headers=HEADERS)
                            enviar_whatsapp(chat_id, f"📡 Diagnóstico Supercell:\nCódigo: {res.status_code}\nDetalle: {res.text[:150]}")

                borrar_notificacion(receipt_id)

        except requests.exceptions.RequestException: pass 
        except Exception as e: print(f"⚠️ Error general: {e}")
        
        time.sleep(3) 

if __name__ == "__main__":
    threading.Thread(target=mantener_vivo, daemon=True).start()
    procesar_mensajes()
