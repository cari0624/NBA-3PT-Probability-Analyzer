import re
import time
from datetime import date
from urllib.parse import quote

import pandas as pd
import requests
import streamlit as st

st.set_page_config(page_title="NBA 3PT Probability Analyzer", page_icon="🏀", layout="wide")

st.markdown("""
<style>
.stApp{background:#070b14;color:#f4f7fb}
[data-testid="stSidebar"]{background:#0b1424;border-right:1px solid #203858}
h1,h2,h3{color:#f7faff}
div[data-testid="stMetric"]{background:#101d32;border:1px solid #1d5da5;padding:12px;border-radius:12px}
div[data-testid="stMetricValue"]{color:#62adff}
.stButton>button,.stDownloadButton>button{background:#176bc4;color:white;border:0;border-radius:8px}
.small{color:#9eb2cc;font-size:.88rem}
</style>
""", unsafe_allow_html=True)

BASE = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba"
SITE = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
HEADERS = {"User-Agent":"Mozilla/5.0 (compatible; NBA3PTAnalyzer/1.0)", "Accept":"application/json"}

def get_json(url, params=None):
    r = requests.get(url, params=params, headers=HEADERS, timeout=25)
    r.raise_for_status()
    return r.json()

def find_nodes(obj, wanted):
    """Search nested ESPN JSON for dictionaries containing one of the wanted keys."""
    found=[]
    if isinstance(obj, dict):
        keys={str(k).lower() for k in obj}
        if any(k.lower() in keys for k in wanted):
            found.append(obj)
        for v in obj.values():
            found.extend(find_nodes(v,wanted))
    elif isinstance(obj,list):
        for v in obj:
            found.extend(find_nodes(v,wanted))
    return found

def get_player(name):
    # ESPN public search endpoint; no API key required.
    payload=get_json("https://site.web.api.espn.com/apis/search/v2", {
        "query":name, "limit":10, "sport":"basketball", "league":"nba"
    })
    candidates=[]
    def walk(x):
        if isinstance(x,dict):
            if x.get("id") and any(k in x for k in ("displayName","fullName","name")):
                candidates.append(x)
            for v in x.values(): walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(payload)
    # Remove duplicates and select the closest matching athlete name.
    unique={}
    for p in candidates:
        pid=str(p.get("id"))
        nm=p.get("displayName") or p.get("fullName") or p.get("name") or ""
        if pid and nm: unique[pid]=(p,nm)
    if not unique:
        return None
    target=re.sub(r"[^a-z]","",name.lower())
    ranked=sorted(unique.values(), key=lambda x: (
        0 if re.sub(r"[^a-z]","",x[1].lower())==target else
        1 if target in re.sub(r"[^a-z]","",x[1].lower()) else 2
    ))
    p,nm=ranked[0]
    return {"id":str(p["id"]),"name":nm,
            "headshot":p.get("headshot") or p.get("image")}

def parse_stat_value(value):
    if isinstance(value,(int,float)): return float(value)
    if isinstance(value,str):
        m=re.search(r"-?\d+(?:\.\d+)?",value)
        if m:
            try:return float(m.group())
            except:return None
    return None

def extract_gamelog(payload, player_name):
    # ESPN's v3 gamelog response can change shape. Look for event rows and stat arrays.
    rows=[]
    events=[]
    def walk(x):
        if isinstance(x,dict):
            if any(k in x for k in ("eventId","event_id","gameId")) and any(k in x for k in ("stats","statistics","values","opponent")):
                events.append(x)
            for v in x.values(): walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(payload)
    seen=set()
    for e in events:
        event_id=str(e.get("eventId") or e.get("event_id") or e.get("gameId") or "")
        if event_id and event_id in seen: continue
        if event_id: seen.add(event_id)
        stats=e.get("stats") or e.get("statistics") or e.get("values") or []
        stat_map={}
        if isinstance(stats,dict):
            stat_map={str(k).lower():v for k,v in stats.items()}
        elif isinstance(stats,list):
            for s in stats:
                if isinstance(s,dict):
                    label=str(s.get("name") or s.get("abbreviation") or s.get("displayName") or s.get("label") or "").lower()
                    val=s.get("value",s.get("displayValue"))
                    if label: stat_map[label]=val
        # Find three pointers made/attempted from common ESPN abbreviations.
        made=None; attempted=None
        for k,v in stat_map.items():
            compact=re.sub(r"[^a-z0-9]","",k)
            if compact in ("3pm","fg3m","threepointfieldgoalsmade","threepointersmade","3ptm"): made=parse_stat_value(v)
            if compact in ("3pa","fg3a","threepointfieldgoalsattempted","threepointersattempted","3pta"): attempted=parse_stat_value(v)
        # Some game log rows have a flat stats array with positional values; do not guess those.
        if made is None: continue
        dt=e.get("date") or e.get("gameDate") or e.get("eventDate") or ""
        opp=e.get("opponent") or e.get("opponentName") or e.get("opponentDisplayName") or "—"
        if isinstance(opp,dict): opp=opp.get("displayName") or opp.get("name") or "—"
        mins=e.get("minutes") or e.get("min") or "—"
        try: made=int(made)
        except: continue
        attempted=int(attempted) if attempted is not None else None
        pct=round(100*made/attempted,1) if attempted else None
        row={"Jugador":player_name,"Fecha":str(dt)[:10] or "—","Rival":opp,
             "3PM":made,"3PA":attempted,"3P%":pct,"Minutos":mins}
        for n in range(1,6): row[f"{n}+"]=made>=n
        rows.append(row)
    return pd.DataFrame(rows)

