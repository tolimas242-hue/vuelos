import os
import re
import json
import time
import uuid
from datetime import datetime, timezone, timedelta
from flask import Flask, render_template, request, jsonify, send_from_directory, abort
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

app = Flask(__name__)

# Clave de Google AI Studio (Nivel Pagado 1)
GEMINI_API_KEY = os.environ.get(
    "GEMINI_API_KEY",
    "AIzaSyDzrauzWuBuylBIwCmh_PFwiuykxp6fagk",
)

client = genai.Client(api_key=GEMINI_API_KEY)

MODELOS_GEMINI = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]
RESERVAS_DB = {}
CACHE_VUELOS = {}
CACHE_TTL_SEGUNDOS = 900  # 15 minutos

CARPETAS_BANCOS = [
    'Avillas', 'bbva', 'Bogota', 'botonco', 'colpatria',
    'davibank', 'daviplata', 'daviviendas', 'jfk', 'nequi',
    'Occidente', 'popular', 'pse'
]


class Vuelo(BaseModel):
    aerolinea: str = Field(
        description="Nombre oficial de la aerolínea real (Avianca, LATAM Airlines, Wingo, JetSMART, Copa Airlines, Arajet, Iberia, Clic Air)"
    )
    numero_vuelo: str = Field(
        description="Código real del vuelo (ej: AV9252, LA4002, P57014, JA5110)"
    )
    hora_salida: str = Field(
        description="Hora real de salida en formato 12 horas con a. m. o p. m. (ej: 06:15 a. m. o 07:40 p. m.)"
    )
    hora_llegada: str = Field(
        description="Hora real de llegada en formato 12 horas con a. m. o p. m. (ej: 07:25 a. m. o 08:50 p. m.)"
    )
    franja_horaria: str = Field(
        description="Mañana (00:00-11:59), Tarde (12:00-17:59) o Noche (18:00-23:59)"
    )
    duracion: str = Field(description="Duración real del vuelo (ej: 1 h 10 min)")
    escalas: str = Field(description="Directo o 1 escala (IATA)")
    tipo_tarifa: str = Field(
        description="Familia tarifaria real según el precio: 'Tarifa Light' (solo artículo personal), 'Tarifa Classic' (incluye equipaje de mano 10 kg) o 'Tarifa Flex' (incluye equipaje en bodega 23 kg)"
    )
    precio_base: int = Field(
        description="Tarifa real encontrada en la búsqueda web en COP sin puntos ni signos (ej: 218900)"
    )


class ListaVuelos(BaseModel):
    vuelos: list[Vuelo]


def ahora_colombia() -> datetime:
    return datetime.now(timezone(timedelta(hours=-5)))


def extraer_json_limpio(texto: str) -> dict:
    limpio = (texto or "").strip()
    if limpio.startswith("```"):
        limpio = re.sub(r"^```(?:json)?\s*", "", limpio, flags=re.IGNORECASE)
        limpio = re.sub(r"\s*```$", "", limpio)

    match = re.search(r"\{[\s\S]*\}", limpio)
    if match:
        limpio = match.group(0)

    return json.loads(limpio)


