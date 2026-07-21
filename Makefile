.PHONY: test lint demo

lint:
	ruff check .

test:
	pytest tests/

demo:
	@echo "Starting services..."
	docker-compose -f deployment/docker-compose.yml up -d
	@echo "Waiting for services to be healthy..."
	sleep 15
	@echo "Running momentum strategy (checking logs)..."
	docker-compose -f deployment/docker-compose.yml logs --tail 20 platform
	@echo "Fetching OMS orders..."
	curl -s http://localhost:8082/orders || echo "OMS not ready"
	@echo "Showing audit trail (metrics)..."
	curl -s http://localhost:8080/metrics || echo "Metrics not ready"
	@echo "Killing MDS to simulate failure..."
	docker-compose -f deployment/docker-compose.yml kill mds
	@echo "Waiting for recovery (watchdog)..."
	sleep 10
	docker-compose -f deployment/docker-compose.yml logs --tail 20 platform
	@echo "Tearing down..."
	docker-compose -f deployment/docker-compose.yml down
