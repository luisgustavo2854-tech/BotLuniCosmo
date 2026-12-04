import os
import re
import time
import random
import unicodedata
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

# IA Gemini (para !cosmo y comentarios de ataques)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip()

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
# 🧠 MEMORIA DEL VIGILANTE Y CACHÉS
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

# Caché ligera de info del clan para !cosmo (se actualiza cada 10 min)
CLAN_CACHE_DATA = None
CLAN_CACHE_TS = 0
CLAN_CACHE_TTL = 10 * 60

ULTIMA_REVISION = 0
INTERVALO_REVISION = 5 * 60  # Revisa cada 5 minutos

# ==========================================
# 🤖 MOTOR GEMINI (COSMO IA)
# ==========================================

def normalizar_texto(texto):
    if not texto:
        return ""
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(c)
    )
    limpio = re.sub(r"[^a-z0-9]+", " ", sin_acentos.lower()).strip()
    return limpio

def llamar_gemini(prompt, system_instruction=None, max_tokens=1024, temperature=0.8):
    if not GEMINI_API_KEY:
        return None, "NO_API_KEY"

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY
    }
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens
        }
    }
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    try:
        res = requests.post(url, headers=headers, json=payload, timeout=20)
        if res.status_code != 200:
            print(f"⚠️ Error Gemini HTTP {res.status_code}: {res.text[:200]}")
            return None, f"HTTP_{res.status_code}"

        data = res.json()
        partes = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [])
        )
        textos = [p.get("text", "") for p in partes if "text" in p and not p.get("thought")]
        respuesta = "".join(textos).strip()
        if respuesta:
            return respuesta, None
        return None, "EMPTY"
    except Exception as e:
        print(f"⚠️ Excepción llamando a Gemini: {e}")
        return None, "EXCEPTION"

