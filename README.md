# NBA 3PT Probability Analyzer

Aplicación web en Streamlit para analizar triples NBA por partido.

## Publicar (sin instalar Python)
1. Descomprime este ZIP en tu computadora.
2. Entra al repositorio nuevo de GitHub.
3. Pulsa **Add file → Upload files**.
4. Arrastra `app.py`, `requirements.txt` y la carpeta `.streamlit` (incluido `config.toml`).
5. Pulsa **Commit changes**.
6. Entra a https://share.streamlit.io/ e inicia sesión con GitHub.
7. Crea una app, selecciona el repositorio y el archivo principal `app.py`.

## Fuente de datos
La app usa endpoints públicos de ESPN para buscar jugadores y obtener game logs. No requiere API Key ni cuenta en Big Balls Data. ESPN no publica un contrato estable para estos endpoints, por lo que puede cambiar el formato o limitar consultas. La app muestra avisos si no puede interpretar los datos.

## Importante
- Los cálculos son frecuencias históricas, no predicciones garantizadas.
- La actualización se realiza al pulsar los botones de consulta. La actualización automática diaria aún no está activada; primero hay que validar que ESPN entregue los datos correctamente en Streamlit Cloud.
- La fuente pública de ESPN puede tener limitaciones de cobertura o disponibilidad.
