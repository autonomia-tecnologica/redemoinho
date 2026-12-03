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
SUITES := android apps desktop herdr lib services theme ui

.PHONY: help generate check test fuzz install-icons android-iconpack clean

help:
	@echo "alvos:"
	@echo "  generate         gera os temas, os ícones e o papel de parede em brand/dist"
	@echo "  check            confere se brand/dist está atualizado (sem escrever)"
	@echo "  test             roda os testes da identidade"
	@echo "  fuzz             roda o fuzzer do SVG (FUZZ_ITERATIONS, padrão 1000)"
	@echo "  install-icons    gera e instala o tema de ícones em ~/.local/share/icons"
	@echo "  android-iconpack gera o pacote ADW do Kvaesitso em brand/android/iconpack"
	@echo "  clean            apaga brand/dist (tudo é regenerável)"
	@echo
	@echo "não roda ui/make_ui_icons.py: ele copia para o portal, que é consumidor."
	@echo "o patch do backup do Kvaesitso não tem alvo: ele recebe um arquivo do aparelho"
	@echo "  (brand/android/kvaesitso_backup.py; receita em docs/brand/android/kvaesitso.md)."

generate:
	$(PYTHON) $(BRAND)theme/make_theme.py
	$(PYTHON) $(BRAND)apps/make_icons.py
	$(PYTHON) $(BRAND)services/make_services.py
	$(PYTHON) $(BRAND)desktop/make_icon_theme.py
	$(PYTHON) $(BRAND)android/make_android_iconpack.py
	$(PYTHON) $(BRAND)desktop/make_wallpaper.py

check:
	$(PYTHON) $(BRAND)theme/make_theme.py --check
	$(PYTHON) $(BRAND)services/make_services.py --check
	$(PYTHON) $(BRAND)desktop/make_icon_theme.py --check
	$(PYTHON) $(BRAND)android/make_android_iconpack.py --check
	$(PYTHON) $(BRAND)desktop/make_wallpaper.py --check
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

android-iconpack:
	$(PYTHON) $(BRAND)android/make_android_iconpack.py

clean:
	rm -rf -- $(BRAND)dist
