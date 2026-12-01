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
	@echo "não roda make_ui_icons.py: ele copia para o portal, que é consumidor."
	@echo "o patch do backup do Kvaesitso não tem alvo: ele recebe um arquivo do aparelho"
	@echo "  (brand/android/kvaesitso_backup.py; receita em brand/android/README.md)."

generate:
	$(PYTHON) $(BRAND)make_theme.py
	$(PYTHON) $(BRAND)make_icons.py
	$(PYTHON) $(BRAND)make_services.py
	$(PYTHON) $(BRAND)make_icon_theme.py
	$(PYTHON) $(BRAND)make_android_iconpack.py
	$(PYTHON) $(BRAND)make_wallpaper.py

check:
	$(PYTHON) $(BRAND)make_theme.py --check
	$(PYTHON) $(BRAND)make_services.py --check
	$(PYTHON) $(BRAND)make_icon_theme.py --check
	$(PYTHON) $(BRAND)make_android_iconpack.py --check
	$(PYTHON) $(BRAND)make_wallpaper.py --check
	$(PYTHON) -m unittest discover -s $(BRAND)tests -p 'test_*.py'

test:
	$(PYTHON) -m unittest discover -s $(BRAND)tests -p 'test_*.py'

fuzz:
	$(PYTHON) $(BRAND)tests/fuzz/fuzz_svg.py --iterations $(FUZZ_ITERATIONS)

install-icons:
	$(PYTHON) $(BRAND)make_icon_theme.py
	bash $(BRAND)desktop/install.sh --no-generate

android-iconpack:
	$(PYTHON) $(BRAND)make_android_iconpack.py

clean:
	rm -rf -- $(BRAND)dist
