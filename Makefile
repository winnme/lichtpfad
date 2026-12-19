ESPHOME ?= esphome
.PHONY: help lint test check build size-report
help:
	@echo 'make lint | test | check | build | size-report (ESPHome 2026.7.3, Node 24, npm ci in tests/)'
lint:
	ESPHOME="$(ESPHOME)" scripts/03_validate_all.sh
	$(ESPHOME) config esphome/steinel-wroom-32.yaml
test:
	bash scripts/11_test_mesh.sh
	npm --prefix tests test
	TEST_EMBEDDED=1 node tests/test_web.cjs
check: lint test
build:
	$(ESPHOME) compile esphome/steinel-c3.yaml
	$(ESPHOME) compile esphome/steinel-wroom-32.yaml

size-report: build
	python3 scripts/size_report.py
