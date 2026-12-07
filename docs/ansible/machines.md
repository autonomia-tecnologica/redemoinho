# Máquinas

Índice das máquinas do Redemoinho. O contrato do Ansible está em [`architecture.md`](../architecture.md); o detalhe de
cada máquina fica no doc dela em `docs/ansible/`.

| host | papel | doc |
|---|---|---|
| `desktop` | desktop principal (Sway sobre Arch) | [`desktop`](desktop.md) |
| `nas` | servidor local, dados e backup | [`nas`](nas.md) |
| `vps` | VPS pública (`gateway`) | [`vps`](vps.md) |

O `vps` se divide em [`host/`](vps/host.md), [`host/apps/`](vps/host/apps.md),
[`host/panel/`](vps/host/panel.md) e [`scripts/`](vps/scripts.md).

O deploy dos hosts usa um schema comum e plano JSON; o contrato está em [`deploy.md`](deploy.md).
