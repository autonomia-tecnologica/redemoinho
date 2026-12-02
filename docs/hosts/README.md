# Hosts

Índice das máquinas do Redemoinho. O contrato da camada está em [`ARCH.md`](ARCH.md); o detalhe de
cada máquina fica no README da pasta dela.

| host | papel | README |
|---|---|---|
| `desktop` | desktop principal (Sway sobre Arch) | [`desktop/README.md`](desktop/README.md) |
| `nas` | servidor local, dados e backup | [`nas/README.md`](nas/README.md) |
| `vps` | VPS pública (`gateway`) | [`vps/README.md`](vps/README.md) |

O `vps` se divide em [`host/`](vps/host/README.md), [`host/apps/`](vps/host/apps/README.md),
[`host/painel/`](vps/host/painel/README.md) e [`scripts/`](vps/scripts/README.md).

O deploy dos hosts usa um schema comum e plano JSON; o contrato está em [`deploy.md`](deploy.md).
