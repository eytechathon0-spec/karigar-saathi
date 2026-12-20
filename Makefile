.PHONY: install backend-install frontend-install migrate dev-backend dev-frontend test lint format eval

install: backend-install frontend-install

backend-install:
	cd backend && python -m pip install -r requirements-dev.txt

frontend-install:
	cd frontend && npm install

migrate:
	cd backend && alembic upgrade head

dev-backend:
	cd backend && uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

test:
	cd backend && pytest
	cd frontend && npm run typecheck

lint:
	cd backend && ruff check . && ruff format --check .

format:
	cd backend && ruff format . && ruff check --fix .

eval:
	cd backend && python -m evaluation.run_extraction_eval
