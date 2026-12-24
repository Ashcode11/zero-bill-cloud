.PHONY: help preflight
help:
	@echo "make preflight   check this laptop (read-only, writes a log to ./logs)"
	@echo "Other targets arrive as their phase passes."
preflight:
	@bash scripts/00-preflight.sh