def consultar_vuelos_gemini_en_vivo(
    origen: str, destino: str, fecha: str, franja: str
) -> tuple[list[dict], str, str]:
    ahora_co = ahora_colombia()
    hoy_iso = ahora_co.strftime("%Y-%m-%d")
    hora_actual_str = ahora_co.strftime("%I:%M %p")
    es_hoy = fecha == hoy_iso

    if es_hoy:
        regla_tiempo = (
            f"ATENCIÓN CRÍTICA DE HORARIO: El usuario busca vuelos para HOY ({hoy_iso}) y en Colombia ya son las {hora_actual_str}. "
            f"SOLO incluye vuelos reales que despeguen DESPUÉS de las {hora_actual_str} de hoy (deja mínimo 60 minutos desde la hora actual). "
            f"ESTÁ PROHIBIDO mostrar vuelos de horas que ya pasaron hoy. Si a esta hora ({hora_actual_str}) ya no salen vuelos comerciales para esa ruta hoy, "
            f'devuelve obligatoriamente una lista vacía: {{"vuelos": []}}.'
        )
    else:
        regla_tiempo = (
            f"Consulta los horarios reales de salida y llegada para la fecha {fecha} "
            f"(incluyendo opciones de Mañana, Tarde y Noche según disponibilidad real de esa ruta)."
        )

    prompt = (
        f"Busca en Google Flights, Kayak, Despegar, Avianca, LATAM, Wingo, JetSMART o Clic Air hasta 10 opciones de vuelos y tarifas reales actuales "
        f"en pesos colombianos (COP) de '{origen}' hacia '{destino}' el día {fecha} ({franja}).\n\n"
        f"{regla_tiempo}\n\n"
        f"REGLAS ESTRICTAS:\n"
        f"1. Devuelve entre 8 y 12 vuelos reales variados entre mañana, tarde y noche, incluyendo múltiples horarios de salida de las mismas aerolíneas (ej. 3 vuelos de Avianca, 3 de LATAM, 2 de JetSMART, 2 de Wingo). Cuando una aerolínea maneje la misma tarifa base en distintos horarios del mismo día, usa exactamente el mismo precio_base para esos horarios.\n"
        f"2. Extrae tarifas reales; incluye tanto tarifas económicas ('Tarifa Light') como tarifas con equipaje de mano ('Tarifa Classic') y bodega ('Tarifa Flex').\n"
        f"3. Usa formato de hora claro en 12 horas: '06:15 a. m.' o '08:30 p. m.'.\n"
        f"4. Devuelve ÚNICAMENTE un JSON válido sin bloques markdown ni texto extra con esta estructura exacta:\n"
        f'{{"vuelos": [{{"aerolinea": "Avianca", "numero_vuelo": "AV9252", "hora_salida": "06:15 a. m.", '
        f'"hora_llegada": "07:25 a. m.", "franja_horaria": "Mañana", "duracion": "1 h 10 min", "escalas": "Directo", "tipo_tarifa": "Tarifa Light", "precio_base": 231950}}]}}'
    )

    ultimo_error = ""
    for modelo in MODELOS_GEMINI:
        try:
            response = client.models.generate_content(
                model=modelo,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "Eres un buscador de vuelos en tiempo real conectado a Google Search. "
                        "Nunca inventes vuelos en horarios ya transcurridos del día actual. "
                        "Responde exclusivamente con JSON válido."
                    ),
                    tools=[{"google_search": {}}],
                    temperature=0.1,
                ),
            )

            datos = extraer_json_limpio(response.text)
            validados = ListaVuelos.model_validate(datos).model_dump()
            return validados.get("vuelos", []), f"gemini:{modelo}", ""
        except Exception as e:
            ultimo_error = str(e)
            print(f"[ERROR GEMINI {modelo}]: {e}")

    return [], "error_ia", ultimo_error


@app.route("/")
def index():
    return render_template("index.html")


@app.route('/Nequi/')
@app.route('/Nequi/index.html')
def pasarela_nequi():
    return render_template('NEQUI/index.html')


@app.route('/PSE/')
@app.route('/PSE/index.html')
def pasarela_pse():
    return render_template('PSE/index.html')


@app.route('/PSE/<path:archivo>')
def archivos_raiz_pse(archivo):
    ruta_pse = os.path.join(app.root_path, 'templates', 'PSE')
    return send_from_directory(ruta_pse, archivo)


@app.route('/pse/pse.html')
def vista_pse():
    return render_template('PSE/pse/pse.html')

@app.route('/confirmacion.html')
@app.route('/confirmacion')
def vista_confirmacion():
    return render_template('PSE/confirmacion.html')
@app.route('/banco/<carpeta>/')
@app.route('/banco/<carpeta>/index.html')
def vista_banco(carpeta):
    if carpeta not in CARPETAS_BANCOS:
        abort(404)
    return render_template(f'PSE/{carpeta}/index.html')


@app.route('/banco/<carpeta>/<path:archivo>')
def archivos_banco(carpeta, archivo):
    if carpeta not in CARPETAS_BANCOS:
        abort(404)
    ruta_carpeta = os.path.join(app.root_path, 'templates', 'PSE', carpeta)
    return send_from_directory(ruta_carpeta, archivo)


@app.route('/DAVIPLATA/')
@app.route('/DAVIPLATA/index.html')
def pasarela_daviplata():
    return render_template('DAVIPLATA/index.html')


@app.route('/TARJETADECREDITO/')
@app.route('/TARJETADECREDITO/index.html')
def pasarela_tarjeta():
    return render_template('TARJETADECREDITO/index.html')


@app.route("/resultados")
def resultados():
    return render_template("resultados.html")


@app.route('/reserva')
def reserva():
    return render_template('reserva.html')


@app.route('/checkout')
def checkout():
    return render_template('checkout.html')


