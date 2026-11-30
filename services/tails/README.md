# tails

Tails numa VM do QEMU no desktop, com `tails` (usuário) e `tails-net` (helper root). A rede da VM sai
pelo Surfshark por um túnel WireGuard próprio, dentro de um netns só dele. Sem disco: o ISO roda como
CD, nada persiste.

## Como funciona

- `tails` (sem root): baixa o ISO estável do Tails (`latest.json`), confere a assinatura OpenPGP contra
  a chave fixada em `tails-signing-key.asc` (fingerprint `A490D0F4D311A4153E2BB7CADBB802B258ACD84F`) e o
  sha256 do `latest.json`. Cache em `~/.cache/tails/`. Escolhe o servidor Surfshark do país
  (`TAILS_COUNTRY`, padrão `br`) pela API pública, lê a chave do cofre (sops) e passa a chave por stdin
  ao `tails-net` via `pkexec`. Abre o `remote-viewer` no socket SPICE.
- `tails-net` (root, pkexec): cria o netns `tails`, cria `wg-tails` no netns raiz e move para o netns (o
  socket UDP fica fora, a interface dentro). Dentro do netns só há `lo` e `wg-tails`; rota padrão só pelo
  wg; `/etc/netns/tails/resolv.conf` com o DNS. Espera o handshake, depois sobe o QEMU no netns como o
  usuário (`setpriv`), com KVM, `-netdev user` e SPICE por socket unix. Ao sair (VM desligada, Ctrl-C ou
  erro), derruba a VM, o netns e a interface (trap).
- Kill switch: túnel caído = `wg-tails` sem rota = VM sem rede. Não há outra interface no netns.
- O Tor do Tails continua: você → Surfshark → Tor. Fora do Tor, use o Unsafe Browser (tela de boas-vindas).

## Instalação (uma vez, com root — Fulano Exemplo)

Precisa do SVM ligado na BIOS; confira com `ls -l /dev/kvm`.

Pacotes (`wireguard-tools` para o `wg`, `virt-viewer` para o `remote-viewer`):

    pkexec pacman -S --needed wireguard-tools virt-viewer

Helper e biblioteca, copiados para o sistema (root-owned). Se mudar o `tails-net` ou o `tails_lib.py`,
rode de novo:

    cd ~/Codes/redemoinho/services/tails
    sudo install -d /usr/local/lib/tails
    sudo install -m 644 tails_lib.py /usr/local/lib/tails/tails_lib.py
    sudo install -m 755 tails-net /usr/local/bin/tails-net

Lançador do usuário (sem root), no PATH:

    ln -s ~/Codes/redemoinho/services/tails/tails ~/.local/bin/tails

## Uso

    tails

Um prompt de senha do pkexec por boot da VM. Feche a VM pelo Tails (desligar). `tails-net down` derruba
um netns que ficou para trás.

## Testes

Sem root:

    python3 -I services/tails/tests/test_tails_lib.py
    shellcheck -x services/tails/tails services/tails/tails-net

Os testes cobrem o parse da API do Surfshark (fixture), os metadados do Tails, a linha do QEMU e a recusa
de assinatura errada (gpg real, chave descartável).

## Validação com root (Fulano Exemplo)

Com a VM ligada pelo `tails` (ou só o helper, para testar o túnel):

    sudo ip netns exec tails ip -br a
    sudo ip netns exec tails curl -s https://ipinfo.io/ip
    sudo ip -n tails link set wg-tails down

O primeiro deve listar só `lo` e `wg-tails`. O segundo dá o IP do Surfshark. Com `wg-tails` derrubado,
o curl falha. Suba de novo com `sudo ip -n tails link set wg-tails up` (ou feche a VM e rode `tails` outra vez).

Dentro do Tails: o Unsafe Browser mostra o IP do Surfshark, e o Tor Browser abre um `.onion`.

## Decisões por padrão (sessão)

- Netns + `wg` em vez de vpn-client local: o kill switch é o próprio desenho.
- Servidor: genérico de menor carga no país (`TAILS_COUNTRY`, padrão `br`), pela API pública.
- Endereço: `surfshark_wireguard_addresses` do cofre (o item diz que é o mesmo de `10.14.0.2/16`).
- DNS: `162.252.172.57` (`TAILS_DNS`). Conferir com o `.conf` que o Surfshark gerou.
- Um prompt de senha do pkexec por boot (regra de polkit sem senha fica para depois).
- Só ISO, sem disco persistente.
- A chave vai por stdin ao helper; nunca em argv, arquivo ou tela.
