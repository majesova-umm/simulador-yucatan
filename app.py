"""¿Dónde invertir el próximo hospital? Simulador de cobertura de servicios en Yucatán.

Mapa a pantalla completa con paneles flotantes. Da clic en cualquier localidad para colocar ahí el servicio.
Datos: INEGI, Censo de Población y Vivienda 2020 (ITER) y DENUE.
Para correrla:  streamlit run app.py
"""

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pydeck as pdk
import streamlit as st

BASE = Path(__file__).parent / "cobertura_yucatan.duckdb"

# Cada servicio dice qué columna de distancia usar, a qué población le importa
# y a partir de cuántos km consideramos que "queda lejos".
SERVICIOS = {
    "Hospital público": {
        "titulo": "el próximo hospital",
        "distancia": "km_hospital_publico",
        "poblacion": "poblacion",
        "quien": "personas",
        "plural": "hospitales públicos",
        "km": 20,
        "tabla": "hospitales",
        "filtro": "sostenimiento = 'Público'",
    },
    "Preparatoria": {
        "titulo": "la próxima preparatoria",
        "distancia": "km_media_superior",
        "poblacion": "pob_15a17",
        "quien": "jóvenes de 15 a 17 años",
        "plural": "preparatorias",
        "km": 5,
        "tabla": "escuelas",
        "filtro": "nivel IN ('Media superior', 'Varios niveles')",
    },
    "Universidad": {
        "titulo": "la próxima universidad",
        "distancia": "km_universidad",
        "poblacion": "pob_18a24",
        "quien": "jóvenes de 18 a 24 años",
        "plural": "universidades",
        "km": 20,
        "tabla": "universidades",
        "filtro": "true",
    },
}

# Paleta al estilo de Kepler: fondo oscuro, acentos brillantes
CIAN, VERDE, MAGENTA = [31, 186, 214], [80, 250, 123], [255, 64, 170]

st.set_page_config(page_title="¿Dónde lo pongo?", page_icon="🗺️", layout="wide", initial_sidebar_state="collapsed")
lienzo = st.empty()  # el mapa va primero en la página, para que ocupe toda la pantalla

