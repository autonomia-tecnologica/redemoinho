# Serviços

Índice dos serviços da casa. O contrato da pasta está em [`architecture.md`](../architecture.md); cada stack tem o
próprio doc em `docs/services/` com subida, credencial, backup e verificação.

| serviço | doc |
|---|---|
| `adguard` | [`adguard`](adguard.md) |
| `backup` | [`backup`](backup.md) |
| `beszel` | [`beszel`](beszel.md) |
| `caddy` | [`caddy`](caddy.md) |
| `cups` | [`cups`](cups.md) |
| `edge` | [`edge`](edge.md) |
| `languagetool` | [`languagetool`](languagetool.md) |
| `lute` | [`lute`](lute.md) |
| `netmap` | [`netmap`](netmap.md) |
| `nut` | [`nut`](nut.md) |
| `ntfy` | [`ntfy`](ntfy.md) |
| `radicale` | [`radicale`](radicale.md) |
| `syncthing` | [`syncthing`](syncthing.md) |
| `uptime-kuma` | [`uptime-kuma`](uptime-kuma.md) |
| `vaultwarden` | [`vaultwarden`](vaultwarden.md) |

Os stacks ficam por local: `services/nas/`, `services/desktop/` e `services/vps/`. O `edge` da VPS é
`services/vps/edge/`; o Beszel do NAS e o do desktop são `services/nas/beszel/` e
`services/desktop/beszel/`. Todo stack do NAS, inclusive AdGuard, backup, Caddy, CUPS, LanguageTool,
netmap, ntfy, NUT, Radicale, Syncthing, Uptime Kuma, Vaultwarden e Lute, mora em `services/nas/<stack>/`.

O `netmap` saiu do catálogo de apps e da rota `map.<dominio>` (item 475): o código fica para a tela
do Redemoinho, sem serviço de usuário.