def generar_comentario_local(atacante, defensor, estrellas, dest, duracion):
    nombre = atacante.get("name", "Guerrero")
    th_atk = atacante.get("townhallLevel", 0)
    th_def = defensor.get("townhallLevel", 0)
    dif_th = th_def - th_atk
    mins, segs = divmod(int(duracion), 60)
    tiempo_txt = f"{mins}m {segs}s"

    if estrellas == 3:
        if dif_th >= 1:
            return random.choice([
                f"¡Locura total! Un TH{th_atk} borrando a un TH{th_def} del mapa. ¡Qué clase, {nombre}!",
                f"Sin miedo a nada: {nombre} subió contra un TH{th_def} y lo dejó en cenizas. 🔥",
                f"¡Eso merece estatua en la aldea! Pleno de TH{th_atk} a TH{th_def}."
            ])
        if duracion > 0 and duracion <= 110:
            return random.choice([
                f"¡Speedrun absoluto en {tiempo_txt}! Ni tiempo le dio de defenderse. ⚡",
                f"¿Ataque o trámite? {nombre} barrió esa aldea en apenas {tiempo_txt}. 🚀",
                f"¡Qué velocidad! 100% en {tiempo_txt}, pura precisión quirúrgica."
            ])
        if duracion >= 165:
            return random.choice([
                f"¡Al límite del reloj ({tiempo_txt})! Con suspenso hasta el último segundo, pero pleno al fin. 😅🔥",
                f"¡No apto para cardíacos! {nombre} sacó el 100% sobre la bocina.",
                f"Sufriendo hasta el final, pero las 3 estrellas se quedan en casa. 💪"
            ])
        return random.choice([
            f"¡Pleno impecable de {nombre}! Tres estrellas limpias para el marcador. 🌟",
            f"¡Aplausos! {nombre} pasó por encima de esa base y no dejó ni una choza. 🔥",
            f"¡Excelente ataque, {nombre}! Así se aseguran las guerras. 🌙✨"
        ])

    if estrellas == 2:
        if dest >= 95:
            return random.choice([
                f"¡Uy, ese {int(dest)}% duele en el alma! Faltó un suspiro para el pleno, tremendo intento {nombre}. 😭👏",
                f"¡Casi la borra completa! Un {int(dest)}% bravísimo, la próxima cae el 100% seguro.",
                f"A nada de las 3 estrellas ({int(dest)}%), igual sumaste oro puro para el clan. 💪"
            ])
        if dif_th >= 1:
            return random.choice([
                f"¡Muy bien jugado! Sacarle 2 estrellas y {int(dest)}% a un TH{th_def} siendo TH{th_atk} vale oro. 👏",
                f"Gran ataque hacia arriba de {nombre}: dos estrellas muy valiosas contra un TH superior."
            ])
        if dest >= 75:
            return random.choice([
                f"¡Sólido {int(dest)}% y 2 estrellas seguras! Buen aporte al marcador, {nombre}. 👏",
                f"Buen ataque de {nombre}, sumando estrellas firmes y buen porcentaje para el desempate."
            ])
        return random.choice([
            f"¡Dos estrellas a la bolsa! Todo suma para asegurar la victoria, bien ahí {nombre}. 👍",
            f"Se aseguraron las 2 estrellas, ¡gracias por cumplir, {nombre}! 🌙"
        ])

    if estrellas == 1:
        if dest >= 80:
            return random.choice([
                f"¡Qué mala suerte con ese Ayuntamiento! {int(dest)}% de destrucción es una bestialidad, ánimo {nombre}. 💪",
                f"Destruiste casi toda la aldea ({int(dest)}%), solo se resistió el TH. ¡La revancha viene fuerte!"
            ])
        return random.choice([
            f"¡Se luchó hasta el final! Una estrella y {int(dest)}% que igual ayudan al equipo, ánimo {nombre}. 🌙",
            f"Aldea dura esa, pero se cumplió y se sumó. ¡A sacarse la espina en el próximo ataque! 💪"
        ])

    return random.choice([
        f"¡Ánimo {nombre}! A los mejores también les pasa un tropiezo, en el siguiente la rompes. 💪🌙",
        f"¡No pasa nada, {nombre}! Lo importante es estar presente y atacar. ¡La revancha será tuya! 🔥"
    ])

def generar_comentario_ataque(atacante, defensor, estrellas, dest, duracion):
    if GEMINI_API_KEY:
        mins, segs = divmod(int(duracion), 60)
        system_msg = (
            "Eres Cosmo, el bot comentarista buena onda del clan Luni de Clash of Clans en WhatsApp. "
            "Responde con UN solo comentario breve (máximo 18 palabras), natural, entretenido y en español latino. "
            "No uses comillas, no repitas los datos como lista, usa máximo 1 o 2 emojis y mantén siempre un tono positivo."
        )
        prompt = (
            f"Atacante: {atacante.get('name', 'Jugador')} (TH{atacante.get('townhallLevel', '?')}, posición #{atacante.get('mapPosition', '?')})\n"
            f"Defensor: {defensor.get('name', 'Rival')} (TH{defensor.get('townhallLevel', '?')}, posición #{defensor.get('mapPosition', '?')})\n"
            f"Resultado: {estrellas} estrellas, {dest}% de destrucción, duración {mins}m {segs}s."
        )
        texto, _ = llamar_gemini(prompt, system_instruction=system_msg, max_tokens=400, temperature=0.9)
        if texto:
            return texto.strip('"').strip("'").replace("\n", " ")

    return generar_comentario_local(atacante, defensor, estrellas, dest, duracion)

# ==========================================
# 🔭 ASISTENTE INTELIGENTE (!cosmo)
# ==========================================

def obtener_info_clan_cached():
    global CLAN_CACHE_DATA, CLAN_CACHE_TS
    ahora = time.time()
    if CLAN_CACHE_DATA and (ahora - CLAN_CACHE_TS) < CLAN_CACHE_TTL:
        return CLAN_CACHE_DATA

    res = consultar_api_coc(f"clans/%23{TAG_CLAN}")
    if res and res.status_code == 200:
        CLAN_CACHE_DATA = res.json()
        CLAN_CACHE_TS = ahora
        return CLAN_CACHE_DATA
    return CLAN_CACHE_DATA

