"""Interfaz de conversación de SecopClaro."""

import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from groq import RateLimitError

from secop_claro.asistente import Asistente
from secop_claro.indice import Indice

st.set_page_config(page_title="SecopClaro", page_icon="📑")
st.title("SecopClaro")
st.caption("Asistente documental para proveedores del SECOP II")
load_dotenv(Path(__file__).with_name(".env"))
try:
    secretos = st.secrets.to_dict()
except FileNotFoundError:
    secretos = {}
for nombre in ("GROQ_API_KEY", "TAVILY_API_KEY", "GROQ_MODEL"):
    if nombre in secretos and not os.getenv(nombre):
        os.environ[nombre] = str(secretos[nombre])


@st.cache_resource(show_spinner=False)
def cargar_indice():
    return Indice()


def mostrar_respuesta(turno):
    st.markdown(turno["content"])
    trazas = turno.get("trazas", [])
    if not trazas:
        return
    with st.expander(f"Traza de herramientas · {len(trazas)} consultas"):
        for numero, traza in enumerate(trazas, 1):
            st.markdown(f"**{numero}. `{traza['tool']}`**")
            st.json(traza["argumentos"], expanded=True)
            if traza.get("error"):
                st.warning(traza["error"])
            for fuente in traza["fuentes"]:
                if "url" in fuente:
                    st.markdown(f"- [{fuente['titulo']}]({fuente['url']})")
                else:
                    st.markdown(f"- {fuente['documento']}, p. {fuente['pagina']}")
            if not traza["fuentes"]:
                st.caption("Sin fuentes devueltas.")


turnos = st.session_state.setdefault("turnos", [])
st.session_state.setdefault("cerrado", False)
with st.sidebar:
    st.header("Colección")
    st.markdown("Registro de proveedores\n\nPresentación de ofertas\n\nGestión contractual")
    if st.button("Nueva conversación"):
        st.session_state.turnos = []
        st.session_state.cerrado = False
        st.rerun()
    if st.button("Terminar conversación", disabled=st.session_state.cerrado):
        st.session_state.cerrado = True
        st.rerun()
for turno in turnos:
    with st.chat_message(turno["role"]):
        mostrar_respuesta(turno)
if st.session_state.cerrado:
    st.info("La conversación terminó. Puedes iniciar una nueva desde la barra lateral.")
    st.stop()
if not all(os.getenv(nombre) for nombre in ("GROQ_API_KEY", "TAVILY_API_KEY")):
    st.info("Configura GROQ_API_KEY y TAVILY_API_KEY en .env o en Secrets de Streamlit.")
    st.stop()
pregunta = st.chat_input("Escribe una pregunta sobre SECOP II")
if pregunta and pregunta.strip():
    pregunta = pregunta.strip()
    if pregunta.lower() == "salir":
        st.session_state.cerrado = True
        st.rerun()
    with st.chat_message("user"):
        st.markdown(pregunta)
    with st.chat_message("assistant"):
        try:
            with st.status("Buscando evidencia…", expanded=False) as estado:
                asistente = Asistente(indice=cargar_indice())
                historial = [{"role": turno["role"], "content": turno["content"]} for turno in turnos]
                respuesta = asistente.responder(
                    pregunta, historial,
                    informar=lambda tool, args: st.write(f"`{tool}`", args),
                )
                estado.update(label="Consulta completada", state="complete", expanded=False)
            turno = {"role": "assistant", "content": respuesta.texto, "trazas": respuesta.trazas}
            turnos.extend([{"role": "user", "content": pregunta}, turno])
            mostrar_respuesta(turno)
        except RateLimitError:
            st.warning("Groq alcanzó un límite de uso. Vuelve a intentar cuando se restablezca la cuota.")
        except Exception as error:
            st.error(f"No se pudo completar la consulta ({type(error).__name__}). Verifica las claves y la conexión.")

