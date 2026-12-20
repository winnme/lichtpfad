ESPHOME ?= esphome
.PHONY: help lint test check build size-report
help:
	@echo 'make lint | test | check | build | release | size-report | dfu-test SFU=path | manager-check | manager-audit | manager-image | manager-example | ha-live-check | manager-pair | manager-recovery-check | manager-demo | manager-demo-check | manager-demo-stop | manager-live | manager-live-check | manager-live-stop (ESPHome 2026.12.1, Node 24, npm ci in tests/)'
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
	cd lichtpfad_manager && ruff check ../scripts/private_https.py ../scripts/private_rotate.py ../scripts/manager_recovery.py ../scripts/manager_pair.py server.py vendor_codec.py vendor_simulation.py roster.py recovery.py administration.py discovery.py dfu.py bluez_probe.py steinel.py mesh_setup.py lpcfg.py portable.py editor.py profile_runtime.py simulator.py journal.py gateway_config.py live_reference.py tests && ruff format --check ../scripts/private_https.py ../scripts/private_rotate.py ../scripts/manager_recovery.py ../scripts/manager_pair.py server.py vendor_codec.py vendor_simulation.py roster.py recovery.py administration.py discovery.py dfu.py bluez_probe.py steinel.py mesh_setup.py lpcfg.py portable.py editor.py profile_runtime.py simulator.py journal.py gateway_config.py live_reference.py tests
	cd lichtpfad_manager && npm exec -- prettier --check src tests/browser.mjs tests/demo.mjs tests/example.mjs tests/live.mjs tests/readings.mjs tests/manufacturerComparison.mjs tests/vendor.mjs index.html vite.config.ts tsconfig.json package.json
	node --test lichtpfad_manager/tests/readings.mjs lichtpfad_manager/tests/manufacturerComparison.mjs
	npm --prefix lichtpfad_manager run build
	cd lichtpfad_manager && python3 -m pytest -q tests
	npm --prefix lichtpfad_manager run browser
	cd lichtpfad_manager && node tests/vendor.mjs
manager-audit:
	npm --prefix lichtpfad_manager audit
	pip-audit -r lichtpfad_manager/requirements.txt

.PHONY: dfu-test
dfu-test:
	@test -f "$$SFU" || { echo 'make dfu-test SFU=/path/to/spot-1.9.0.sfu'; exit 1; }
	python3 tests/test_resources.py
	SFU="$$(realpath "$$SFU")" && cd lichtpfad_manager && python3 -m pytest -q -s tests/test_dfu.py

DOCKER ?= docker
DEMO_COMPOSE = $(DOCKER) compose -f -
DEMO_CONFIG = lichtpfad_manager/tests/compose.demo.yaml
MANAGER_VERSION := $(shell sed -n 's/^version: //p' lichtpfad_manager/config.yaml)

.PHONY: manager-image manager-demo manager-demo-check manager-demo-stop
manager-image:
	cd lichtpfad_manager && tar cf - Dockerfile .dockerignore package*.json index.html tsconfig.json vite.config.ts src requirements.txt *.py | $(DOCKER) build -t lichtpfad-manager:$(MANAGER_VERSION) -t lichtpfad-manager:offline-demo -

manager-demo:
	@mkdir -p output/simulator
	$(CXX) -std=c++17 -Wall -Wextra -Werror -static -Os -s -I tests/lpcfg -I esphome/components/steinel_mesh tests/lpcfg/simulator.cpp -o output/simulator/lpcfg-simulator
	tar cf - -C "$(CURDIR)/lichtpfad_manager/tests" Dockerfile.simulator -C "$(CURDIR)/lichtpfad_manager" simulator.py -C "$(CURDIR)/output/simulator" lpcfg-simulator | $(DOCKER) build -f Dockerfile.simulator -t lichtpfad-manager:simulator -
	$(DEMO_COMPOSE) config --quiet < $(DEMO_CONFIG)
	$(DEMO_COMPOSE) up -d < $(DEMO_CONFIG)
	@echo 'Offline demo at http://127.0.0.1:18099/ for up to 29 minutes'

manager-demo-check:
	$(DEMO_COMPOSE) config --quiet < $(DEMO_CONFIG)
	node lichtpfad_manager/tests/demo.mjs

manager-demo-stop:
	$(DEMO_COMPOSE) down < $(DEMO_CONFIG)

.PHONY: manager-live manager-live-check manager-live-stop
manager-live:
	python3 scripts/manager_live.py "$(DOCKER)" $(if $(filter 1,$(FACTORY)),--factory)
manager-live-check:
	node lichtpfad_manager/tests/live.mjs
manager-live-stop:
	$(DEMO_COMPOSE) down < lichtpfad_manager/tests/compose.live.yaml

.PHONY: manager-recovery-check
manager-recovery-check:
	python3 scripts/manager_recovery.py "$(DOCKER)" "lichtpfad-manager:$(MANAGER_VERSION)"

.PHONY: manager-example
manager-example:
	@mkdir -p output
	@umask 077; if [ ! -e output/manager-example.json ]; then node lichtpfad_manager/tests/example.mjs > output/manager-example.json; fi
	@echo "Offline example at output/manager-example.json"

.PHONY: manager-pair
manager-pair:
	PYTHONPATH=lichtpfad_manager python3 scripts/manager_pair.py

.PHONY: ha-live-check
ha-live-check:
	timeout 90 python3 scripts/ha_live_check.py

.PHONY: private-https
private-https:
	python3 scripts/private_https.py "$(IP)"
	$(ESPHOME) compile output/private-https-$(IP)/gateway.yaml

.PHONY: private-rotate private-verify
private-rotate private-verify:
	PYTHONPATH=lichtpfad_manager python3 scripts/private_rotate.py "output/private-https-$(IP)" $(if $(filter private-verify,$@),--verify-only)
