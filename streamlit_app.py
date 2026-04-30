import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import random

st.set_page_config(
    page_title="SLI/SLO Error Budget Tracker",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500&family=DM+Mono&display=swap');
  html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
  .stApp { background: #080f1c; }

  .slo-card {
    background: linear-gradient(135deg,#0d1b30 0%,#0a1525 100%);
    border-radius:14px; padding:1.2rem 1.4rem;
    border:1px solid rgba(99,179,237,0.15); margin-bottom:10px;
  }
  .slo-name { font-size:0.8rem; font-weight:500; color:rgba(255,255,255,0.7); margin-bottom:4px; }
  .slo-target { font-size:0.7rem; color:rgba(255,255,255,0.35); margin-bottom:10px; }
  .slo-status-ok   { color:#68d391; font-size:1.6rem; font-weight:500; }
  .slo-status-warn  { color:#f6ad55; font-size:1.6rem; font-weight:500; }
  .slo-status-breach{ color:#fc8181; font-size:1.6rem; font-weight:500; }

  .budget-bar-wrap { background:rgba(255,255,255,0.06); border-radius:6px; height:8px; margin:8px 0; overflow:hidden; }
  .budget-bar { height:8px; border-radius:6px; transition:width 0.5s; }

  .burn-alert {
    padding:10px 14px; border-radius:8px; margin-bottom:8px;
    font-size:0.78rem; border-left:3px solid;
  }
  .burn-critical { background:rgba(245,101,101,0.1); border-left-color:#fc8181; color:#fbd5d5; }
  .burn-warning  { background:rgba(237,137,54,0.1);  border-left-color:#f6ad55; color:#fde8c8; }
  .burn-ok       { background:rgba(72,187,120,0.08); border-left-color:#68d391; color:#c6f6d5; }

  .section-head {
    font-size:0.7rem; font-weight:500; letter-spacing:0.12em;
    text-transform:uppercase; color:rgba(255,255,255,0.3);
    margin-bottom:0.75rem; padding-bottom:0.5rem;
    border-bottom:1px solid rgba(255,255,255,0.06);
  }
  div[data-testid="stSidebar"] { background:#060c18; border-right:1px solid rgba(99,179,237,0.08); }
  .stTabs [data-baseweb="tab"] { color: rgba(255,255,255,0.5); }
  .stTabs [aria-selected="true"] { color: #63b3ed; }
</style>
""", unsafe_allow_html=True)

# ── SLO definitions ───────────────────────────────────────────────────────────
SLO_DEFINITIONS = {
    "API Availability":        {"target": 99.9,  "window_days": 30, "sli_type": "availability"},
    "Request Latency p99":     {"target": 99.5,  "window_days": 30, "sli_type": "latency",      "threshold_ms": 500},
    "Request Latency p95":     {"target": 99.9,  "window_days": 30, "sli_type": "latency",      "threshold_ms": 200},
    "Error Rate":              {"target": 99.95, "window_days": 28, "sli_type": "error_rate"},
    "Payment Processing":      {"target": 99.99, "window_days": 30, "sli_type": "availability"},
    "Search Relevance":        {"target": 95.0,  "window_days": 7,  "sli_type": "quality"},
    "Data Pipeline Freshness": {"target": 99.0,  "window_days": 14, "sli_type": "freshness"},
}
SERVICES = ["api-gateway","payment-svc","search-svc","data-pipeline","auth-service","cdn","db-proxy"]

@st.cache_data(ttl=60)
def generate_metrics(days, seed, incident_rate):
    random.seed(seed); np.random.seed(seed)
    now     = datetime.now()
    minutes = days * 24 * 60
    ts      = [now - timedelta(minutes=minutes-i) for i in range(0, minutes, 5)]
    n       = len(ts)

    # Base availability with realistic incidents
    avail  = np.ones(n)
    # Inject incidents
    n_incidents = max(1, int(n * incident_rate * 0.001))
    for _ in range(n_incidents):
        start = random.randint(0, n-20)
        dur   = random.randint(3, 60)
        sev   = random.uniform(0.3, 1.0)
        avail[start:start+dur] = np.random.uniform(1-sev, 1-sev*0.3, min(dur, n-start))

    # Latency p50/p95/p99 (ms)
    base_lat = 45
    lat_p50  = np.random.normal(base_lat, 8, n) * (2 - avail)
    lat_p95  = lat_p50 * np.random.uniform(2.5, 3.5, n)
    lat_p99  = lat_p50 * np.random.uniform(4.5, 7.0, n)

    # Error rate (%)
    error_rate = (1 - avail) * 100 + np.abs(np.random.normal(0.05, 0.03, n))

    # Request volume with daily pattern
    hour_of_day  = np.array([(t.hour + t.minute/60) for t in ts])
    daily_pattern = 0.3 + 0.7 * np.sin(np.pi * (hour_of_day - 6) / 12) ** 2
    daily_pattern = np.clip(daily_pattern, 0.1, 1)
    req_per_min   = (np.random.normal(800, 80, n) * daily_pattern).astype(int)

    df = pd.DataFrame({
        "timestamp":   ts,
        "availability": np.clip(avail * 100, 0, 100),
        "lat_p50_ms":  np.clip(lat_p50, 10, 5000),
        "lat_p95_ms":  np.clip(lat_p95, 20, 8000),
        "lat_p99_ms":  np.clip(lat_p99, 30, 12000),
        "error_rate":  np.clip(error_rate, 0, 100),
        "req_per_min": np.clip(req_per_min, 0, None),
    })
    return df

def compute_slo_status(df, slo_name, slo_def):
    target  = slo_def["target"]
    sli_type= slo_def["sli_type"]
    if sli_type == "availability":
        current = df["availability"].mean()
    elif sli_type == "latency":
        threshold = slo_def["threshold_ms"]
        if "p99" in slo_name.lower(): col = "lat_p99_ms"
        else:                         col = "lat_p95_ms"
        current = (df[col] < threshold).mean() * 100
    elif sli_type == "error_rate":
        current = (1 - df["error_rate"].mean()/100) * 100
    else:
        current = target * random.uniform(0.97, 1.02)

    current       = min(current, 100)
    budget_total  = (100 - target)                        # minutes of allowed downtime in %
    budget_used   = max(0, target - current) if current < target else 0
    budget_remain = max(0, budget_total - budget_used)
    budget_pct    = (budget_remain / max(budget_total, 0.0001)) * 100

    # burn rate
    window = slo_def["window_days"]
    burn   = budget_used / max(budget_total, 0.0001)
    return {
        "current_sli": current, "target": target,
        "budget_total_pct": budget_total,
        "budget_used_pct": budget_used,
        "budget_remain_pct": budget_remain,
        "budget_pct": budget_pct,
        "burn_rate": burn,
        "status": "Breach" if current < target - budget_total*0.5
                  else ("At Risk" if budget_pct < 25 else "Healthy"),
    }

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 📊 SRE Controls")
    st.markdown('<div class="section-head">Time Window</div>', unsafe_allow_html=True)
    days    = st.selectbox("Rolling window", [7,14,28,30,90], index=3, format_func=lambda x: f"{x} days")
    seed    = st.number_input("Seed", value=7, step=1)
    inc_rate= st.slider("Incident frequency", 1, 20, 6)

    st.markdown('<div class="section-head" style="margin-top:1.5rem">Burn Rate Alerts</div>', unsafe_allow_html=True)
    burn_1h  = st.number_input("1h burn alert (×)", value=14.4, step=0.1, format="%.1f")
    burn_6h  = st.number_input("6h burn alert (×)", value=6.0,  step=0.1, format="%.1f")

    st.markdown('<div class="section-head" style="margin-top:1.5rem">Display</div>', unsafe_allow_html=True)
    sel_slos = st.multiselect("SLOs to show", list(SLO_DEFINITIONS.keys()),
                               default=list(SLO_DEFINITIONS.keys()))
    st.markdown("---")
    st.caption("Google SRE methodology · Error budget tracking")

# ── Data ──────────────────────────────────────────────────────────────────────
df = generate_metrics(days, int(seed), inc_rate)

slo_results = {}
for slo_name in sel_slos:
    slo_results[slo_name] = compute_slo_status(df, slo_name, SLO_DEFINITIONS[slo_name])

# ── Header ────────────────────────────────────────────────────────────────────
healthy = sum(1 for r in slo_results.values() if r["status"]=="Healthy")
at_risk = sum(1 for r in slo_results.values() if r["status"]=="At Risk")
breach  = sum(1 for r in slo_results.values() if r["status"]=="Breach")

st.markdown(f"""
<div style="display:flex;align-items:center;gap:16px;margin-bottom:0.5rem">
  <div style="font-size:1.8rem">📊</div>
  <div style="flex:1">
    <div style="font-size:1.4rem;font-weight:500;color:#e2e8f0">SLI / SLO Error Budget Tracker</div>
    <div style="font-size:0.8rem;color:rgba(255,255,255,0.35)">
      Google SRE methodology · {days}-day rolling window · Synthetic service metrics
    </div>
  </div>
  <div style="display:flex;gap:10px">
    <div style="text-align:center;background:rgba(72,187,120,0.12);border:1px solid rgba(72,187,120,0.3);
         border-radius:10px;padding:6px 16px">
      <div style="font-size:1.4rem;font-weight:500;color:#68d391">{healthy}</div>
      <div style="font-size:0.65rem;color:rgba(72,187,120,0.7);text-transform:uppercase;letter-spacing:0.08em">Healthy</div>
    </div>
    <div style="text-align:center;background:rgba(237,137,54,0.12);border:1px solid rgba(237,137,54,0.3);
         border-radius:10px;padding:6px 16px">
      <div style="font-size:1.4rem;font-weight:500;color:#f6ad55">{at_risk}</div>
      <div style="font-size:0.65rem;color:rgba(237,137,54,0.7);text-transform:uppercase;letter-spacing:0.08em">At Risk</div>
    </div>
    <div style="text-align:center;background:rgba(245,101,101,0.12);border:1px solid rgba(245,101,101,0.3);
         border-radius:10px;padding:6px 16px">
      <div style="font-size:1.4rem;font-weight:500;color:#fc8181">{breach}</div>
      <div style="font-size:0.65rem;color:rgba(245,101,101,0.7);text-transform:uppercase;letter-spacing:0.08em">Breach</div>
    </div>
  </div>
</div>
<hr style="border:none;border-top:1px solid rgba(255,255,255,0.06);margin:1rem 0 1.5rem">
""", unsafe_allow_html=True)

# ── SLO Cards ─────────────────────────────────────────────────────────────────
st.markdown('<div class="section-head">Error Budget Status — All SLOs</div>', unsafe_allow_html=True)
cols = st.columns(min(len(sel_slos), 4))
for i, (slo_name, res) in enumerate(slo_results.items()):
    with cols[i % len(cols)]:
        status     = res["status"]
        status_cls = "slo-status-ok" if status=="Healthy" else ("slo-status-warn" if status=="At Risk" else "slo-status-breach")
        status_icon= "✅" if status=="Healthy" else ("⚠️" if status=="At Risk" else "🔴")
        bar_color  = "#68d391" if res["budget_pct"] > 50 else ("#f6ad55" if res["budget_pct"] > 20 else "#fc8181")
        bar_pct    = max(0, min(100, res["budget_pct"]))

        st.markdown(f"""
        <div class="slo-card">
          <div class="slo-name">{status_icon} {slo_name}</div>
          <div class="slo-target">Target: {res["target"]}% · {SLO_DEFINITIONS[slo_name]["window_days"]}d window</div>
          <div class="{status_cls}">{res["current_sli"]:.3f}%</div>
          <div style="font-size:0.7rem;color:rgba(255,255,255,0.3);margin-top:3px">Current SLI</div>
          <div class="budget-bar-wrap">
            <div class="budget-bar" style="width:{bar_pct:.0f}%;background:{bar_color}"></div>
          </div>
          <div style="display:flex;justify-content:space-between;font-size:0.7rem;color:rgba(255,255,255,0.35)">
            <span>Budget used: {res["budget_used_pct"]:.4f}%</span>
            <span style="color:{bar_color}">{bar_pct:.0f}% remain</span>
          </div>
        </div>""", unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# ── Tabs: Metrics / Burn Rate / Incidents ─────────────────────────────────────
tab1, tab2, tab3 = st.tabs(["📈 Service Metrics", "🔥 Burn Rate Analysis", "🚨 Incident Timeline"])

with tab1:
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown('<div class="section-head">Availability & Error Rate</div>', unsafe_allow_html=True)
        df_h = df.set_index("timestamp").resample("1h").mean().reset_index()
        fig1 = make_subplots(specs=[[{"secondary_y":True}]])
        fig1.add_trace(go.Scatter(
            x=df_h["timestamp"], y=df_h["availability"], name="Availability %",
            fill="tozeroy", fillcolor="rgba(72,187,120,0.07)",
            line=dict(color="#68d391",width=2), mode="lines"
        ), secondary_y=False)
        fig1.add_trace(go.Scatter(
            x=df_h["timestamp"], y=df_h["error_rate"], name="Error rate %",
            line=dict(color="#fc8181",width=1.5,dash="dot"), mode="lines"
        ), secondary_y=True)
        # SLO line
        fig1.add_hline(y=99.9, line=dict(color="#f6ad55",dash="dash",width=1),
                       annotation_text="SLO 99.9%", secondary_y=False,
                       annotation=dict(font=dict(color="#f6ad55",size=10)))
        fig1.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="rgba(255,255,255,0.45)",size=11),
            legend=dict(orientation="h",y=1.08,bgcolor="rgba(0,0,0,0)"),
            margin=dict(l=0,r=0,t=10,b=0), height=250,
            xaxis=dict(gridcolor="rgba(255,255,255,0.04)"),
            yaxis=dict(gridcolor="rgba(255,255,255,0.04)",range=[98,100.1]),
            yaxis2=dict(showgrid=False),
        )
        st.plotly_chart(fig1, use_container_width=True)

    with col_b:
        st.markdown('<div class="section-head">Latency Percentiles (ms)</div>', unsafe_allow_html=True)
        fig2 = go.Figure()
        for col, color, name in [
            ("lat_p99_ms","#fc8181","p99"),
            ("lat_p95_ms","#f6ad55","p95"),
            ("lat_p50_ms","#68d391","p50"),
        ]:
            fig2.add_trace(go.Scatter(
                x=df_h["timestamp"], y=df_h[col], name=name,
                line=dict(color=color,width=1.5), mode="lines",
                fill="tozeroy" if col=="lat_p50_ms" else None,
                fillcolor="rgba(72,187,120,0.05)"
            ))
        fig2.add_hline(y=500, line=dict(color="#f6ad55",dash="dash",width=1),
                       annotation_text="SLO 500ms", annotation=dict(font=dict(color="#f6ad55",size=10)))
        fig2.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="rgba(255,255,255,0.45)",size=11),
            legend=dict(orientation="h",y=1.08,bgcolor="rgba(0,0,0,0)"),
            margin=dict(l=0,r=0,t=10,b=0), height=250,
            xaxis=dict(gridcolor="rgba(255,255,255,0.04)"),
            yaxis=dict(gridcolor="rgba(255,255,255,0.04)"),
        )
        st.plotly_chart(fig2, use_container_width=True)

    # Request volume
    st.markdown('<div class="section-head">Request Volume (req/min)</div>', unsafe_allow_html=True)
    fig3 = go.Figure(go.Scatter(
        x=df_h["timestamp"], y=df_h["req_per_min"],
        fill="tozeroy", fillcolor="rgba(99,179,237,0.07)",
        line=dict(color="#63b3ed",width=1.5), mode="lines",
        name="Requests/min"
    ))
    fig3.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="rgba(255,255,255,0.45)",size=11),
        margin=dict(l=0,r=0,t=0,b=0), height=160,
        xaxis=dict(gridcolor="rgba(255,255,255,0.04)"),
        yaxis=dict(gridcolor="rgba(255,255,255,0.04)"),
        showlegend=False,
    )
    st.plotly_chart(fig3, use_container_width=True)

with tab2:
    st.markdown('<div class="section-head">Multi-Window Burn Rate (Google SRE)</div>', unsafe_allow_html=True)
    # Compute rolling burn rates at different windows
    df_br = df.copy()
    df_br["good_min"] = (df_br["availability"] >= 99.9).astype(float)
    df_br = df_br.set_index("timestamp").resample("5min").mean()

    windows = {"1h":12, "6h":72, "1d":288, "3d":864}
    burn_data = {}
    for w_name, w_pts in windows.items():
        rolling_avail = df_br["good_min"].rolling(w_pts, min_periods=1).mean() * 100
        allowed_down  = 100 - 99.9
        burn_data[w_name] = ((99.9 - rolling_avail) / allowed_down).clip(lower=0)

    fig_burn = go.Figure()
    colors   = {"1h":"#fc8181","6h":"#f6ad55","1d":"#63b3ed","3d":"#b794f4"}
    for w_name, series in burn_data.items():
        fig_burn.add_trace(go.Scatter(
            x=series.index, y=series.values, name=w_name,
            line=dict(color=colors[w_name], width=1.8), mode="lines"
        ))
    fig_burn.add_hline(y=burn_1h, line=dict(color="#fc8181",dash="dash",width=1),
                        annotation_text=f"Fast burn alert ({burn_1h}×)",
                        annotation=dict(font=dict(color="#fc8181",size=10)))
    fig_burn.add_hline(y=burn_6h, line=dict(color="#f6ad55",dash="dash",width=1),
                        annotation_text=f"Slow burn alert ({burn_6h}×)",
                        annotation=dict(font=dict(color="#f6ad55",size=10)))
    fig_burn.add_hline(y=1, line=dict(color="rgba(255,255,255,0.15)",dash="dot",width=1),
                        annotation_text="Budget depletion rate",
                        annotation=dict(font=dict(color="rgba(255,255,255,0.4)",size=10)))
    fig_burn.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="rgba(255,255,255,0.45)",size=11),
        legend=dict(orientation="h",y=1.05,bgcolor="rgba(0,0,0,0)"),
        margin=dict(l=0,r=0,t=10,b=0), height=300,
        xaxis=dict(gridcolor="rgba(255,255,255,0.04)"),
        yaxis=dict(gridcolor="rgba(255,255,255,0.04)", title="Burn Rate (×)"),
    )
    st.plotly_chart(fig_burn, use_container_width=True)

    # Burn rate alert table
    st.markdown('<div class="section-head">Current Burn Rate Alerts</div>', unsafe_allow_html=True)
    latest_burns = {w: series.iloc[-1] for w, series in burn_data.items()}
    for w_name, burn_val in latest_burns.items():
        threshold = burn_1h if w_name == "1h" else (burn_6h if w_name == "6h" else 1.0)
        if burn_val > burn_1h:
            cls = "burn-critical"
            msg = f"🔴 FAST BURN — {burn_val:.1f}× rate over {w_name} window. Budget exhausted in {(1/burn_val*days*24):.1f}h"
        elif burn_val > burn_6h:
            cls = "burn-warning"
            msg = f"⚠️ SLOW BURN — {burn_val:.1f}× rate over {w_name} window. Page on-call if sustained."
        else:
            cls = "burn-ok"
            msg = f"✅ Normal — {burn_val:.2f}× rate over {w_name} window."
        st.markdown(f'<div class="burn-alert {cls}">{msg}</div>', unsafe_allow_html=True)

with tab3:
    st.markdown('<div class="section-head">Incident Detection Timeline</div>', unsafe_allow_html=True)
    # Find incidents (where availability dropped below 99.9)
    df_inc = df.copy()
    df_inc["below_slo"] = df_inc["availability"] < 99.9
    df_inc["incident_group"] = (df_inc["below_slo"] != df_inc["below_slo"].shift()).cumsum()
    incidents = df_inc[df_inc["below_slo"]].groupby("incident_group").agg(
        start=("timestamp","min"), end=("timestamp","max"),
        min_avail=("availability","min"), avg_err=("error_rate","mean")
    ).reset_index()
    incidents["duration_min"] = (incidents["end"]-incidents["start"]).dt.total_seconds()/60
    incidents["severity"] = incidents["min_avail"].apply(
        lambda x: "P1" if x < 95 else ("P2" if x < 99 else "P3")
    )
    incidents = incidents.sort_values("start", ascending=False).head(20)

    fig_inc = go.Figure()
    sev_colors = {"P1":"#fc8181","P2":"#f6ad55","P3":"#f6e05e"}
    for _, inc in incidents.iterrows():
        color = sev_colors.get(inc["severity"],"#68d391")
        fig_inc.add_trace(go.Scatter(
            x=[inc["start"], inc["end"]],
            y=[inc["min_avail"], inc["min_avail"]],
            mode="lines+markers",
            name=f'{inc["severity"]} — {inc["duration_min"]:.0f}min',
            line=dict(color=color, width=4),
            marker=dict(size=8, color=color),
            hovertemplate=f'<b>{inc["severity"]}</b><br>Start: {inc["start"].strftime("%m/%d %H:%M")}<br>Duration: {inc["duration_min"]:.0f}min<br>Min avail: {inc["min_avail"]:.2f}%<extra></extra>'
        ))
    fig_inc.add_hline(y=99.9, line=dict(color="rgba(255,255,255,0.2)",dash="dash",width=1),
                      annotation_text="SLO 99.9%", annotation=dict(font=dict(color="rgba(255,255,255,0.4)",size=10)))
    fig_inc.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="rgba(255,255,255,0.45)",size=11),
        showlegend=False, margin=dict(l=0,r=0,t=10,b=0), height=260,
        xaxis=dict(gridcolor="rgba(255,255,255,0.04)"),
        yaxis=dict(gridcolor="rgba(255,255,255,0.04)", range=[90, 100.2], title="Availability %"),
    )
    st.plotly_chart(fig_inc, use_container_width=True)

    # Incident table
    if len(incidents) > 0:
        st.markdown('<div class="section-head">Incident Log</div>', unsafe_allow_html=True)
        for _, inc in incidents.head(10).iterrows():
            sev   = inc["severity"]
            color = sev_colors.get(sev,"#68d391")
            ttd   = f'{inc["duration_min"]:.0f} min'
            st.markdown(f"""
            <div style="display:flex;align-items:center;gap:12px;padding:8px 12px;
                 background:rgba(255,255,255,0.025);border-radius:8px;margin-bottom:5px;
                 border-left:3px solid {color}">
              <span style="color:{color};font-weight:600;font-size:0.8rem;min-width:24px">{sev}</span>
              <span style="color:rgba(255,255,255,0.35);font-size:0.75rem;min-width:130px">{inc["start"].strftime("%b %d %H:%M")}</span>
              <span style="color:rgba(255,255,255,0.55);font-size:0.78rem;flex:1">Duration: {ttd}</span>
              <span style="color:rgba(255,255,255,0.4);font-size:0.75rem">Min avail: {inc["min_avail"]:.2f}%</span>
              <span style="color:rgba(255,255,255,0.3);font-size:0.75rem">Err rate: {inc["avg_err"]:.1f}%</span>
            </div>""", unsafe_allow_html=True)
    else:
        st.success("No SLO breaches detected in the selected window.")

# ── Footer ────────────────────────────────────────────────────────────────────
st.markdown("""
<hr style="border:none;border-top:1px solid rgba(255,255,255,0.06);margin:2rem 0 1rem">
<div style="text-align:center;color:rgba(255,255,255,0.2);font-size:0.75rem">
  Google SRE Error Budget methodology · Plotly · Synthetic metrics · Kalyan Rachapudi
</div>
""", unsafe_allow_html=True)
