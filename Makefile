.PHONY: setup bootstrap start demo test test-server test-web smoke native-check pg-clean clean

# Interpreter used to create the venv. Override on hosts where `python3` is not
# 3.11+ (e.g. Amazon Linux 2023, whose default python3 is 3.9):
#   make setup PYTHON=python3.11
PYTHON ?= python3
VENV := server/.venv
PY := $(VENV)/bin/python
PG_CONTAINER := vad-postgres

## setup: create python venv, install server + web deps
setup:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r server/requirements.txt
	cd web && npm install

## bootstrap: configure the running Vault (OAuth RS / policies / secrets / DB engine / audit)
bootstrap:
	bash scripts/vault-bootstrap.sh

## start / demo: bring up Postgres(container) + Vault(dev) + broker + bootstrap + GUI
start demo:
	bash scripts/start.sh

## native-check: verify Vault native OAuth RS resolution end-to-end (needs Vault + Postgres)
native-check:
	$(PY) scripts/native_check.py

## test: run all server + web tests
test: test-server test-web

test-server:
	cd server && .venv/bin/python -m pytest -q

test-web:
	cd web && npm test

## smoke: drive the running broker through the scenario matrix
smoke:
	$(PY) scripts/smoke.py

## pg-clean: remove the PostgreSQL demo container
pg-clean:
	-docker rm -f $(PG_CONTAINER)

## clean: remove venv, node_modules, build output and logs
clean:
	rm -rf $(VENV) web/node_modules web/dist .broker.log .web.log .vault-dev.log