st.markdown("""
<style>
header[data-testid="stHeader"], [data-testid="stToolbar"], footer { display: none !important; }
.stApp { background: #0b0e14; }
.block-container { padding: 0 !important; max-width: 100% !important; }

/* El mapa ocupa toda la pantalla, detrás de los paneles.
   Ojo: con position: fixed el mapa deja de recibir los clics, por eso solo se ajusta la altura. */
[data-testid="stDeckGlJsonChart"] { height: 100vh !important; }
[data-testid="stMain"] { overflow: hidden; }

/* Paneles flotantes */
.st-key-panel_izq, .st-key-panel_der {
  position: fixed; top: 16px; z-index: 10; width: 330px; max-height: calc(100vh - 32px); overflow-y: auto;
  background: rgba(22, 26, 36, 0.86); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
  border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 14px; padding: 18px 18px 14px;
  box-shadow: 0 10px 40px rgba(0, 0, 0, 0.45);
}
.st-key-panel_izq { left: 16px; }
.st-key-panel_der { right: 16px; width: 310px; }
.st-key-panel_izq::-webkit-scrollbar, .st-key-panel_der::-webkit-scrollbar { width: 6px; }
.st-key-panel_izq::-webkit-scrollbar-thumb, .st-key-panel_der::-webkit-scrollbar-thumb { background: #3a4152; border-radius: 3px; }

.ceja { font-size: 10.5px; letter-spacing: .18em; color: #1fbad6; font-weight: 700; text-transform: uppercase; }
.titulo { font-size: 22px; line-height: 1.15; font-weight: 800; color: #fff; margin: 4px 0 2px; }
.sub { font-size: 12px; color: #8b93a7; margin-bottom: 6px; }
.seccion { font-size: 10.5px; letter-spacing: .14em; color: #8b93a7; font-weight: 700; text-transform: uppercase;
           margin: 14px 0 6px; padding-top: 12px; border-top: 1px solid rgba(255,255,255,.07); }

.kpi { background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.06); border-radius: 10px; padding: 10px 12px; margin-bottom: 8px; }
.kpi .etq { font-size: 11px; color: #8b93a7; }
.kpi .num { font-size: 26px; font-weight: 800; color: #fff; font-variant-numeric: tabular-nums; line-height: 1.15; }
.kpi.rojo .num { color: #ff6b4a; } .kpi.verde .num { color: #50fa7b; text-shadow: 0 0 18px rgba(80,250,123,.45); }
.kpi .delta { font-size: 11.5px; color: #50fa7b; }

.fila { display: flex; justify-content: space-between; font-size: 12.5px; color: #d6dbe6; padding: 3px 0; }
.fila b { color: #fff; font-variant-numeric: tabular-nums; }
.barra { height: 4px; border-radius: 2px; background: linear-gradient(90deg, #50fa7b, #1fbad6); margin-bottom: 5px; }

.leyenda { display: grid; grid-template-columns: 14px 1fr; gap: 6px 8px; align-items: center; font-size: 12px; color: #d6dbe6; }
.punto { width: 12px; height: 12px; border-radius: 50%; }
.rampa { height: 8px; border-radius: 4px; background: linear-gradient(90deg, #ffc300, #ff5733, #c70039); margin: 4px 0 2px; }
.rampa-etq { display: flex; justify-content: space-between; font-size: 10.5px; color: #8b93a7; }
.ayuda { font-size: 12px; color: #8b93a7; background: rgba(31,186,214,.08); border: 1px solid rgba(31,186,214,.25);
         border-radius: 8px; padding: 8px 10px; margin-top: 6px; }

@media (max-width: 800px) {
  .st-key-panel_izq, .st-key-panel_der { position: relative; top: auto; left: auto; right: auto; width: auto; margin: 12px; max-height: none; }
  [data-testid="stDeckGlJsonChart"] { height: 70vh !important; }
  [data-testid="stMain"] { overflow: auto; }
}
</style>
""", unsafe_allow_html=True)


# ---------- Datos ----------

@st.cache_data
def cargar_datos():
    con = duckdb.connect(str(BASE), read_only=True)
    localidades = con.sql("SELECT * FROM localidad_cobertura").df()
    servicios = {
        nombre: con.sql(
            f"SELECT nombre, MUNICIPIO AS municipio, lat, lon FROM {s['tabla']} WHERE {s['filtro']}"
        ).df()
        for nombre, s in SERVICIOS.items()
    }
    con.close()
    # El Censo oculta algunas cifras de localidades muy pequeñas: las contamos como 0.
    columnas = ["poblacion", "pob_15a17", "pob_18a24", "pob_lengua_indigena"]
    localidades[columnas] = localidades[columnas].fillna(0).astype(int)
    return localidades, servicios


def km_entre(lat1, lon1, lat2, lon2):
    """Distancia en línea recta (km) de cada punto 1 a cada punto 2. Devuelve una matriz."""
    lat1, lon1 = np.radians(np.asarray(lat1, float))[:, None], np.radians(np.asarray(lon1, float))[:, None]
    lat2, lon2 = np.radians(np.asarray(lat2, float))[None, :], np.radians(np.asarray(lon2, float))[None, :]
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def mejores_ubicaciones(loc, lejos, pob, radio, cuantos):
    """El "algoritmo": elige, uno por uno, el pueblo de 1,000+ habitantes que acerca a más gente."""
    candidatos = loc[loc["poblacion"] >= 1000].reset_index(drop=True)
    alcanza = km_entre(loc.loc[lejos, "lat"], loc.loc[lejos, "lon"], candidatos["lat"], candidatos["lon"]) <= radio
    peso = pob[lejos]
    cubiertos = np.zeros(len(peso), bool)
    elegidos = []
    for _ in range(cuantos):
        ganancia = (alcanza & ~cubiertos[:, None]).T @ peso
        mejor = int(np.argmax(ganancia))
        if ganancia[mejor] == 0:
            break
        cubiertos |= alcanza[:, mejor]
        fila = candidatos.loc[mejor]
        elegidos.append({"localidad": fila["localidad"], "municipio": fila["municipio"],
                         "lat": fila["lat"], "lon": fila["lon"], "acerca_a": int(ganancia[mejor])})
    return pd.DataFrame(elegidos), int(peso[cubiertos].sum())


