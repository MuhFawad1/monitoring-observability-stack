.DEFAULT_GOAL := help

help: ## Show targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

generate: ## Regenerate rules and dashboards from slos/
	uv run slogen generate slos

test: ## Unit tests, then promtool checks and alert tests
	uv run pytest
	uv run slogen generate slos --check
	promtool check rules generated/prometheus/*.yml
	promtool test rules tests/promtool/*.test.yml

up: ## Local stack: llm-gateway, traffic, Prometheus, Alertmanager, Grafana (ERROR_PERCENT=20 for an outage)
	cd stack && docker compose up -d
	@echo "Prometheus http://localhost:9090  Alertmanager http://localhost:9093  Grafana http://localhost:3000"

down: ## Stop the local stack
	cd stack && docker compose down

.PHONY: help generate test up down