@st.cache_data(ttl=1800, show_spinner=False)
def player_history(name, season):
    player=get_player(name)
    if not player: return None,pd.DataFrame(),"No encontré al jugador. Prueba con su nombre completo en inglés."
    payload=get_json(f"{BASE}/athletes/{quote(player['id'])}/gamelog",{"season":int(season)})
    df=extract_gamelog(payload,player["name"])
    if not df.empty and "Fecha" in df:
        df=df.drop_duplicates(subset=["Fecha","Rival","3PM"]).sort_values("Fecha",ascending=False)
    return player,df,None

def rate(df,n):
    if df.empty or f"{n}+" not in df:return 0,0,0.0
    s=df[f"{n}+"].dropna()
    if len(s)==0:return 0,0,0.0
    hits=int(s.sum())
    return hits,len(s),round(hits/len(s)*100,1)

st.title("🏀 NBA 3PT Probability Analyzer")
st.markdown('<p class="small">Estadísticas partido por partido · Frecuencias históricas · Análisis de triples</p>',unsafe_allow_html=True)
st.info("Fuente: endpoints públicos de ESPN. No se requiere API Key. La disponibilidad y el formato de datos dependen de ESPN.")

with st.sidebar:
    st.header("Configuración")
    season=st.number_input("Temporada (año final)",min_value=2019,max_value=2030,value=2027,step=1,
                           help="2027 corresponde a la temporada 2026-27.")
    st.caption("Escribe los nombres de los jugadores en inglés.")
    watchlist=st.text_area("Jugadores a seguir (uno por línea)",
      "Stephen Curry\nJayson Tatum\nLaMelo Ball\nDamian Lillard\nJalen Brunson\nTyrese Maxey\nDonovan Mitchell\nAnthony Edwards\nDesmond Bane\nBuddy Hield",height=190)
    names=[x.strip() for x in watchlist.splitlines() if x.strip()]
    if st.button("Limpiar caché / actualizar"):
        st.cache_data.clear()
        st.rerun()

tabs=st.tabs(["Daily Candidates","Player Analyzer","Matchup Analysis","Game History","Probability Rankings","Results Tracker"])

def fetch_watchlist():
    records=[]; errors=[]
    bar=st.progress(0)
    for i,nm in enumerate(names):
        try:
            p,df,err=player_history(nm,int(season))
            if err: errors.append(f"{nm}: {err}")
            elif not df.empty: records.extend(df.to_dict("records"))
            else: errors.append(f"{nm}: ESPN no devolvió un historial legible.")
        except Exception as e: errors.append(f"{nm}: {e}")
        bar.progress((i+1)/max(1,len(names)))
        time.sleep(.15)
    bar.empty()
    return pd.DataFrame(records),errors

with tabs[0]:
    st.subheader("Daily Candidates")
    threshold=st.selectbox("Objetivo",["1+","2+","3+","4+","5+"],index=1,key="daily_threshold")
    if st.button("Cargar candidatos",key="daily_load"):
        st.session_state.daily_go=True
    if st.session_state.get("daily_go"):
        with st.spinner("Consultando historiales de jugadores…"):
            df,errs=fetch_watchlist()
        if not df.empty:
            out=[]
            for player,g in df.groupby("Jugador"):
                h,total,pct=rate(g,int(threshold[0]))
                out.append({"Jugador":player,"Frecuencia histórica":pct,"Aciertos":f"{h}/{total}",
                            "Partidos":total,"Últimos 5 (3PM)":", ".join(map(str,g.head(5)["3PM"].tolist()))})
            st.dataframe(pd.DataFrame(out).sort_values("Frecuencia histórica",ascending=False),use_container_width=True,hide_index=True)
            st.caption("Frecuencia histórica descriptiva; no es una probabilidad garantizada del próximo partido.")
        else: st.warning("No se recibieron historiales de jugadores.")
        if errs:
            with st.expander("Detalles de consulta"):
                for e in errs: st.write("• "+e)

