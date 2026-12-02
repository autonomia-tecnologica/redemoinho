# Hosts

Índice das máquinas do Redemoinho. O contrato da camada está em [`ARCH.md`](ARCH.md); o detalhe de
cada máquina fica no README da pasta dela.

| host | papel | README |
|---|---|---|
| `desktop` | desktop principal (Sway sobre Arch) | [`desktop/README.md`](desktop.md) |
| `nas` | servidor local, dados e backup | [`nas/README.md`](nas.md) |
| `vps` | VPS pública (`gateway`) | [`vps/README.md`](vps.md) |

O `vps` se divide em [`host/`](vps/host.md), [`host/apps/`](vps/host/apps.md),
[`host/painel/`](vps/host/painel.md) e [`scripts/`](vps/scripts.md).

O deploy dos hosts usa um schema comum e plano JSON; o contrato está em [`deploy.md`](deploy.md).
