from __future__ import annotations
import json
import uuid
import streamlit as st
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langgraph.types import Command

from database import baglanti, bekleyen_onaylar, init_db
from graph import _metin, graf_olustur

load_dotenv()
init_db()

st.set_page_config(page_title="Gym & PT Otomasyon Paneli", layout="wide")
st.title("Spor Salonu / PT Studio & Supplement Bar Otomasyonu")

if "graf" not in st.session_state:
    st.session_state.graf = graf_olustur()
if "thread_id" not in st.session_state:
    st.session_state.thread_id = f"ui-{uuid.uuid4()}"
if "sohbet" not in st.session_state:
    st.session_state.sohbet = []
if "aktif_interrupt" not in st.session_state:
    st.session_state.aktif_interrupt = None

sol_kolon, sag_kolon = st.columns([3, 2], gap="large")

with sol_kolon:
    st.subheader("Müşteri & Operasyon Asistanı")

    if st.button("Kritik Stok Taraması Başlat (Tedarik Workflow)", use_container_width=True):
        yeni_thread = f"stok-{uuid.uuid4()}"
        st.session_state.thread_id = yeni_thread
        config = {"configurable": {"thread_id": yeni_thread}}
        with st.spinner("Stoklar taranıyor ve tedarik sepeti hazırlanıyor..."):
            sonuc = st.session_state.graf.invoke({"mod": "stok"}, config)
        if sonuc.get("__interrupt__"):
            st.session_state.aktif_interrupt = sonuc["__interrupt__"][0].value
            st.session_state.sohbet.append(
                ("Asistan", "Kritik stoklar tespit edildi. Tedarik sepeti sağ taraftaki Patron Onay Kuyruğuna gönderildi.")
            )
        else:
            st.session_state.sohbet.append(("Asistan", _metin(sonuc["mesajlar"][-1])))
        st.rerun()

    st.divider()

    for kim, mesaj in st.session_state.sohbet:
        with st.chat_message("user" if kim == "Kullanıcı" else "assistant"):
            st.write(mesaj)

    kullanici_girdisi = st.chat_input("Örn: Yarın Ahmet Yılmaz ile müsait saatleri göster / Elif Demir seansını iptal et...")
    if kullanici_girdisi:
        st.session_state.sohbet.append(("Kullanıcı", kullanici_girdisi))
        config = {"configurable": {"thread_id": st.session_state.thread_id}}
        with st.spinner("Ajan kuralları kontrol ediyor ve işlem yapıyor..."):
            sonuc = st.session_state.graf.invoke(
                {"mod": "rezervasyon", "mesajlar": [HumanMessage(kullanici_girdisi)]},
                config,
            )
        if sonuc.get("__interrupt__"):
            st.session_state.aktif_interrupt = sonuc["__interrupt__"][0].value
            st.session_state.sohbet.append(
                ("Asistan", "Bu işlem işletme kuralları gereği doğrudan yapılamaz; sağ taraftaki Patron Onay Kuyruğuna gönderildi.")
            )
        else:
            st.session_state.sohbet.append(("Asistan", _metin(sonuc["mesajlar"][-1])))
        st.rerun()

with sag_kolon:
    st.subheader("Patron Onay Kuyruğu (Human-in-the-Loop)")
    bekleyenler = bekleyen_onaylar()

    if not bekleyenler:
        st.info("Şu an patron onayı bekleyen kritik işlem bulunmuyor.")
    else:
        for kayit in bekleyenler:
            detay = json.loads(kayit["detay"]) if isinstance(kayit["detay"], str) else kayit["detay"]
            with st.container(border=True):
                st.markdown(f"**Onay #{kayit['id']} — Tür:** `{kayit['tur']}`")
                st.json(detay)
                not_metni = st.text_input("Karar Notu (İsteğe bağlı)", key=f"not_{kayit['id']}")
                b1, b2 = st.columns(2)
                if b1.button("Onayla", key=f"onay_{kayit['id']}", type="primary", use_container_width=True):
                    config = {"configurable": {"thread_id": st.session_state.thread_id}}
                    if st.session_state.aktif_interrupt and st.session_state.aktif_interrupt.get("onay_id") == kayit["id"]:
                        sonuc = st.session_state.graf.invoke(
                            Command(resume={"onayla": True, "not": not_metni}), config
                        )
                        if sonuc.get("__interrupt__"):
                            st.session_state.aktif_interrupt = sonuc["__interrupt__"][0].value
                        else:
                            st.session_state.aktif_interrupt = None
                            st.session_state.sohbet.append(("Asistan", _metin(sonuc["mesajlar"][-1])))
                    else:
                        import tools as api
                        res = api.onayi_isle(kayit["id"], True, not_metni)
                        st.session_state.sohbet.append(("Asistan", res["mesaj"]))
                    st.rerun()

                if b2.button("Reddet", key=f"ret_{kayit['id']}", use_container_width=True):
                    config = {"configurable": {"thread_id": st.session_state.thread_id}}
                    if st.session_state.aktif_interrupt and st.session_state.aktif_interrupt.get("onay_id") == kayit["id"]:
                        sonuc = st.session_state.graf.invoke(
                            Command(resume={"onayla": False, "not": not_metni or "Patron tarafından reddedildi"}), config
                        )
                        if sonuc.get("__interrupt__"):
                            st.session_state.aktif_interrupt = sonuc["__interrupt__"][0].value
                        else:
                            st.session_state.aktif_interrupt = None
                            st.session_state.sohbet.append(("Asistan", _metin(sonuc["mesajlar"][-1])))
                    else:
                        import tools as api
                        res = api.onayi_isle(kayit["id"], False, not_metni or "Patron tarafından reddedildi")
                        st.session_state.sohbet.append(("Asistan", res["mesaj"]))
                    st.rerun()

    st.divider()
    st.subheader("Canlı Veritabanı Özeti")
    with baglanti() as conn:
        stok_rows = [dict(r) for r in conn.execute("SELECT urun_adi, stok_adedi, kritik_esik FROM stoklar").fetchall()]
        pt_rows = [dict(r) for r in conn.execute("SELECT id, antrenor, uye_adi, baslangic, durum FROM pt_takvimi").fetchall()]
    st.caption("Supplement Stok Durumu")
    st.dataframe(stok_rows, use_container_width=True, hide_index=True)
    st.caption("PT Seans Takvimi")
    st.dataframe(pt_rows, use_container_width=True, hide_index=True)