def miles(n):
    return f"{int(n):,}"


loc, existentes = cargar_datos()

# La propuesta del algoritmo solo la ve el profesor, al final de la clase: abre la app con ?profesor=<clave>.
# La clave vive en .streamlit/secrets.toml (o en los secretos de Streamlit Community Cloud), no en este archivo.
try:
    clave = st.secrets.get("clave_profesor", "")
except Exception:  # no hay secretos configurados: nadie ve la propuesta del algoritmo
    clave = ""
es_profesor = bool(clave) and st.query_params.get("profesor") == clave
if "nuevos" not in st.session_state:
    st.session_state.nuevos = {nombre: [] for nombre in SERVICIOS}


# ---------- Panel izquierdo: escenario ----------

with st.container(key="panel_izq"):
    st.markdown('<div class="ceja">Simulador · Yucatán</div>', unsafe_allow_html=True)
    servicio = st.segmented_control("Servicio", list(SERVICIOS), default="Hospital público", label_visibility="collapsed",
                                    format_func=lambda n: {"Hospital público": "Hospital", "Preparatoria": "Prepa"}.get(n, n)
                                    ) or "Hospital público"
    s = SERVICIOS[servicio]
    nuevos = st.session_state.nuevos[servicio]
    st.markdown(f'<div class="titulo">¿Dónde pongo {s["titulo"]}?</div>'
                f'<div class="sub">Clic en una localidad para colocarlo ahí. Zoom con la rueda del mouse o pellizcando el trackpad.</div>', unsafe_allow_html=True)

    radio = st.slider("Queda lejos a partir de (km)", 2, 40, s["km"], key=f"km_{servicio}")
    c1, c2 = st.columns([1, 1], vertical_alignment="center")
    vista_3d = c1.toggle("Vista 3D", value=True)
    if c2.button("Centrar mapa", width="stretch"):
        st.session_state.centrados = st.session_state.get("centrados", 0) + 1
    ver_existentes = st.toggle(f"Ver {s['plural']} existentes", value=True, key=f"ver_{servicio}")
    ver_radios = st.toggle(f"Con su radio de {radio} km", value=False, key=f"radios_{servicio}",
                           disabled=not ver_existentes)

    st.markdown('<div class="seccion">Agregar por nombre</div>', unsafe_allow_html=True)
    pueblos = loc[loc["poblacion"] >= 500].sort_values("localidad")
    etiquetas = pueblos["localidad"] + ", " + pueblos["municipio"]
    elegido = st.selectbox("Localidad", etiquetas, index=None, placeholder="Escribe un pueblo…",
                           label_visibility="collapsed")
    if st.button("Colocar aquí", disabled=elegido is None, width="stretch", type="primary"):
        fila = pueblos[etiquetas == elegido].iloc[0]
        nuevos.append({"lat": fila["lat"], "lon": fila["lon"], "cerca_de": elegido})
        st.rerun()

    if nuevos:
        st.markdown(f'<div class="seccion">Tu propuesta · {len(nuevos)}</div>', unsafe_allow_html=True)
        for n in nuevos:
            st.markdown(f'<div class="fila">📍 {n["cerca_de"]}</div>', unsafe_allow_html=True)
        if st.button("Quitar todo", width="stretch"):
            nuevos.clear()
            st.rerun()

    st.markdown('<div class="seccion">Leyenda</div>', unsafe_allow_html=True)
    st.markdown(f"""
<div class="leyenda">
  <span class="punto" style="background:#ff5733"></span><span>Localidad lejos ({s['quien']})</span>
  <span class="punto" style="background:#50fa7b;box-shadow:0 0 8px #50fa7b"></span><span>La acercaste tú</span>
  {f'<span class="punto" style="background:#1fbad6;box-shadow:0 0 8px #1fbad6"></span><span>{s["plural"].capitalize()} existentes</span>' if ver_existentes else ''}
  <span class="punto" style="background:#fff;border:2px solid #50fa7b"></span><span>Tu propuesta</span>
</div>
<div class="rampa"></div><div class="rampa-etq"><span>pocos</span><span>muchos lejos</span></div>
<div class="sub" style="margin-top:8px">INEGI, Censo 2020 y DENUE · distancias en línea recta</div>
""", unsafe_allow_html=True)


