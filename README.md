# ¿Dónde lo pongo? Simulador de cobertura en Yucatán

App de Streamlit que usa `cobertura_yucatan.duckdb` (INEGI, Censo 2020 y DENUE).

Para correrla en tu computadora:

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Cuando diga "You can now view your Streamlit app", abre http://localhost:8501 en el navegador.

## Modo profesor

La propuesta del algoritmo no aparece para los alumnos. Para mostrarla al final de la clase, abre la app con `?profesor=<clave>` al final del link (por ejemplo, `http://localhost:8501/?profesor=<clave>`).

La clave está en `.streamlit/secrets.toml`, que no se sube a GitHub (`.gitignore`). Al publicar en Streamlit Community Cloud, copia esa línea en *Settings → Secrets* de la app.