def detectar_miembros_en_pregunta(pregunta, miembros):
    q_norm = f" {normalizar_texto(pregunta)} "
    palabras_comunes = {
        "clan", "luni", "cosmo", "nivel", "tiene", "tienen", "como", "quien", "para",
        "sobre", "cual", "guerra", "liga", "tropa", "tropas", "heroe", "heroes",
        "rey", "reina", "dragon", "king", "dark", "lord", "master", "pro", "the"
    }

    candidatos = []
    for m in miembros:
        nombre = m.get("name", "")
        m_norm = normalizar_texto(nombre)
        if not m_norm:
            continue

        puntaje = 0
        # Coincidencia del nombre completo normalizado (ej: "king luis" o "princess ingrid")
        if len(m_norm) >= 3 and f" {m_norm} " in q_norm:
            puntaje = 100 + len(m_norm)
        else:
            # Coincidencia por palabra distintiva del nombre (ej: "ingrid" de "Princess❀Ingrid")
            tokens = [t for t in m_norm.split() if len(t) >= 4 and t not in palabras_comunes]
            for tok in tokens:
                if f" {tok} " in q_norm:
                    puntaje = max(puntaje, 50 + len(tok))

        if puntaje > 0:
            candidatos.append((puntaje, m))

    candidatos.sort(key=lambda x: x[0], reverse=True)
    # Máximo 2 perfiles en vivo por pregunta para responder rápido
    return [m for _, m in candidatos[:2]]

def resumir_perfil_jugador_para_ia(tag_sin_hash):
    res = consultar_api_coc(f"players/%23{tag_sin_hash}")
    if not res or res.status_code != 200:
        return None
    d = res.json()

    roles_es = {"leader": "Líder", "coLeader": "Colíder", "admin": "Veterano", "member": "Miembro"}
    rol = roles_es.get(d.get("role", ""), d.get("role", "Miembro"))

    lineas = [
        f"PERFIL DE {d.get('name', '?')} ({d.get('tag', '')}):",
        f"- Ayuntamiento: TH{d.get('townHallLevel', '?')} | Rol: {rol} | Copas: {d.get('trophies', 0)} | Estrellas de guerra: {d.get('warStars', 0)} | Donadas: {d.get('donations', 0)} / Recibidas: {d.get('donationsReceived', 0)}"
    ]

    heroes = [h for h in d.get("heroes", []) if h.get("village") == "home"]
    if heroes:
        h_txt = []
        for h in heroes:
            eqs = h.get("equipment", [])
            eq_str = ""
            if eqs:
                eq_str = " [Equip: " + ", ".join(f"{e.get('name')} nv.{e.get('level')}/{e.get('maxLevel')}" for e in eqs) + "]"
            h_txt.append(f"{h.get('name')} {h.get('level')}/{h.get('maxLevel')}{eq_str}")
        lineas.append("- Héroes: " + " | ".join(h_txt))

    tropas_home = [t for t in d.get("troops", []) if t.get("village") == "home"]
    supertropas_activas = [t.get("name") for t in tropas_home if t.get("superTroopIsActive")]
    if supertropas_activas:
        lineas.append("- Supertropas activas ahora: " + ", ".join(supertropas_activas))

    tropas_txt = [f"{t.get('name')} {t.get('level')}/{t.get('maxLevel')}" for t in tropas_home if not t.get("superTroopIsActive")]
    if tropas_txt:
        lineas.append("- Tropas/Asedios/Mascotas: " + ", ".join(tropas_txt))

    hechizos = [s for s in d.get("spells", []) if s.get("village") == "home"]
    if hechizos:
        lineas.append("- Hechizos: " + ", ".join(f"{s.get('name')} {s.get('level')}/{s.get('maxLevel')}" for s in hechizos))

    return "\n".join(lineas)