# ---------- Cálculo ----------

pob = loc[s["poblacion"]].to_numpy()
distancia_antes = loc[s["distancia"]].to_numpy()
if nuevos:
    distancia_nuevos = km_entre(loc["lat"], loc["lon"], [n["lat"] for n in nuevos], [n["lon"] for n in nuevos]).min(axis=1)
    distancia_ahora = np.minimum(distancia_antes, distancia_nuevos)
else:
    distancia_ahora = distancia_antes
lejos_antes = distancia_antes > radio
lejos_ahora = distancia_ahora > radio
acercados = lejos_antes & ~lejos_ahora

total_antes = int(pob[lejos_antes].sum())
total_ahora = int(pob[lejos_ahora].sum())
acercaste = total_antes - total_ahora


# ---------- Panel derecho: impacto ----------

with st.container(key="panel_der"):
    st.markdown('<div class="ceja">Impacto</div>', unsafe_allow_html=True)
    st.markdown(f"""
<div class="kpi rojo"><div class="etq">{s['quien'].capitalize()} lejos hoy</div><div class="num">{miles(total_antes)}</div></div>
<div class="kpi"><div class="etq">Lejos con tu propuesta</div><div class="num">{miles(total_ahora)}</div>
  {f'<div class="delta">▼ {miles(acercaste)} menos</div>' if nuevos else ''}</div>
<div class="kpi verde"><div class="etq">Acercaste a</div><div class="num">{miles(acercaste)}</div></div>
""", unsafe_allow_html=True)

    if acercaste:
        por_mun = (pd.Series(pob[acercados], index=loc.loc[acercados, "municipio"])
                   .groupby(level=0).sum().sort_values(ascending=False).head(6))
        st.markdown('<div class="seccion">Acercados por municipio</div>', unsafe_allow_html=True)
        filas = "".join(
            f'<div class="fila"><span>{m}</span><b>{miles(v)}</b></div>'
            f'<div class="barra" style="width:{100 * v / por_mun.iloc[0]:.0f}%"></div>'
            for m, v in por_mun.items())
        st.markdown(filas, unsafe_allow_html=True)
    else:
        st.markdown('<div class="ayuda">Da clic en una localidad del mapa, o escríbela a la izquierda, para ver el impacto.</div>',
                    unsafe_allow_html=True)

    ver_algoritmo = False
    if es_profesor:
        st.markdown('<div class="seccion">Contra el algoritmo</div>', unsafe_allow_html=True)
        ver_algoritmo = st.toggle("Mostrar la propuesta del algoritmo", value=False)
    if ver_algoritmo:
        cuantos = max(len(nuevos), 1)
        elegidos, acerca_algoritmo = mejores_ubicaciones(loc, lejos_antes, pob, radio, cuantos)
        st.markdown(f"""
<div class="fila"><span>Tu propuesta</span><b>{miles(acercaste) if nuevos else '—'}</b></div>
<div class="fila"><span>Algoritmo ({cuantos})</span><b style="color:#ff40aa">{miles(acerca_algoritmo)}</b></div>
""" + "".join(f'<div class="fila"><span>◎ {r.localidad}, {r.municipio}</span><b>{miles(r.acerca_a)}</b></div>'
              for r in elegidos.itertuples()), unsafe_allow_html=True)
        st.caption("Elige entre localidades de 1,000 habitantes o más la que acerca a más personas. "
                   "No sabe de carreteras, lengua, costos ni de lo que pide la comunidad.")
    else:
        elegidos = pd.DataFrame()

    @st.dialog("Localidades que siguen lejos", width="large")
    def ver_datos():
        mascara = lejos_ahora & (pob > 0)
        tabla = loc.loc[mascara, ["localidad", "municipio", "poblacion", "pob_lengua_indigena", "denue_registra_localidad"]].copy()
        tabla.insert(2, s["quien"], pob[mascara])
        tabla["km al más cercano"] = distancia_ahora[mascara].round(1)
        tabla["% habla lengua indígena"] = (100 * tabla["pob_lengua_indigena"] / tabla["poblacion"].clip(lower=1)).round(0)
        tabla = tabla.drop(columns=["poblacion", "pob_lengua_indigena"]).rename(
            columns={"denue_registra_localidad": "¿el DENUE registra la localidad?"})
        st.dataframe(tabla.sort_values(s["quien"], ascending=False), hide_index=True, width="stretch")
        st.download_button("Descargar CSV", tabla.to_csv(index=False).encode("utf-8"), "localidades_lejos.csv")

    st.markdown('<div class="seccion">Datos</div>', unsafe_allow_html=True)
    if st.button("Ver tabla de localidades", width="stretch"):
        ver_datos()


