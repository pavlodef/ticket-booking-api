.PHONY: install run test cov lint fmt docker-up docker-down

install:
	pip install -r requirements-dev.txt

run:
	uvicorn app.main:app --reload

test:
	pytest -q

cov:
	pytest --cov=app --cov-report=term-missing

lint:
	ruff check .
	ruff format --check .

fmt:
	ruff format .

docker-up:
	docker-compose up --build

docker-down:
	docker-compose down
