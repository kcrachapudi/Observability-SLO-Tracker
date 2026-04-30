# 📊 BurnWatch — SLI/SLO Error Budget Tracker

> **Observability Portfolio Project · Kalyan Rachapudi**
> A Google SRE-methodology error budget tracking dashboard built with Streamlit and Plotly.
> Tracks 7 SLOs simultaneously with multi-window burn rate analysis and incident detection.

---

## 📋 Table of Contents
- [What This Is](#what-this-is)
- [Live Demo](#live-demo)
- [Architecture](#architecture)
- [How It Works](#how-it-works)
- [SRE Concepts Explained](#sre-concepts-explained)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Running Locally](#running-locally)
- [Deploying to Streamlit Cloud](#deploying-to-streamlit-cloud)
- [Extending This App](#extending-this-app)

---

## What This Is

BurnWatch is a **Site Reliability Engineering (SRE) error budget tracker** that implements
Google's SRE methodology for service reliability management. It demonstrates:

- How **SLOs (Service Level Objectives)** define reliability targets for services
- How **error budgets** quantify how much downtime/degradation is acceptable
- How **burn rate** reveals whether you're consuming your error budget too fast
- How **multi-window burn rate alerts** (Google's recommended approach) reduce alert fatigue
- How **incident detection** automatically surfaces SLO breaches and their severity

All metrics are **synthetically generated** with realistic incident injection —
no real infrastructure required.

---

## Live Demo

🌐 **[View Live App →](https://your-streamlit-url.streamlit.app)**

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────────┐
│                       BurnWatch Architecture                              │
│                                                                           │
│  ┌────────────────────────┐     ┌──────────────────────────────────┐    │
│  │   Metric Generator      │     │     SLO Status Computer          │    │
│  │                         │     │                                  │    │
│  │  5-min resolution data  │────▶│  For each of 7 SLOs:            │    │
│  │  over rolling window    │     │  • current_sli (actual value)   │    │
│  │                         │     │  • budget_total (allowed loss)  │    │
│  │  Columns:               │     │  • budget_used (loss so far)    │    │
│  │  • availability %       │     │  • budget_remain %              │    │
│  │  • latency p50/p95/p99  │     │  • burn_rate (× normal)        │    │
│  │  • error_rate %         │     │  • status: Healthy/AtRisk/      │    │
│  │  • req_per_min          │     │    Breach                       │    │
│  │                         │     └──────────────────────────────────┘    │
│  │  Incidents injected at  │                    │                        │
│  │  configured frequency   │                    ▼                        │
│  └────────────────────────┘     ┌──────────────────────────────────┐    │
│                                  │       Dashboard (3 Tabs)          │    │
│  7 SLO Definitions:              │                                  │    │
│  • API Availability 99.9%        │  Tab 1: Service Metrics          │    │
│  • Request Latency p99 99.5%     │  • Availability + Error Rate     │    │
│  • Request Latency p95 99.9%     │  • Latency p50/p95/p99          │    │
│  • Error Rate 99.95%             │  • Request Volume               │    │
│  • Payment Processing 99.99%     │                                  │    │
│  • Search Relevance 95%          │  Tab 2: Burn Rate Analysis       │    │
│  • Data Pipeline 99%             │  • Multi-window chart (1h/6h/   │    │
│                                  │    1d/3d) with alert thresholds  │    │
│  Sidebar Controls:               │  • Per-window burn rate alerts   │    │
│  • Rolling window (7–90 days)    │                                  │    │
│  • Incident frequency            │  Tab 3: Incident Timeline        │    │
│  • Burn rate alert thresholds    │  • Availability timeline         │    │
│  • SLO selection                 │  • Incident log with P1/P2/P3   │    │
│                                  └──────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────────────┘

Error Budget Calculation:
  budget_total  = 100% - SLO_target%          (total allowed degradation)
  budget_used   = max(0, SLO_target - actual) (how much consumed)
  budget_remain = budget_total - budget_used  (what's left)
  budget_pct    = budget_remain / budget_total × 100

Burn Rate Calculation (Google SRE Workbook):
  burn_rate = budget_used_rate / ideal_budget_consumption_rate
  burn_rate > 1 = consuming budget faster than sustainable
  burn_rate of 14.4× over 1h = budget exhausted in ~3 days (fast burn)
  burn_rate of 6× over 6h = budget exhausted in ~5 days (slow burn)
```

---

## How It Works

### 1. Metric Generation
Generates 5-minute resolution time-series data for the rolling window:
- **Availability**: baseline ~99.95% with injected incident dips
- **Latency p50/p95/p99**: correlated with availability (incidents spike latency)
- **Error rate**: inverse of availability (outages = errors)
- **Request volume**: realistic daily traffic pattern (sinusoidal with business hours peak)

### 2. Incident Injection
Incidents are injected as availability dips:
- **Duration**: 3–60 minutes (realistic incident window)
- **Severity**: 0.3–1.0 (mild degradation to full outage)
- **Frequency**: controlled by the sidebar "incident frequency" slider
- **Detection**: automatically identified by finding windows where availability < SLO target

### 3. SLO Status Computation
For each of the 7 SLOs, the app calculates:
```
SLI (current)  = actual measured value over the window
Budget total   = 100% - target%  (e.g., 99.9% SLO → 0.1% budget)
Budget used    = max(0, target - SLI)
Budget remain  = budget_total - budget_used
Status         = Healthy (>25% remain) | At Risk (<25%) | Breach (>50% consumed)
```

### 4. Multi-Window Burn Rate
Google's recommended alerting approach uses 4 time windows simultaneously:
- **1h window** with 14.4× threshold → fast burn alert (page immediately)
- **6h window** with 6× threshold → slow burn alert (investigate urgently)
- **1d window** → trend visibility
- **3d window** → longer-term degradation

---

## SRE Concepts Explained

### SLI — Service Level Indicator
The **actual measured metric** for a service. Examples:
- Request success rate (successful requests / total requests)
- Latency: percentage of requests completing under 500ms
- Availability: percentage of time the service responds successfully

### SLO — Service Level Objective
The **target value** for an SLI over a time window. Examples:
- 99.9% of requests succeed over a 30-day rolling window
- 99.5% of requests complete in under 500ms

### Error Budget
The **allowed amount of unreliability** implicit in your SLO:
```
Error budget = 100% - SLO target
99.9% SLO → 0.1% error budget → 43.8 minutes/month of allowed downtime
99.99% SLO → 0.01% budget → 4.38 minutes/month of allowed downtime
```

### Burn Rate
How fast you're consuming the error budget **relative to the sustainable rate**:
- **Burn rate = 1**: consuming budget at exactly the sustainable rate
- **Burn rate = 2**: consuming 2× faster — budget gone in half the window
- **Burn rate = 14.4**: in 1 hour you've consumed 14.4× the hourly budget — page now

### Why Multi-Window?
Single-window alerts have problems:
- Short window → noisy (spikes trigger false alerts)
- Long window → slow (misses fast-burning incidents)

Multi-window uses short windows to detect fast burns AND long windows to catch slow drains.

### P1/P2/P3 Incident Classification
| Severity | Criteria | Response |
|---|---|---|
| P1 | Availability < 95% | Page immediately, all-hands |
| P2 | Availability 95–99% | Page on-call within 15 min |
| P3 | Availability 99–99.9% | Ticket, fix within business hours |

---

## Features

| Feature | Description |
|---|---|
| **SLO Status Cards** | 7 SLO cards with current SLI, error budget bar, and status indicator |
| **Summary Header** | Healthy/At Risk/Breach counts at a glance |
| **Tab 1: Service Metrics** | Availability+error rate (dual axis), latency percentiles, request volume |
| **Tab 2: Burn Rate** | Multi-window chart with configurable alert thresholds + per-window alerts |
| **Tab 3: Incidents** | Availability timeline with incident markers + P1/P2/P3 incident log |
| **SLO Selection** | Toggle which SLOs appear in the status cards |
| **Configurable Alerts** | Adjust 1h and 6h burn rate alert thresholds from sidebar |

---

## Tech Stack

| Library | Version | Purpose |
|---|---|---|
| `streamlit` | ≥1.32 | Web framework, tabs, reactive UI |
| `pandas` | ≥2.0 | Time-series resampling, rolling windows |
| `numpy` | ≥1.24 | Synthetic metric generation with realistic distributions |
| `plotly` | ≥5.18 | Time-series charts, area fills, dual Y-axis |

---

## Running Locally

```bash
cd Observability_SLO_Tracker
pip install -r requirements.txt
streamlit run app.py
# Opens at http://localhost:8501
```

---

## Deploying to Streamlit Cloud

```bash
git init
git add app.py requirements.txt README.md
git commit -m "Initial commit"
git remote add origin https://github.com/kcrachapudi/Observability_SLO_Tracker.git
git push -u origin main
# Then: share.streamlit.io → New app → select repo → Deploy
```

---

## Extending This App

### Connect to Real Prometheus Metrics
```python
# Query Prometheus for real SLI data:
import requests
result = requests.get("http://prometheus:9090/api/v1/query_range", params={
    "query": 'sum(rate(http_requests_total{status="200"}[5m])) / sum(rate(http_requests_total[5m]))',
    "start": "2024-01-01T00:00:00Z",
    "end":   "2024-01-31T23:59:59Z",
    "step":  "300"
}).json()
```

### Add PagerDuty Alerting
```python
# Trigger PagerDuty when burn rate threshold breached:
import pypd
if latest_burn_1h > burn_1h_threshold:
    pypd.Event.create(data={
        "routing_key": "your-integration-key",
        "event_action": "trigger",
        "payload": {"summary": f"Fast burn rate alert: {latest_burn_1h:.1f}×", "severity": "critical"}
    })
```

### Add SLO Configuration from YAML
```python
# Load SLO definitions from a config file instead of hardcoding:
import yaml
with open("slos.yaml") as f:
    SLO_DEFINITIONS = yaml.safe_load(f)
```

---

*Part of the Observability & SIEM portfolio domain · [View Portfolio](https://kcrachapudi.github.io)*