def construir_contexto_guerra_para_ia():
    guerra = obtener_datos_guerra()
    estado = guerra.get("state", "notInWar")
    if estado == "notInWar":
        return "GUERRA ACTUAL: Luni no está en guerra ni en liga en este momento."

    mc, rv = guerra.get("clan", {}), guerra.get("opponent", {})
    tipo = f"Liga CWL (Día {guerra.get('diaCWL', '?')})" if guerra.get("isCWL") else "Guerra Normal"
    atq_perm = 1 if guerra.get("isCWL") else guerra.get("attacksPerMember", 2)

    lineas = [
        f"BATALLA ACTUAL ({tipo} — Estado: {estado}):",
        f"- {mc.get('name', 'Luni')}: {mc.get('stars', 0)}⭐ ({mc.get('destructionPercentage', 0):.2f}%) vs {rv.get('name', 'Rival')}: {rv.get('stars', 0)}⭐ ({rv.get('destructionPercentage', 0):.2f}%)"
    ]

    if estado == "preparation":
        lineas.append(f"- Comienza en: {calcular_tiempo(guerra.get('startTime'))}")
    elif estado == "inWar":
        lineas.append(f"- Termina en: {calcular_tiempo(guerra.get('endTime'))}")
        pendientes = [
            f"#{m.get('mapPosition')} {m.get('name')} ({atq_perm - len(m.get('attacks', []))} atq)"
            for m in sorted(mc.get("members", []), key=lambda x: x.get("mapPosition", 999))
            if (atq_perm - len(m.get("attacks", []))) > 0
        ]
        lineas.append("- Faltan por atacar: " + (", ".join(pendientes) if pendientes else "Ninguno, todos atacaron"))

    if guerra.get("isCWL"):
        guerras_cwl, _, _, _ = obtener_todas_guerras_cwl()
        record = generar_record_cwl_linea(guerras_cwl)
        if record:
            lineas.append(f"- {record}")

    return "\n".join(lineas)

