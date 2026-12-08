# Automação headless do monorepo Redemoinho.
#
# A mesma sequência roda na CI (.github/workflows/ci.yml): cada suíte roda de
# dentro da sua pasta, com `pytest` quando a suíte importa pytest e
# `unittest discover -s tests` no resto. O make não eleva privilégio: nada de
# elevação, serviço residente ou segredo.

PYTHON ?= python3
PATTERN ?= test_*.py
GITLEAKS ?= gitleaks
PACMAN ?= pacman
DEPS_FILE ?= deps/arch/core.txt
ANDROID_SDK ?= $(HOME)/.local/opt/android/Sdk
APPS := apps/panel  # the former apps and alerts modules were consolidated here

ROOT := $(dir $(abspath $(lastword $(MAKEFILE_LIST))))
DEPS := $(strip $(shell grep -vE '^[[:space:]]*(#|$$)' '$(ROOT)$(DEPS_FILE)' | tr '\n' ' '))

# Lint (deps/arch/dev.txt). `make lint` roda a ferramenta que estiver no PATH e
# imprime `skip` quando falta; ferramenta presente que reprova derruba o alvo.
# mypy cobre só os módulos já tipados; a lista cresce no retrofit (docs/architecture.md).
MYPY_FLAGS ?= --ignore-missing-imports
MYPY_TARGETS ?= tools/desktop/redemoinho-cli/redemoinho
SHELLCHECK_FLAGS ?= --severity=warning

# Pasta de cada suíte. O alvo é `test-<pasta>`. A suíte roda de dentro da pasta:
# `pytest tests` ou `unittest discover -s tests`. A exceção é a suíte cujo valor
# começa com `tests/`: é a pasta espelhada na raiz (regra do item 485) e roda de
# dentro da raiz, `pytest tests/...`. A matriz de .github/workflows/ci.yml tem que
# listar as mesmas suítes e a mesma pasta: tests/test_ci_parity.py confere.
SUITES := \
	root \
	apps/shared \
	apps/panel/backend \
	brand/apps \
	brand/desktop \
	brand/identity \
	brand/lib \
	brand/services \
	brand/theme \
	brand/ui \
	dotfiles \
	dotfiles/bin \
	services/backup \
	services/netmap \
	services/nut \
	services/uptime-kuma \
	ansible \
	ansible/scripts/vps \
	ansible/scripts/desktop \
	ansible/scripts/nas \
	tools/desktop/redemoinho-cli \
	tools/desktop/redemoinho-cli/vm \
	tools/desktop/redemoinho-cli/emulation \
	tools/desktop/redemoinho-cli/3d \
	tools/desktop/redemoinho-cli/web-helper \
	tools/desktop/redemoinho-cli/waydroid-helper \
	tools/desktop/redemoinho-cli/pii-scan \
	tools/atchi/atchi \
	tools/bitwarden-helper \
	tools/threat-model

SUITE_root := .
SUITE_apps/shared := apps/shared
SUITE_apps/panel/backend := apps/panel/backend
SUITE_brand/apps := brand/apps
SUITE_brand/desktop := brand/desktop
SUITE_brand/identity := brand/identity
SUITE_brand/lib := brand/lib
SUITE_brand/services := brand/services
SUITE_brand/theme := brand/theme
SUITE_brand/ui := brand/ui
SUITE_dotfiles := dotfiles/home/.local/bin
SUITE_dotfiles/bin := dotfiles/bin
SUITE_services/backup := tests/services/nas/backup
SUITE_services/netmap := tests/services/nas/netmap
SUITE_services/nut := tests/services/nas/nut
SUITE_services/uptime-kuma := tests/services/nas/uptime-kuma
SUITE_ansible := tests/ansible
SUITE_ansible/scripts/vps := ansible/scripts/vps
SUITE_ansible/scripts/desktop := ansible/scripts/desktop
SUITE_ansible/scripts/nas := ansible/scripts/nas
SUITE_tools/desktop/redemoinho-cli := tools/desktop/redemoinho-cli
SUITE_tools/desktop/redemoinho-cli/vm := tools/desktop/redemoinho-cli/vm
SUITE_tools/desktop/redemoinho-cli/emulation := tools/desktop/redemoinho-cli/emulation
SUITE_tools/desktop/redemoinho-cli/3d := tools/desktop/redemoinho-cli/3d
SUITE_tools/desktop/redemoinho-cli/web-helper := tools/desktop/redemoinho-cli/web-helper
SUITE_tools/desktop/redemoinho-cli/waydroid-helper := tools/desktop/redemoinho-cli/waydroid-helper
SUITE_tools/desktop/redemoinho-cli/pii-scan := tools/desktop/redemoinho-cli/pii-scan
SUITE_tools/atchi/atchi := tools/atchi/atchi
SUITE_tools/bitwarden-helper := tools/bitwarden-helper
SUITE_tools/threat-model := tools/threat-model

