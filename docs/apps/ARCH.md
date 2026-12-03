# ARCH.md: apps

Ficha da camada `apps/`. O contrato do repo (camadas, direção de dependência, decisões do
arquiteto) fica no [`ARCH.md`](../../ARCH.md) da raiz; esta ficha guarda o detalhe dos apps.

## Responsabilidade

- Um aplicativo por pasta, com a plataforma em subpasta (`android/`, `linux/`) e build headless.
- Estrutura fixa (freio `LayerShape`): a raiz de `apps/` só tem pastas, nunca arquivo solto; código e
  teste compartilhados entre apps moram em `apps/shared/`.
- Android: `build.py` compila, assina e confere; os APKs saem em `dist/` na raiz do repo (saída
  relativa ao repo), que o Syncthing leva ao celular. Java puro, sem AndroidX e sem Gradle.
- Linux: pacote Python com entry point próprio, rodando como serviço de usuário; a superfície é a
  Waybar mais o comando do `tools/redemoinho-cli`, sem janela própria.
- Ícone do app derivado da marca: `apps/shared/brand_icon.py` rasteriza o SVG-fonte de `brand/` (não `dist/`).
- O `painel/` é o app único da suíte: Início e Alertas são nativos e Apps e
  OpenCode são WebView dos fronts de `hosts/`; ele substitui o `apps.apk` e o `alertas.apk`. O
  enrollment é feito no desktop por `tools/painel-enroll/` (CA local com chave cifrada por
  passphrase) e o app recebe só o certificado emitido, nunca a chave da CA. A chave do aparelho e a
  do gate biométrico nascem no AndroidKeyStore e não saem dele; o estado do enrollment fica selado
  no aparelho.
- `apps/` e `alertas/` ficam fora do build e do `dist/` até o deploy do painel; o código fica na
  pasta como referência.

## Proibido

- Instalar no aparelho (o build gera o APK; a instalação é da pessoa).
- Guardar dado do usuário no repo; dado fica no aparelho.
- Abrir serviço externo fora do contrato do app (ver Integração externa).
- Importar `dotfiles/` ou `tools/`; o front que o app abre é de `hosts/`, consumido por URL.

## Donos de efeito

| efeito | como se pede |
|---|---|
| build de app | `apps/<nome>/build.py` (Android) ou o entry point de `apps/<nome>/linux/`, rodado na pasta do app |
| tema Android | `brand/theme/make_theme.py` gera `brand/dist/android/` (`Luna.java` + `values/colors.xml`, só o escuro); os `build.py` copiam via `apps/shared/android_theme.py` |
| ícone de app | `apps/shared/brand_icon.py`, lendo o SVG de `brand/` (nunca `dist/`) |
| texto ao usuário | `apps/<nome>/android/res/values/strings.xml` no Android e `docs/apps/apps.md` no Linux; não nasce na lógica |
| escrita de arquivo | `build.py` do app, só em `dist/` (ou saída declarada) |
| config do app | `apps/<nome>/config.json`, escrito pela pessoa e lido pelo build e pelo app |
| persistência | nenhuma no repo; segredo do aparelho fica em `~/.config/<app>/` |

## Integração externa

Cada app declara o próprio endpoint no `config.json`; não há servidor nem API própria.

| app | serviço externo | ponto único |
|---|---|---|
| `painel/` | API do painel na VPS, portal de apps e OpenCode | certificado do aparelho emitido por `tools/painel-enroll/` (mTLS); abas Apps e OpenCode abrem os fronts de `hosts/` numa WebView, com o login do Authelia na mesma sessão de cookie |
| `crossing/` | nenhum: dois ESP32-S3 ligados direto, fora da rede IP | nenhum endpoint; o link entre os dois é ponto a ponto (ver [`crossing.md`](crossing.md)) |

## Caminhos-chave

| caminho | o que é |
|---|---|
| `apps/<nome>/build.py` | compila, assina e confere o APK (Android) |
| `apps/<nome>/config.json` | parâmetros do build e endpoint do app |
| `apps/<nome>/android/` | manifest, Java e recursos; o deep link é `redemoinho://<slug>` |
| `apps/<nome>/linux/` | app Linux: daemon, cliente do dispositivo e superfície de linha de comando |
| `apps/<nome>/firmware/` | firmware do dispositivo que o app controla (CircuitPython, MicroPython) |
| `apps/shared/` | código e testes compartilhados entre apps; a única pasta de `apps/` que não é um app |
| `apps/shared/brand_icon.py` | ícone a partir do SVG da marca |
| `apps/shared/android_theme.py` | copia o artefato Android gerado para o build |
| `apps/shared/app_config.py` | carregador da config dos builds |
| `apps/shared/tests/` | suíte da camada (intents, ícone, tema e o painel: manifesto, CSR, envelope e mTLS) |
| `docs/apps/apps.md` | índice dos apps e o contrato dos intents |
