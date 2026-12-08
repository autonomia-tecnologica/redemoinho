# Sequência determinística da identidade Redemoinho.
#
# Tudo roda como usuário: nada de sudo, /etc ou /usr. O destino de install-icons é
# ${XDG_DATA_HOME:-$HOME/.local/share}/icons.
#
#   make -C brand help
#   make -C brand generate
#   make -C brand check
#   make -C brand test
#   make -C brand install-icons

PYTHON ?= python3
FUZZ_ITERATIONS ?= 1000
BRAND := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))
# Suítes por assunto: cada pasta tem os próprios `tests/`.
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
	$(PYTHON) $(BRAND)theme/make_theme.py
	$(PYTHON) $(BRAND)apps/make_icons.py
	$(PYTHON) $(BRAND)identity/autonomia/make_applications.py
	$(PYTHON) $(BRAND)services/make_services.py
	$(PYTHON) $(BRAND)desktop/make_icon_theme.py
	$(PYTHON) $(BRAND)desktop/make_wallpaper.py

identity:
	$(PYTHON) $(BRAND)identity/redemoinho/make_logo.py
	$(PYTHON) $(BRAND)identity/autonomia/make_logo.py

identity-check:
	$(PYTHON) $(BRAND)identity/redemoinho/make_logo.py --check
	$(PYTHON) $(BRAND)identity/autonomia/make_logo.py --check

wordmark:
	$(PYTHON) $(BRAND)identity/typography/make_wordmark.py

wordmark-check:
	$(PYTHON) $(BRAND)identity/typography/make_wordmark.py --check

check:
	$(PYTHON) $(BRAND)theme/make_theme.py --check
	$(PYTHON) $(BRAND)services/make_services.py --check
	$(PYTHON) $(BRAND)identity/autonomia/make_applications.py --check
	$(PYTHON) $(BRAND)desktop/make_icon_theme.py --check
	$(PYTHON) $(BRAND)desktop/make_wallpaper.py --check
	$(MAKE) --no-print-directory -f $(BRAND)Makefile identity-check
	$(MAKE) --no-print-directory -f $(BRAND)Makefile test

test:
	@set -e; for suite in $(SUITES); do \
		echo "== brand/$$suite"; \
		( cd $(BRAND)$$suite && $(PYTHON) -m unittest discover -s tests -p 'test_*.py' ); \
	done

fuzz:
	$(PYTHON) $(BRAND)desktop/tests/fuzz/fuzz_svg.py --iterations $(FUZZ_ITERATIONS)

install-icons:
	$(PYTHON) $(BRAND)desktop/make_icon_theme.py
	bash $(BRAND)desktop/install.sh --no-generate

clean:
	rm -rf -- $(BRAND)dist
