
# main.py
import streamlit as st

# ⚠️ Doit être la PREMIÈRE commande Streamlit de la page et appelée UNE SEULE fois
st.set_page_config(page_title="AIMStock Web", page_icon="📦", layout="wide")

from interface.dashboard import app

if __name__ == "__main__":
    app()
