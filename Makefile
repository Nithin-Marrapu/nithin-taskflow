# Shortcuts for common commands. Usage: make <target>

.PHONY: help up up-mysql down logs test backend frontend

help:            ## Show this list
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

up:              ## Start everything with Docker (PostgreSQL)
	docker compose up -d --build

up-mysql:        ## Start everything with Docker (MySQL)
	docker compose -f docker-compose.mysql.yml up -d --build

down:            ## Stop the containers (data is kept)
	docker compose down

logs:            ## Follow the backend logs
	docker compose logs -f backend

test:            ## Run the backend tests
	cd backend && pytest -v

backend:         ## Run the API locally with live reload and demo data
	cd backend && SEED_DEMO_DATA=true uvicorn app.main:app --reload

frontend:        ## Run the web app locally with live reload
	cd frontend && npm run dev
