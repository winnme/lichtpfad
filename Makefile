ESPHOME ?= esphome
.PHONY: help lint test check build size-report
help:
	@echo 'make lint | test | check | build | release | size-report | dfu-test SFU=path | manager-check | manager-audit (ESPHome 2026.12.1, Node 24, npm ci in tests/)'
lint:
	ESPHOME="$(ESPHOME)" scripts/03_validate_all.sh
test:
	bash scripts/11_test_mesh.sh
	npm --prefix tests test
	TEST_EMBEDDED=1 node tests/test_web.cjs
check: lint test
build:
	ESPHOME="$(ESPHOME)" bash scripts/04_build_all.sh

.PHONY: release
release:
	ESPHOME="$(ESPHOME)" bash scripts/10_prepare_release.sh --incremental

size-report: build
	python3 tests/test_cloud_discovery.py
	python3 scripts/size_report.py

.PHONY: manager-check manager-audit
manager-check:
	cd lichtpfad_manager && ruff check server.py dfu.py bluez_probe.py steinel.py lpcfg.py portable.py gateway_config.py tests && ruff format --check server.py dfu.py bluez_probe.py steinel.py lpcfg.py portable.py gateway_config.py tests
	cd lichtpfad_manager && npm exec -- prettier --check src tests/browser.mjs index.html vite.config.ts tsconfig.json package.json
	npm --prefix lichtpfad_manager run build
	cd lichtpfad_manager && python3 -m pytest -q tests
	npm --prefix lichtpfad_manager run browser
manager-audit:
	npm --prefix lichtpfad_manager audit
	pip-audit -r lichtpfad_manager/requirements.txt

.PHONY: dfu-test
dfu-test:
	@test -f "$$SFU" || { echo 'make dfu-test SFU=/path/to/spot-1.9.0.sfu'; exit 1; }
	python3 tests/test_resources.py
	SFU="$$(realpath "$$SFU")" && cd lichtpfad_manager && python3 -m pytest -q -s tests/test_dfu.py
