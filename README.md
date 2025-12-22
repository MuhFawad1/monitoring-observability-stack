# Monitoring & Observability Stack 📊

[![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?logo=prometheus&logoColor=white)](https://prometheus.io/)
[![Grafana](https://img.shields.io/badge/Grafana-F46800?logo=grafana&logoColor=white)](https://grafana.com/)
[![Loki](https://img.shields.io/badge/Loki-Logging-yellow)](https://grafana.com/oss/loki/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Complete monitoring and observability solution with Prometheus, Grafana, and Loki. Production-ready with pre-configured dashboards and alerting rules.

## 🎯 Features

- **Metrics**: Prometheus with service discovery and long-term storage
- **Logs**: Loki for log aggregation with Promtail
- **Visualization**: Grafana with custom dashboards
- **Alerting**: AlertManager with Slack/PagerDuty integration
- **Exporters**: Node, cAdvisor, Blackbox, and custom exporters
- **High Availability**: Optional HA configuration for production

## 📁 Repository Structure

```
monitoring-observability-stack/
├── docker/                 # Docker Compose setup
│   ├── docker-compose.yml
│   └── prometheus/
│       ├── prometheus.yml
│       └── alerts.yml
├── kubernetes/             # Kubernetes manifests
│   ├── prometheus/
│   ├── grafana/
│   └── loki/
├── dashboards/             # Grafana dashboards
│   ├── infrastructure.json
│   ├── kubernetes.json
│   └── application.json
└── alerting/               # Alert rules
    ├── infrastructure.yml
    └── application.yml
```

## 🚀 Quick Start with Docker Compose

```bash
# Clone repository
git clone https://github.com/YOUR_USERNAME/monitoring-observability-stack.git
cd monitoring-observability-stack/docker

# Start the stack
docker-compose up -d

# Access services
# Grafana: http://localhost:3000 (admin/admin)
# Prometheus: http://localhost:9090
# AlertManager: http://localhost:9093
```

## 🛠️ Components

| Component | Port | Purpose |
|-----------|------|---------|
| Grafana | 3000 | Visualization & dashboards |
| Prometheus | 9090 | Metrics collection & storage |
| Loki | 3100 | Log aggregation |
| Promtail | 9080 | Log collection agent |
| AlertManager | 9093 | Alert management |
| Node Exporter | 9100 | Host metrics |
| cAdvisor | 8080 | Container metrics |

## 📊 Pre-configured Dashboards

### Infrastructure Dashboard
- CPU, Memory, Disk usage across all nodes
- Network traffic and errors
- System load and uptime

### Kubernetes Dashboard  
- Cluster resource utilization
- Pod status and distribution
- Deployment health and replicas
- PersistentVolume usage

### Application Dashboard
- Request rate, latency, errors (RED metrics)
- Database query performance
- Cache hit rates
- Custom business metrics

## 🔔 Alerting Rules

### Infrastructure Alerts
```yaml
- name: infrastructure
  rules:
    - alert: HighCPUUsage
      expr: 100 - (avg by (instance) (irate(node_cpu_seconds_total{mode="idle"}[5m])) * 100) > 80
      for: 5m
      labels:
        severity: warning
      annotations:
        summary: "High CPU usage on {{ $labels.instance }}"
        description: "CPU usage is above 80% (current: {{ $value }}%)"

    - alert: DiskSpaceLow
      expr: (node_filesystem_avail_bytes / node_filesystem_size_bytes) * 100 < 10
      for: 5m
      labels:
        severity: critical
      annotations:
        summary: "Low disk space on {{ $labels.instance }}"
        description: "Disk space is below 10% (current: {{ $value }}%)"
```

### Application Alerts
```yaml
- name: application
  rules:
    - alert: HighErrorRate
      expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.05
      for: 5m
      labels:
        severity: critical
      annotations:
        summary: "High error rate detected"
        description: "Error rate is {{ $value }} requests/sec"
```

## 🔧 Configuration

### Prometheus Configuration

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

alerting:
  alertmanagers:
    - static_configs:
        - targets: ['alertmanager:9093']

rule_files:
  - '/etc/prometheus/alerts/*.yml'

scrape_configs:
  - job_name: 'prometheus'
    static_configs:
      - targets: ['localhost:9090']

  - job_name: 'node-exporter'
    static_configs:
      - targets: ['node-exporter:9100']

  - job_name: 'cadvisor'
    static_configs:
      - targets: ['cadvisor:8080']
```

### Grafana Data Sources

Automatically provisioned:
- Prometheus (default)
- Loki (logs)

## 📚 Kubernetes Deployment

```bash
# Deploy with Helm
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts

# Install Prometheus
helm install prometheus prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace \
  --values kubernetes/prometheus/values.yaml

# Install Loki
helm install loki grafana/loki-stack \
  --namespace monitoring \
  --values kubernetes/loki/values.yaml
```

## 💡 Usage Examples

### Query Prometheus Metrics

```promql
# CPU usage by instance
100 - (avg by (instance) (irate(node_cpu_seconds_total{mode="idle"}[5m])) * 100)

# Memory usage percentage
(node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes) / node_memory_MemTotal_bytes * 100

# HTTP request rate
rate(http_requests_total[5m])
```

### Search Logs in Loki

```logql
# All logs from a specific namespace
{namespace="production"}

# Error logs
{namespace="production"} |= "error"

# HTTP 5xx errors
{namespace="production"} | json | status >= 500
```

## 📄 License

MIT License - see LICENSE file for details.

---

**Monitor everything! 📈**