# ---------- Mapa ----------

def con_texto(df, titulo, detalle):
    """Agrega las columnas que usa la etiqueta al pasar el mouse."""
    return df.assign(titulo=titulo, detalle=detalle)


todas = loc.loc[pob > 0, ["localidad", "municipio", "lat", "lon"]].assign(gente=pob[pob > 0])
todas = con_texto(todas, todas["localidad"] + ", " + todas["municipio"],
                  todas["gente"].map(miles) + f" {s['quien']} · clic para colocar aquí")


def columnas(mascara, color=None):
    df = loc.loc[mascara & (pob > 0), ["localidad", "municipio", "lat", "lon"]].assign(
        gente=pob[mascara & (pob > 0)], km=distancia_ahora[mascara & (pob > 0)].round(0))
    if color is None:  # rampa amarilla → naranja → roja, según cuánta gente queda lejos
        t = np.sqrt(df["gente"] / max(pob[lejos_antes].max(), 1)).to_numpy()
        df["color"] = [[255, int(195 - 160 * x), int(57 * x), 235] for x in t]
    else:
        df["color"] = [color + [235]] * len(df)
    return con_texto(df, df["localidad"] + ", " + df["municipio"],
                     df["gente"].map(miles).astype(str) + f" {s['quien']} · a " + df["km"].astype(int).astype(str) + " km")


escala = 90000 / max(pob[lejos_antes].max(), 1)
tipo = "ColumnLayer" if vista_3d else "ScatterplotLayer"
dimension = ({"get_elevation": "gente", "elevation_scale": escala, "radius": 1700, "extruded": True} if vista_3d
             else {"get_radius": "gente", "radius_scale": 3, "radius_min_pixels": 3, "radius_max_pixels": 30})

servicio_existente = con_texto(existentes[servicio], existentes[servicio]["nombre"],
                               existentes[servicio]["municipio"] + " · " + servicio.lower() + " existente")