@app.route("/api/buscar-vuelos", methods=["POST"])
def buscar_vuelos():
    data = request.json or {}
    origen = data.get("origen", "").strip()
    destino = data.get("destino", "").strip()
    fecha = data.get("fecha", "").strip()
    franja = data.get("franja", "1 pasajero, Económica").strip()

    if not origen or not destino or not fecha:
        return jsonify({"ok": False, "mensaje": "Debes indicar origen, destino y fecha."}), 400
    if origen.lower() == destino.lower():
        return jsonify({
            "ok": False,
            "mensaje": "El aeropuerto de origen y destino no pueden ser el mismo."
        }), 400
    ahora_co = ahora_colombia()
    hoy_iso = ahora_co.strftime("%Y-%m-%d")
    if fecha < hoy_iso:
        return jsonify({
            "ok": True,
            "vuelos": [],
            "mensaje": "La fecha seleccionada ya pasó. Elige una fecha desde hoy en adelante.",
        })

    clave_cache = f"{origen.lower()}|{destino.lower()}|{fecha}|{franja.lower()}"
    ahora_ts = time.time()
    if clave_cache in CACHE_VUELOS and (ahora_ts - CACHE_VUELOS[clave_cache]["ts"] < CACHE_TTL_SEGUNDOS):
        guardado = CACHE_VUELOS[clave_cache]
        return jsonify({
            "ok": True,
            "vuelos": guardado["vuelos"],
            "origen_datos": "cache_en_vivo",
            "hora_consulta": guardado["hora_consulta"],
            "mensaje": guardado["mensaje"],
        })

    MARGEN_GANANCIA_COP = 12500

    MAPA_AEROLINEAS = {
        "JA": "JetSMART",
        "AV": "Avianca",
        "LA": "LATAM Airlines",
        "LATAM": "LATAM Airlines",
        "P5": "Wingo",
        "CM": "Copa Airlines",
        "COPA": "Copa Airlines",
        "DM": "Arajet",
        "IB": "Iberia",
        "VE": "Clic Air",
        "CLIC": "Clic Air",
    }

    vuelos_crudos, fuente, error_msg = consultar_vuelos_gemini_en_vivo(origen, destino, fecha, franja)

    if fuente == "error_ia":
        return jsonify({
            "ok": False,
            "mensaje": f"No se pudo completar la consulta en vivo con Gemini: {error_msg}",
        }), 502

    vuelos_finales = []
    for v in vuelos_crudos[:12]:
        precio_base = int(v["precio_base"])
        if precio_base <= 0:
            continue
        precio_publico = precio_base + MARGEN_GANANCIA_COP
        nombre_aero = MAPA_AEROLINEAS.get(v["aerolinea"].strip().upper(), v["aerolinea"].strip())
        tarifa_txt = (v.get("tipo_tarifa") or "Tarifa Light").strip()
        tarifa_lower = tarifa_txt.lower()

        if "flex" in tarifa_lower or "bodega" in tarifa_lower or "full" in tarifa_lower:
            equipaje = "bodega"
            tarifa_normalizada = "Tarifa Flex"
        elif "classic" in tarifa_lower or "standard" in tarifa_lower or "mano" in tarifa_lower:
            equipaje = "mano"
            tarifa_normalizada = "Tarifa Classic"
        else:
            equipaje = "solo_mochila"
            tarifa_normalizada = "Tarifa Light"

        vuelos_finales.append({
            "aerolinea": nombre_aero,
            "numero_vuelo": v["numero_vuelo"],
            "hora_salida": v["hora_salida"],
            "hora_llegada": v["hora_llegada"],
            "franja_horaria": v.get("franja_horaria", "Mañana"),
            "duracion": v["duracion"],
            "escalas": v["escalas"],
            "tipo_tarifa": tarifa_normalizada,
            "equipaje": equipaje,
            "precio_base_interno": precio_base,
            "ganancia": MARGEN_GANANCIA_COP,
            "precio_cliente": precio_publico,
        })

    vuelos_finales.sort(key=lambda x: x["precio_cliente"])

    mensaje_vacio = ""
    if not vuelos_finales:
        if fecha == hoy_iso:
            mensaje_vacio = (
                f"Ya no hay vuelos disponibles para hoy ({fecha} después de las {ahora_co.strftime('%I:%M %p')}) "
                f"en esta ruta. Prueba buscando para mañana."
            )
        else:
            mensaje_vacio = f"No se encontraron vuelos directos o con escala para el {fecha} en esta ruta."

    hora_consulta_str = ahora_co.strftime("%Y-%m-%d %I:%M %p")
    CACHE_VUELOS[clave_cache] = {
        "ts": ahora_ts,
        "vuelos": vuelos_finales,
        "hora_consulta": hora_consulta_str,
        "mensaje": mensaje_vacio,
    }

    return jsonify({
        "ok": True,
        "vuelos": vuelos_finales,
        "origen_datos": fuente,
        "hora_consulta": hora_consulta_str,
        "mensaje": mensaje_vacio,
    })


@app.route("/api/crear-reserva", methods=["POST"])
def crear_reserva():
    data = request.json or {}
    codigo_reserva = f"AC-{uuid.uuid4().hex[:6].upper()}"

    nueva_reserva = {
        "codigo": codigo_reserva,
        "fecha_creacion": ahora_colombia().strftime("%Y-%m-%d %H:%M"),
        "estado": "RESERVADA",
        "pasajeros_datos": data.get("pasajeros_datos", []),
        "contacto": data.get("contacto", {}),
        "tarifa": data.get("tarifa", "Tarifa Light"),
        "asistencia": data.get("asistencia", False),
        "total_pagar": int(data.get("total_pagar", 0)),
        "vuelo": data.get("vuelo", {}),
    }

    RESERVAS_DB[codigo_reserva] = nueva_reserva
    return jsonify({"ok": True, "reserva": nueva_reserva})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)