# A suíte do atchi importa o pacote `atchi`, que mora na pasta-mãe.
IMPORT_PATH_tools/atchi/atchi := tools/atchi

TEST_TARGETS := $(addprefix test-,$(SUITES))

.DEFAULT_GOAL := help
.PHONY: help test check lint deps secrets pii pii-gate hooks apks $(TEST_TARGETS) \
	test-threat-model threat-model-fetch threat-model-catalog

# Roda uma suíte. Pasta sem `tests` é ignorada, para o checkout que não trouxe
# uma suíte opcional não falhar por ausência. Quando o valor da suíte já é a
# pasta de testes em `tests/` na raiz, ela roda dali; no resto, `tests` dentro da
# pasta da suíte. O runner é `pytest` quando algum arquivo de teste importa
# pytest; `unittest discover` no resto.
define run_suite
set -eu; suite='$(SUITE_$(1))'; tests=tests; extra='$(IMPORT_PATH_$(1))'; \
if [ -n "$$extra" ]; then export PYTHONPATH='$(ROOT)'"$$extra$${PYTHONPATH:+:$$PYTHONPATH}"; fi; \
case "$$suite" in \
	tests/*) dir='$(ROOT)'; tests="$$suite" ;; \
	*) dir='$(ROOT)'"$$suite" ;; \
esac; \
if [ ! -d "$$dir/$$tests" ]; then echo "skip $$suite/tests (suíte ausente)"; \
elif grep -rqE '^[[:space:]]*(from[[:space:]]+pytest|import[[:space:]]+pytest)' --include='*.py' "$$dir/$$tests"; then \
	echo "== $$suite (pytest)"; ( cd "$$dir" && $(PYTHON) -m pytest -q "$$tests" ); \
else echo "== $$suite"; ( cd "$$dir" && $(PYTHON) -m unittest discover -s "$$tests" -p '$(PATTERN)' ); fi
endef

help:
	@echo "alvos:"
	@echo "  test                     roda todas as suítes que existem"
	@echo "  test-<pasta>             roda uma suíte:"
	@echo "                             $(TEST_TARGETS)"
	@echo "  apks                     gera os APKs da suíte em dist/"
	@echo "  test-threat-model        atalho de test-tools/threat-model"
	@echo "  threat-model-fetch       baixa o STIX do ATT&CK fixado em deps/pins/mitre-attack.txt"
	@echo "                             para frameworks/mitre-attack/<versão>/ (idempotente)"
	@echo "  threat-model-catalog     gera tools/threat-model/catalog/ a partir do STIX baixado"
	@echo "  deps                     instala $(DEPS_FILE) com pacman se já for root;"
	@echo "                             fora disso, imprime o comando para a pessoa"
	@echo "  secrets                  gitleaks no histórico + pii-scan no modo gate (CPF/CNPJ e sops barram)"
	@echo "  pii                      pii-scan estrito: aviso também barra (auditoria; lento)"
	@echo "  pii-gate                 pii-scan no modo gate com resumo (o que make secrets usa)"
	@echo "  hooks                    liga o pre-commit (gitleaks) e o pre-push (pii-scan) neste clone"
	@echo "  lint                     ruff + shellcheck + mypy (pula ferramenta ausente)"
	@echo "  check                    secrets + test"
	@echo
	@echo "pastas de teste:"
	@$(foreach suite,$(SUITES),echo "  $(suite) -> $(SUITE_$(suite))$(if $(filter tests/%,$(SUITE_$(suite))),,/tests)";)

test:
	@status=0; \
	for suite in $(SUITES); do \
		$(MAKE) --no-print-directory -C "$(ROOT)" test-$$suite || status=1; \
	done; \
	if [ "$$status" -ne 0 ]; then \
		echo "falhou: pelo menos uma suíte"; \
		exit 1; \
	fi

$(TEST_TARGETS): test-%:
	@$(call run_suite,$(SUITE_$*))

# Modelo de ameaça (docs/tools/threat-model.md). O fetch é o único alvo com rede: baixa só as
# URLs fixadas em deps/pins/mitre-attack.txt, confere o sha256 e não baixa de novo o que já confere.
test-threat-model: test-tools/threat-model

threat-model-fetch:
	@$(PYTHON) "$(ROOT)tools/threat-model/cli.py" fetch

threat-model-catalog:
	@$(PYTHON) "$(ROOT)tools/threat-model/cli.py" import

apks:
	@set -eu; \
	for f in "$(ANDROID_SDK)"; do \
		if [ ! -e "$$f" ]; then \
			echo "falta $$f (confira ANDROID_SDK)"; \
			exit 1; \
		fi; \
	done; \
	for app in $(APPS); do \
		echo "== $$app"; \
		$(PYTHON) -I "$(ROOT)$$app/build.py"; \
	done; \
	mkdir -p "$(ROOT)dist"; \
	rm -f "$(ROOT)dist/apps.apk" "$(ROOT)dist/alertas.apk"; \
	echo "APKs em $(ROOT)dist/"

deps:
	@if [ -z "$(strip $(DEPS))" ]; then \
		echo "sem dependências em $(DEPS_FILE)"; \
		exit 1; \
	fi; \
	if [ "$$(id -u)" -eq 0 ]; then \
		echo "== pacman: $(DEPS)"; \
		$(PACMAN) -S --needed --noconfirm $(DEPS); \
	else \
		echo "dependências de $(DEPS_FILE):"; \
		echo "  $(PACMAN) -S --needed $(DEPS)"; \
		echo "instale com a elevação que você usa; o make não eleva."; \
	fi

lint:
	@status=0; \
	if command -v ruff >/dev/null 2>&1; then \
		echo "== ruff"; \
		git ls-files -z -co --exclude-standard '*.py' '*.pyi' ':!tools/atchi/*' \
			| xargs -0 -r ruff check || status=1; \
	else \
		echo "skip ruff (ausente; ver deps/arch/dev.txt)"; \
	fi; \
	if command -v shellcheck >/dev/null 2>&1; then \
		echo "== shellcheck"; \
		git ls-files -z -co --exclude-standard '*.sh' '*.bash' \
			| xargs -0 -r shellcheck $(SHELLCHECK_FLAGS) || status=1; \
	else \
		echo "skip shellcheck (ausente; ver deps/arch/dev.txt)"; \
	fi; \
	if command -v mypy >/dev/null 2>&1; then \
		if [ -n "$(MYPY_TARGETS)" ]; then \
			echo "== mypy $(MYPY_TARGETS)"; \
			mypy $(MYPY_FLAGS) $(MYPY_TARGETS) || status=1; \
		else \
			echo "skip mypy (sem alvo declarado)"; \
		fi; \
	else \
		echo "skip mypy (ausente; ver deps/arch/dev.txt)"; \
	fi; \
	if [ "$$status" -ne 0 ]; then \
		echo "falhou: lint"; \
		exit 1; \
	fi

secrets:
	@status=0; \
	if command -v $(GITLEAKS) >/dev/null 2>&1; then \
		echo "== gitleaks"; \
		cd "$(ROOT)" && $(GITLEAKS) git --redact . || status=1; \
	else \
		echo "skip gitleaks (binário ausente)"; \
	fi; \
	$(MAKE) --no-print-directory -C "$(ROOT)" pii-gate || status=1; \
	if [ "$$status" -ne 0 ]; then \
		echo "falhou: secrets"; \
		exit 1; \
	fi

# pii-scan no modo gate na árvore: CPF/CNPJ válidos e artefato de sops barram; e-mail, telefone, RG,
# CEP, PIX, placa e imagem saem como aviso. O histórico fica no `make pii`/gitleaks. Sem config da
# pessoa, valem os embutidos (CI).
pii-gate:
	@echo "== pii-scan (gate)"
	@$(PYTHON) "$(ROOT)tools/desktop/redemoinho-cli/pii-scan/pii_scan.py" --no-history --summary "$(ROOT)"

# pii-scan em modo estrito (aviso também barra), com os padrões da pessoa e os embutidos.
pii:
	@echo "== pii-scan (estrito)"
	@$(PYTHON) "$(ROOT)tools/desktop/redemoinho-cli/pii-scan/pii_scan.py" --strict "$(ROOT)"

# Liga os hooks versionados (F01) neste clone. O despachante global do git encadeia em
# `.git/hooks/<hook>`, entao os links para `.githooks/*` bastam.
hooks:
	@hooks="$$(git -C "$(ROOT)" rev-parse --path-format=absolute --git-common-dir)/hooks"; \
	mkdir -p "$$hooks" \
	&& ln -sf "$(ROOT).githooks/pre-commit" "$$hooks/pre-commit" \
	&& ln -sf "$(ROOT).githooks/pre-push" "$$hooks/pre-push" \
	&& echo "pre-commit: $$hooks/pre-commit -> $(ROOT).githooks/pre-commit" \
	&& echo "pre-push:   $$hooks/pre-push -> $(ROOT).githooks/pre-push"

check:
	@status=0; \
	$(MAKE) --no-print-directory -C "$(ROOT)" secrets || status=1; \
	$(MAKE) --no-print-directory -C "$(ROOT)" test || status=1; \
	if [ "$$status" -ne 0 ]; then \
		echo "falhou: check"; \
		exit 1; \
	fi