capas = [
    pdk.Layer("ScatterplotLayer", id="candidatos", data=todas, get_position=["lon", "lat"], get_radius=700,
              radius_min_pixels=2, get_fill_color=[140, 150, 175, 70], pickable=True, auto_highlight=True,
              highlight_color=[255, 255, 255, 180]),
    *([pdk.Layer("ScatterplotLayer", id="radios_existentes", data=servicio_existente, get_position=["lon", "lat"],
                 get_radius=radio * 1000, get_fill_color=CIAN + [14], stroked=True, get_line_color=CIAN + [90],
                 line_width_min_pixels=1)] if ver_existentes and ver_radios else []),
    pdk.Layer(tipo, id="lejos", data=columnas(lejos_ahora), get_position=["lon", "lat"], get_fill_color="color",
              pickable=True, auto_highlight=True, **dimension),
    pdk.Layer(tipo, id="acercados", data=columnas(acercados, VERDE), get_position=["lon", "lat"],
              get_fill_color="color", pickable=True, auto_highlight=True, **dimension),
    *([pdk.Layer("ScatterplotLayer", id="halo_existentes", data=servicio_existente, get_position=["lon", "lat"],
                 get_radius=4500, radius_min_pixels=9, get_fill_color=CIAN + [55]),
       pdk.Layer("ScatterplotLayer", id="existentes", data=servicio_existente, get_position=["lon", "lat"],
                 get_radius=1900, radius_min_pixels=5, get_fill_color=CIAN + [255], stroked=True,
                 get_line_color=[255, 255, 255, 230], line_width_min_pixels=1.5, pickable=True)] if ver_existentes else []),
]
if nuevos:
    propuestas = pd.DataFrame(nuevos)
    capas += [
        pdk.Layer("ScatterplotLayer", id="radios", data=propuestas, get_position=["lon", "lat"], get_radius=radio * 1000,
                  get_fill_color=VERDE + [28], stroked=True, get_line_color=VERDE + [200], line_width_min_pixels=2),
        pdk.Layer("ScatterplotLayer", id="nuevos", data=con_texto(propuestas, "Tu propuesta", propuestas["cerca_de"]),
                  get_position=["lon", "lat"], get_radius=2200, radius_min_pixels=7, get_fill_color=[255, 255, 255, 255],
                  stroked=True, get_line_color=VERDE + [255], line_width_min_pixels=3, pickable=True),
    ]
if len(elegidos):
    capas += [
        pdk.Layer("ScatterplotLayer", id="algoritmo_radio", data=elegidos, get_position=["lon", "lat"],
                  get_radius=radio * 1000, filled=False, stroked=True, get_line_color=MAGENTA + [220],
                  line_width_min_pixels=2),
        pdk.Layer("ScatterplotLayer", id="algoritmo", data=con_texto(elegidos, "Propuesta del algoritmo",
                  elegidos["localidad"] + " · acerca a " + elegidos["acerca_a"].map(miles)),
                  get_position=["lon", "lat"], get_radius=2200, radius_min_pixels=7, get_fill_color=MAGENTA + [255],
                  stroked=True, get_line_color=[255, 255, 255, 255], line_width_min_pixels=2, pickable=True),
    ]

# Un cambio mínimo en el zoom inicial basta para que el mapa regrese a la vista completa al presionar "Centrar mapa"
vista = pdk.ViewState(latitude=20.7, longitude=-88.8, zoom=7.45 + 0.001 * (st.session_state.get("centrados", 0) % 2), pitch=50 if vista_3d else 0, bearing=-12 if vista_3d else 0)
evento = lienzo.pydeck_chart(
    pdk.Deck(
        layers=capas,
        initial_view_state=vista,
        # Sin zoom con doble clic: cada clic coloca un servicio. El zoom es con la rueda o pellizcando el trackpad.
        views=[pdk.View(type="MapView", controller={"doubleClickZoom": False})],
        map_style=pdk.map_styles.CARTO_DARK,
        tooltip={"html": "<b>{titulo}</b><br/>{detalle}",
                 "style": {"background": "rgba(22,26,36,.95)", "color": "#e8ecf4", "fontSize": "12px",
                           "border": "1px solid rgba(255,255,255,.1)", "borderRadius": "8px", "padding": "8px 10px"}},
    ),
    height=900, on_select="rerun", selection_mode="single-object", key=f"mapa_{servicio}",
)

# Un clic en una localidad la agrega a la propuesta y vuelve a calcular todo.
seleccion = evento.get("selection", {}).get("objects", {}) if evento else {}
for capa in ("candidatos", "lejos", "acercados"):
    if seleccion.get(capa):
        obj = seleccion[capa][0]
        firma = (servicio, round(obj["lat"], 5), round(obj["lon"], 5))
        if firma != st.session_state.get("ultimo_clic"):
            st.session_state.ultimo_clic = firma
            nuevos.append({"lat": obj["lat"], "lon": obj["lon"], "cerca_de": f"{obj['localidad']}, {obj['municipio']}"})
            st.rerun()
        break

