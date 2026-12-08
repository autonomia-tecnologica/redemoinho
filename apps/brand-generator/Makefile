# Sequência determinística da identidade Redemoinho.
#
# O código mora em `apps/brand-generator/`; o dado (tokens, SVG-fonte e `dist/`)
# continua em `brand/`. Tudo roda como usuário: nada de sudo, /etc ou /usr. O
# destino de install-icons é ${XDG_DATA_HOME:-$HOME/.local/share}/icons.
#
#   make -C apps/brand-generator help
#   make -C apps/brand-generator generate
#   make -C apps/brand-generator check
#   make -C apps/brand-generator test
#   make -C apps/brand-generator install-icons

PYTHON ?= python3
FUZZ_ITERATIONS ?= 1000
APP := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))
REPO := $(abspath $(APP)../..)
BRAND := $(REPO)/brand
# Suítes por assunto: cada uma mora em `tests/brand/<assunto>/`.
SUITES := apps desktop identity lib services theme ui

.PHONY: help generate check identity identity-check wordmark wordmark-check test fuzz install-icons clean

help:
	@echo "alvos:"
	@echo "  generate         gera os temas, os ícones e o papel de parede em brand/dist"
	@echo "  check            confere brand/dist e as assinaturas das duas marcas (sem escrever)"
	@echo "  identity         regera os SVG de marca de Autonomia Tecnológica e Redemoinho"
	@echo "  identity-check   confere os SVG de marca contra a fórmula e o vetor oficial"
	@echo "  wordmark         regera a palavra contornada do Redemoinho (precisa de fontTools)"
	@echo "  test             roda os testes da identidade"
	@echo "  fuzz             roda o fuzzer do SVG (FUZZ_ITERATIONS, padrão 1000)"
	@echo "  install-icons    gera e instala o tema de ícones em ~/.local/share/icons"
	@echo "  clean            apaga brand/dist (tudo é regenerável)"
	@echo
	@echo "não roda ui/make_ui_icons.py: ele copia para o portal, que é consumidor."

generate:
	$(PYTHON) $(APP)theme/make_theme.py
	$(PYTHON) $(APP)apps/make_icons.py
	$(PYTHON) $(APP)identity/autonomia/make_applications.py
	$(PYTHON) $(APP)services/make_services.py
	$(PYTHON) $(APP)desktop/make_icon_theme.py
	$(PYTHON) $(APP)desktop/make_wallpaper.py

identity:
	$(PYTHON) $(APP)identity/redemoinho/make_logo.py
	$(PYTHON) $(APP)identity/autonomia/make_logo.py

identity-check:
	$(PYTHON) $(APP)identity/redemoinho/make_logo.py --check
	$(PYTHON) $(APP)identity/autonomia/make_logo.py --check

wordmark:
	$(PYTHON) $(APP)identity/typography/make_wordmark.py

wordmark-check:
	$(PYTHON) $(APP)identity/typography/make_wordmark.py --check

check:
	$(PYTHON) $(APP)theme/make_theme.py --check
	$(PYTHON) $(APP)services/make_services.py --check
	$(PYTHON) $(APP)identity/autonomia/make_applications.py --check
	$(PYTHON) $(APP)desktop/make_icon_theme.py --check
	$(PYTHON) $(APP)desktop/make_wallpaper.py --check
	$(MAKE) --no-print-directory -f $(APP)Makefile identity-check
	$(MAKE) --no-print-directory -f $(APP)Makefile test

test:
	@set -e; for suite in $(SUITES); do \
		echo "== tests/brand/$$suite"; \
		( cd $(REPO) && $(PYTHON) -m unittest discover -s tests/brand/$$suite -p 'test_*.py' ); \
	done

fuzz:
	$(PYTHON) $(REPO)/tests/brand/desktop/fuzz/fuzz_svg.py --iterations $(FUZZ_ITERATIONS)

install-icons:
	$(PYTHON) $(APP)desktop/make_icon_theme.py
	bash $(APP)desktop/install.sh --no-generate

clean:
	rm -rf -- $(BRAND)/dist