with tabs[1]:
    st.subheader("Player Analyzer")
    q=st.text_input("Nombre del jugador", "Stephen Curry",key="player_q")
    if st.button("Analizar jugador",key="player_go"):
        st.session_state.player_selected=q
    if st.session_state.get("player_selected"):
        with st.spinner("Cargando historial…"):
            try: p,df,err=player_history(st.session_state.player_selected,int(season))
            except Exception as e: p,df,err=None,pd.DataFrame(),str(e)
        if err: st.warning(err)
        elif df.empty: st.info("ESPN encontró al jugador, pero no se pudieron interpretar sus estadísticas de triples en el game log.")
        else:
            if p and p.get("headshot"): st.image(p["headshot"],width=90)
            cols=st.columns(5)
            for i in range(1,6):
                h,total,pct=rate(df,i); cols[i-1].metric(f"{i}+ triples",f"{pct}%",f"{h}/{total}")
            st.dataframe(df,use_container_width=True,hide_index=True)
            st.download_button("Descargar CSV",df.to_csv(index=False).encode(),f"{q.replace(' ','_')}_gamelog.csv","text/csv")

with tabs[2]:
    st.subheader("Matchup Analysis")
    q=st.text_input("Jugador", "Jayson Tatum",key="match_q")
    opp=st.text_input("Rival (opcional)",placeholder="Ej. Lakers o LAL",key="match_opp")
    if st.button("Analizar rival",key="match_go"):
        st.session_state.match_selected=q
    if st.session_state.get("match_selected"):
        try: p,df,err=player_history(st.session_state.match_selected,int(season))
        except Exception as e: p,df,err=None,pd.DataFrame(),str(e)
        if err: st.warning(err)
        elif not df.empty:
            if opp: df=df[df["Rival"].astype(str).str.contains(opp,case=False,na=False)]
            if df.empty: st.info("No hay partidos contra ese rival en los datos devueltos.")
            else:
                st.metric("Partidos encontrados",len(df))
                st.dataframe(df,use_container_width=True,hide_index=True)
                for n in range(1,6):
                    h,total,pct=rate(df,n); st.write(f"**{n}+ triples:** {h}/{total} ({pct}%)")

with tabs[3]:
    st.subheader("Game History")
    q=st.text_input("Jugador", "LaMelo Ball",key="history_q")
    count=st.slider("Partidos a mostrar",1,20,10)
    if st.button("Ver historial",key="history_go"):
        st.session_state.history_selected=q
    if st.session_state.get("history_selected"):
        try: p,df,err=player_history(st.session_state.history_selected,int(season))
        except Exception as e: p,df,err=None,pd.DataFrame(),str(e)
        if err: st.warning(err)
        elif not df.empty: st.dataframe(df.head(count),use_container_width=True,hide_index=True)
        else: st.info("No hay datos de partidos interpretables.")

with tabs[4]:
    st.subheader("Probability Rankings")
    chosen=st.selectbox("Umbral",["1+","2+","3+","4+","5+"],key="rank_threshold")
    if st.button("Crear ranking",key="rank_go"):
        st.session_state.rank_go=True
    if st.session_state.get("rank_go"):
        with st.spinner("Calculando frecuencias…"):
            df,errs=fetch_watchlist()
        if not df.empty:
            rows=[]
            for player,g in df.groupby("Jugador"):
                h,total,pct=rate(g,int(chosen[0]))
                rows.append({"Jugador":player,"Frecuencia histórica":pct,"Aciertos":f"{h}/{total}","Partidos":total})
            st.dataframe(pd.DataFrame(rows).sort_values("Frecuencia histórica",ascending=False),use_container_width=True,hide_index=True)
        else: st.warning("No hay datos para el ranking.")

with tabs[5]:
    st.subheader("Results Tracker")
    st.write("Registra tus selecciones y añade el resultado real cuando termine el partido.")
    if "picks" not in st.session_state: st.session_state.picks=[]
    with st.form("add_pick"):
        a,b,c=st.columns(3)
        player=a.text_input("Jugador")
        line=b.selectbox("Objetivo",["1+","2+","3+","4+","5+"])
        d=c.date_input("Fecha",date.today())
        add=st.form_submit_button("Agregar selección")
    if add and player.strip():
        st.session_state.picks.append({"Fecha":str(d),"Jugador":player.strip(),"Objetivo":line,"3PM real":None,"Acierto":None})
    for i,item in enumerate(st.session_state.picks):
        a,b,c,d=st.columns([2,1,1,1])
        a.write(f"{item['Fecha']} · **{item['Jugador']}** · {item['Objetivo']}")
        val=b.number_input("3PM real",0,15,0,key=f"real_{i}")
        if c.button("Guardar",key=f"save_{i}"):
            item["3PM real"]=val
            item["Acierto"]=val>=int(item["Objetivo"][0])
        if item["Acierto"] is not None: d.write("✅" if item["Acierto"] else "❌")
    if st.session_state.picks:
        pdf=pd.DataFrame(st.session_state.picks)
        st.dataframe(pdf,use_container_width=True,hide_index=True)
        st.download_button("Descargar seguimiento",pdf.to_csv(index=False).encode(),"results_tracker.csv","text/csv")

st.divider()
st.caption("NBA 3PT Probability Analyzer · Los resultados históricos no garantizan resultados futuros. Los datos se consultan al pulsar los botones; la actualización diaria automática se configurará después de validar el acceso a ESPN.")