def cmd_cosmo(texto_original):
    pregunta = texto_original[6:].strip()  # Quita "!cosmo" conservando mayúsculas/acentos

    if not pregunta:
        return (
            "🔭 *¡Hola! Soy Cosmo, el bot oficial de Luni.*\n\n"
            "Pregúntame lo que quieras sobre Clash of Clans o sobre el clan usando *!cosmo <tu pregunta>*.\n\n"
            "💡 *Ejemplos:*\n"
            "• `!cosmo qué nivel tiene King Luis de dragones y héroes?`\n"
            "• `!cosmo cuántos TH16 hay en Luni?`\n"
            "• `!cosmo cómo vamos en la liga y quién falta atacar?`\n"
            "• `!cosmo qué ejército recomiendas para TH14?`"
        )

    if not GEMINI_API_KEY:
        return "🔭 Aún no tengo configurada mi variable *GEMINI_API_KEY* en Render para responder preguntas con IA."

    bloques_contexto = []
    clan_data = obtener_info_clan_cached()
    miembros = []

    if clan_data:
        miembros = clan_data.get("memberList", [])
        roles_corto = {"leader": "Líder", "coLeader": "Colíder", "admin": "Vet", "member": "Miembro"}
        resumen_clan = (
            f"DATOS DEL CLAN LUNI:\n"
            f"- Nombre: {clan_data.get('name', 'Luni')} | Nivel: {clan_data.get('clanLevel', '?')} | "
            f"Miembros: {clan_data.get('members', len(miembros))}/50 | Liga CWL: {clan_data.get('warLeague', {}).get('name', '?')} | "
            f"Racha de victorias: {clan_data.get('warWinStreak', 0)} | Victorias totales: {clan_data.get('warWins', 0)}\n"
            f"- Lista de integrantes:\n"
        )
        lista_m = [
            f"  • {m.get('name')} (TH{m.get('townHallLevel', '?')}, {roles_corto.get(m.get('role'), 'Miembro')}, {m.get('trophies', 0)} copas, don:{m.get('donations', 0)}/rec:{m.get('donationsReceived', 0)})"
            for m in miembros
        ]
        bloques_contexto.append(resumen_clan + "\n".join(lista_m))

    # 1. Detectar si preguntan por algún miembro del clan y cargar su perfil completo en vivo
    if miembros:
        encontrados = detectar_miembros_en_pregunta(pregunta, miembros)
        for m in encontrados:
            tag = m.get("tag", "").replace("#", "")
            perfil_txt = resumir_perfil_jugador_para_ia(tag)
            if perfil_txt:
                bloques_contexto.append(perfil_txt)

    # 2. Si preguntan sobre guerra / liga / ataques / rival, inyectar contexto de batalla
    q_norm = normalizar_texto(pregunta)
    palabras_guerra = [
        "guerra", "cwl", "liga", "ataque", "atacar", "atacado", "estrella", "estrellas",
        "podio", "rival", "enemigo", "ganando", "perdiendo", "falta", "faltan",
        "pendiente", "pendientes", "limpieza", "marcador", "tiempo", "ronda"
    ]
    if any(p in q_norm for p in palabras_guerra):
        bloques_contexto.append(construir_contexto_guerra_para_ia())

    system_msg = (
        "Eres Cosmo 🔭, el bot oficial de inteligencia artificial del clan Luni de Clash of Clans en WhatsApp. "
        "Te autoreconoces con orgullo como Cosmo, el bot de Luni. "
        "Hablas en español latino, con buena onda, un toque ingenioso y directo. "
        "Formato WhatsApp: usa *negritas* con un solo asterisco (nunca **doble** ni encabezados ##), respuestas claras y concisas.\n"
        "Reglas estrictas:\n"
        "1. Si el usuario pregunta por niveles de tropas, héroes, equipamiento, donaciones o estado de guerra de alguien de Luni, "
        "USA EXCLUSIVAMENTE los datos reales entregados en el bloque de CONTEXTO EN VIVO. Nunca inventes niveles ni estadísticas.\n"
        "2. Los nombres de tropas/héroes/hechizos en el contexto vienen en inglés desde la API de Supercell; tradúcelos de forma natural al español al responder.\n"
        "3. Si preguntan por un jugador cuyo perfil detallado no aparece en el contexto, dilo con honestidad y sugiere escribir mejor su nombre del juego (o usar !tropas).\n"
        "4. Si es una pregunta general de Clash of Clans (ejércitos, ataques, estrategias, mecánicas) o charla general, responde con tu conocimiento normalmente."
    )

    contexto_unido = "\n\n".join(bloques_contexto) if bloques_contexto else "No se pudieron cargar datos en vivo del clan en este instante."
    prompt = f"CONTEXTO EN VIVO DE LUNI:\n{contexto_unido}\n\nPREGUNTA DEL USUARIO:\n{pregunta}"

    respuesta, error = llamar_gemini(prompt, system_instruction=system_msg, max_tokens=1024, temperature=0.7)
    if respuesta:
        # Asegura formato WhatsApp por si el modelo devuelve **negritas** de Markdown
        respuesta = respuesta.replace("**", "*")
        return f"🔭 *Cosmo:*\n{respuesta}"

    if error == "HTTP_429":
        return "🔭 Me quedé un segundo sin aliento (límite de peticiones de Gemini alcanzado). Inténtalo de nuevo en un minuto."
    return "🔭 Tuve un problema conectando con mi cerebro de Gemini. Intenta de nuevo en unos segundos."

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

    # 1. Detectar nuevos ataques y comentar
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
                    f"⏱️ {mins}m {segs}s\n\n"
                    f"💬 _{comentario}_"
                )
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
