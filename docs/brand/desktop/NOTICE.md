# Aviso de marcas e licenças

Este repositório é FOSS. O que é original da Redemoinho (o símbolo, o sistema de design, os
ícones próprios, os geradores e os textos) fica sob a licença que o repo adotar, ainda em aberto,
bloqueio do .

Os logos de terceiros **não são relicenciados por este repo**. Cada um continua sob a licença e a
marca do seu dono. O tema de ícones lê o SVG oficial que o pacote instalou no sistema e o
normaliza (placa navy, tamanho e posição); ele não redesenha, não recolore e não guarda o SVG de
terceiro no git. O `brand/dist/` é gerado localmente; se um dia virar release público, os avisos e
as licenças de cada logo têm de viajar junto.

## Logos no manifesto

A fonte é `brand/desktop/icons.json`. Esta tabela resume; licença e origem de cada app estão no
manifesto.

| app | licença declarada | origem |
|---|---|---|
| Firefox | MPL-2.0 | mozilla.org |
| Ghostty | MIT | ghostty.org |
| mpv | GPL-2.0-or-later | mpv.io |
| VLC | GPL-2.0-or-later | videolan.org |
| GIMP | GPL-3.0-or-later | gimp.org |
| Inkscape | GPL-3.0-or-later | inkscape.org |
| KeePassXC | GPL-2.0-or-later | keepassxc.org |
| LibreOffice | MPL-2.0 | libreoffice.org |
| Chromium | BSD-3-Clause | chromium.org |
| Dolphin | GPL-2.0-or-later | apps.kde.org |
| Konsole | GPL-2.0-or-later | apps.kde.org |
| Kate | GPL-2.0-or-later | apps.kde.org |
| Gwenview | GPL-2.0-or-later | apps.kde.org |
| Spectacle | GPL-2.0-or-later | apps.kde.org |
| Rofi | MIT | github.com/davatorium/rofi |
| Torrent-client | GPL-2.0-or-later | torrent-client.example |
| Books | GPL-3.0-or-later | books-ebook.com |

As marcas citadas pertencem aos seus donos. O uso aqui é nominativo (identificar o app cujo logo
oficial está sendo exibido), não endosso.

## Logos dos serviços

A fonte é `brand/services/` (`own/` é nosso; `upstream/` guarda o logo oficial verbatim) e a lista
completa com o sha256 é `services.items` em `brand/manifest.json`. O logo oficial não é recolocado
nem redesenhado: a composição só acrescenta a placa navy e centraliza o desenho na caixa de 72.
Cada arquivo continua sob a licença e a marca do dono; a licença abaixo é a do arquivo de origem.

| serviço | tipo | licença | origem |
|---|---|---|---|
| AdGuard Home | oficial | GPL-3.0-only | `AdguardTeam/AdGuardHome`, `client_v2/public/assets/favicon.svg` |
| Subtitles | pendente | GPL-3.0-only | `morpheus65535/subtitles` (só logo PNG; raster não é fonte) |
| Books | oficial | GPL-3.0-only | `kovidgoyal/books`, `imgsrc/books.svg` |
| Photos | oficial | AGPL-3.0-only | `photos-app/photos`, `design/photos-logo.svg` |
| Streaming | oficial | CC-BY-SA-4.0 | `streaming/streaming-ux`, `branding/SVG/icon-transparent.svg` |
| LanguageTool | pendente | LGPL-2.1-or-later | `languagetool-org/languagetool` (sem logo SVG) |
| Métricas (Beszel) | oficial | MIT | `henrygd/beszel`, `internal/site/public/static/icon.svg` |
| ntfy | oficial | Apache-2.0 | `binwiederhier/ntfy`, `web/src/img/ntfy.svg` |
| Indexer | oficial | GPL-3.0-only | `Indexer/Indexer`, `Logo/Indexer.svg` |
| Movie-manager | oficial | GPL-3.0-only | `Movie-manager/Movie-manager`, `Logo/Movie-manager.svg` |
| Radicale | oficial | GPL-3.0-only | `Kozea/Radicale`, `radicale/web/internal_data/css/logo.svg` |
| Series-manager | oficial | GPL-3.0-only | `Series-manager/Series-manager`, `Logo/Series-manager.svg` |
| Syncthing | oficial | MPL-2.0 | `syncthing/syncthing`, `assets/logo-only.svg` |
| Torrent-client | oficial | GPL-2.0-only ou GPL-3.0-only | `torrent-client/torrent-client`, `icons/hicolor_apps_scalable_torrent-client.svg` |
| Uptime Kuma | oficial | MIT | `louislam/uptime-kuma`, `public/icon.svg` |
| Vaultwarden | oficial | AGPL-3.0-only | `dani-garcia/vaultwarden`, `resources/vaultwarden-icon.svg` |
| Visualizador | próprio | repo | `brand/services/own/visualizer.svg` |

O Streaming é CC-BY-SA-4.0: a placa navy composta a partir do `icon-transparent.svg` é obra derivada
e a cópia servida pelo portal carrega a mesma licença. Subtitles e LanguageTool ficam `pendente`: sem
logo oficial vetorial não entram em `upstream/` e seguem com o placeholder próprio.

Este arquivo não é aconselhamento jurídico. Antes de publicar um release com os ícones de
terceiros, confira a licença de cada um e mantenha o aviso.
