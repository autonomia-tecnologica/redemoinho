# crossing

Teclado e mouse compartilhados entre o **host** (onde eles estão ligados) e o **alvo** (a máquina
controlada), sem instalar nada no alvo, que vê um teclado e um mouse USB comuns.

## Versão atual

Mouse e teclado, com uma placa ESP32-S3 e dois cabos.

```
mouse e teclado > host > porta COM > ESP32-S3 > porta USB (HID) > alvo
```

O mouse passa ao alvo pela borda de baixo do monitor da direita, num trecho da largura física da
tela do alvo, na ponta direita. O teclado vai junto. Para voltar, suba pela borda de cima
do alvo ou aperte Ctrl+Alt+Esc. No macOS, Super vira Command e Alt vira Option.

O teclado é encaminhado por posição física, como código HID, sem traduzir caractere nem layout. O
layout escolhido no alvo precisa ser o do teclado físico; no macOS, um teclado ABNT2 usa a fonte de
entrada **Brazilian – ABNT2**, não **Brazilian**.

Em `redemoinho crossing settings` também se envia texto colado no host para o alvo: deixe o cursor
no alvo, volte ao host, cole o texto na seção **Texto** e clique em **Enviar**. Aceita qualquer texto
UTF-8 sem caracteres de controle; quebras de linha viram Enter. O envio nunca aperta Super/Menu
(tecla Iniciar) nem arquivo binário, e digita em cadência fixa de HID, sem imitar digitação humana.
O modo de digitação é escolhido ali:

- **ABNT2** (padrão): digitação direta, inclusive acentos do português;
- **US**: digitação direta, só ASCII;
- **Unicode no macOS**: ASCII direto e qualquer outro caractere pelo Unicode Hex Input do alvo
  (Option mais o código UTF-16; a fonte de entrada Unicode Hex Input precisa estar ativa no alvo);
- **Unicode no Linux**: ASCII direto e qualquer outro caractere pela sequência Ctrl+Shift+U do alvo.

O texto passa do settings ao serviço por socket local do usuário e não é salvo em disco; o serviço
precisa estar rodando e o ponteiro no host para o envio começar.

O modo do ponteiro é escolhido em `redemoinho crossing settings`:

- **absoluto**: o movimento do ponteiro no host desloca a mesma distância física na tela do alvo,
  independente do tamanho das duas telas.
- **relativo**: ao se afastar da borda de travessia, o movimento desloca a mesma porcentagem da tela
  do alvo, então atravessá-la nesse sentido exige o mesmo deslocamento relativo nos dois lados.

Ao longo da borda de travessia, os dois modos usam a distância física: com velocidade 1, o ponteiro
volta ao host no ponto para onde a mão o levou.

Telas adicionais do alvo são cadastradas em `redemoinho crossing settings` com largura, altura e
posição em milímetros relativas à tela principal, na mesma disposição organizada no alvo. A travessia
com o host continua na tela principal.

A configuração salva pela tela é aplicada pelo serviço sem reiniciar, assim que o ponteiro está no
host.

`redemoinho crossing serve` trata o input e roda como serviço de usuário (`crossing.service`),
iniciado pelo Sway. `redemoinho crossing settings` abre no navegador a gravação da placa e o arranjo
das telas, com a travessia em qualquer borda externa.

```sh
redemoinho crossing settings                 # gravar a placa e arranjar as telas
journalctl --user -u crossing.service -f     # o que o serviço está fazendo
```

A configuração fica em `~/.config/forced-harness/ext/crossing.json`, por máquina. A base de tela mora em
`redemoinho_cli/ui/web/`; o app declara a sua em `ui.json`. O binário do CircuitPython, declarado em
`deps/pins/circuitpython.txt`, é gravado à mão uma vez por placa.

Na placa, a porta **COM** é a serial (vai no host) e a porta **USB** é o dispositivo (vai no alvo, ou no
host para gravar o firmware).

## Evolução prevista

Duas placas, com ESP-NOW cifrado entre elas, para tirar o cabo até o alvo do caminho do desktop.

O host suportado é Linux com Sway. O alvo é qualquer máquina que aceite HID; o caso validado é um
MacBook.

## Motivo do desenho

- HID virtual por software exige entitlement restrito no macOS 26 (`IOHIDUserDevice`); não é opção.
- Instalar agente na máquina corporativa é bloqueado por política e por MDM.
- Um gadget USB HID é apenas um teclado para o alvo: não há software, driver nem permissão.
- Mouse absoluto (X/Y em 0..32767) elimina a aceleração de ponteiro do macOS: a posição é comandada,
  não estimada a partir de deltas relativos.
- Sem rede IP não há serviço escutando: o rádio entrega só ao MAC pareado e com chave.

## Partes

| parte | caminho |
|---|---|
| firmware da placa (HID e leitura serial) | `tools/desktop/redemoinho-cli/crossing/firmware/` |
| borda, teclado, serial, configuração e gravação | `tools/desktop/redemoinho-cli/crossing/redemoinho_crossing/` |
| declaração da tela e textos | `tools/desktop/redemoinho-cli/crossing/ui.json` e `i18n/` |

## Hardware

Requisito mínimo, uma placa que tenha:

1. USB nativo como dispositivo (OTG) com suporte a `usb_hid` no CircuitPython: é o que o alvo vê.
2. Um canal serial até o host, a 115200: uma porta COM embutida (ponte USB-serial) ou um adaptador
   USB-serial nos pinos TX, RX e GND.

Duas portas na placa dispensam o adaptador, e nada além disso é exigido. ESP32-S2 e S3, RP2040, RP2350
e nRF52840 têm USB de dispositivo; ESP32 clássico e ESP32-C3 não servem. Só a ESP32-S3-DevKitC-1 foi
testada. Em outra placa, podem mudar os pinos (`board.TX` e `board.RX` em `crossing/firmware/code.py`), a busca
da porta COM (`link.py`, ou `--port`) e o binário do CircuitPython (`deps/pins/circuitpython.txt`).

A evolução sem fio (duas placas com ESP-NOW) exige ESP32 nas duas pontas. No MacBook Pro de 14" a
placa é ligada por hub USB-C para USB-A.

## Segurança

O risco da versão com cabo está no `SECURITY.md`. Para a versão sem fio:

- ESP-NOW usa PMK (16 bytes, comum aos dois) e LMK (16 bytes, por peer), com CCMP. Sem as duas, o
  link é claro e qualquer ESP32 por perto injeta tecla.
- CircuitPython expõe `espnow.set_pmk()` e `espnow.Peer(..., lmk=..., encrypted=True)`: dá para
  cifrar o link sem sair do CircuitPython.
- PMK e LMK são chave: ficam no `settings.toml` do cartão ou no `instance/`, nunca no repo.
- Peer por MAC: só o dongle pareado é aceito.
- Canal fixo nos dois dongles; se um deles associar a um AP, o canal segue o AP e o link cai.
- Sem porta, sem IP, sem mDNS: não há nada para varrer na rede.

## Limites conhecidos

- As frações mapeiam para a união de todas as telas; sem monitor externo, 0 e 32767 são os cantos.
- ESP-NOW e USB 3.0 dividem 2,4 GHz: porta USB 3.0 do hub irradia ruído; prefira USB 2.0 ou afaste.
- Hub com fonte própria mantém o dongle ligado durante o sleep do Mac; bus-powered reinicia.
- A aprovação de acessório é por dispositivo; máquina bloqueada não aprova.
