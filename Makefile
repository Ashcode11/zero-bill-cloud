.PHONY: help preflight dashboard demo-prepare demo demo-live demo-clean
help:
	@echo "make preflight     check this laptop (writes a log to ./logs)"
	@echo "make demo-prepare  download Floci once, needs internet"
	@echo "make dashboard     live dashboard on http://localhost:8088"
	@echo "make demo          crash demo without pauses"
	@echo "make demo-live     crash demo, waits for Enter between steps"
	@echo "make demo-clean    remove the demo container and volume"
preflight:
	@bash scripts/00-preflight.sh
dashboard:
	@bash scripts/20-dashboard.sh
demo-prepare:
	@bash scripts/10-crash-demo.sh prepare
demo:
	@bash scripts/10-crash-demo.sh auto
demo-live:
	@bash scripts/10-crash-demo.sh run
demo-clean:
	@bash scripts/10-crash-demo.sh clean
