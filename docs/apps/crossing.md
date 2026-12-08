# crossing

Teclado e mouse compartilhados entre o desktop Linux e o MacBook, sem instalar nada na máquina
gerenciada. O MacBook vê um teclado e um mouse USB comuns.

## Arquitetura

Dois dongles ESP32-S3, um em cada máquina.

| lado | função | ligação com a máquina |
|---|---|---|
| Linux | ponte entre o daemon e o rádio | USB CDC (serial) para o daemon em `linux/` |
| Mac | HID absoluto | USB HID (teclado e mouse absoluto) |

O link entre os dois dongles é ponto a ponto, fora da rede IP: sem porta aberta, sem Wi-Fi associado,
sem depender do roteador nem da VPN corporativa. Foi escolhido por segurança.

Suposição registrada: o link é ESP-NOW com PMK e LMK (criptografia CCMP), canal fixo e peer por MAC.
Se o transporte for outro (BLE ou cabo), muda só ele; o resto do desenho fica.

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
| firmware do dongle do Mac (HID) | `firmware/` (o gate atual roda nele sem mudança) |
| firmware do dongle do Linux (serial e ESP-NOW) | `firmware/` (segunda variante, a criar) |
| daemon Linux (`evdev`, borda, serial) | `linux/` (a criar) |
| superfície: módulo da Waybar e comando do `tools/desktop/redemoinho-cli` | `linux/` (a criar) |

## Fases

1. **Gate (atual).** Provar que o macOS 26 aceita o descritor absoluto e posiciona 1:1. Roda no
   dongle do Mac, sozinho, sem rádio: `boot.py` e `code.py` são CircuitPython e funcionam no ESP32-S3.
2. **Link.** Dois dongles com ESP-NOW cifrado: o do Linux lê o serial do daemon, o do Mac emite HID.
3. **Daemon.** `linux/` captura com `evdev`, detecta a borda e escreve os quadros no serial.
4. **Plano B.** Se o gate falhar: mouse relativo com a aceleração desligada no Tahoe
   (Ajustes do Sistema → Mouse → Avançado → Aceleração de Ponteiro).

## Hardware

| item | observação |
|---|---|
| 2 ESP32-S3 | um por máquina; USB OTG nativo (DevKitC-1 N8 ou Supermini); 4 MB de flash basta |
| hub USB-C para USB-A | obrigatório no MacBook Pro 14" (só USB-C); no M2 a conexão USB-C direta falha |

## Gate

1. Gravar CircuitPython no ESP32-S3 do Mac.
2. Copiar `firmware/boot.py` e `firmware/code.py` para a raiz do `CIRCUITPY`.
3. Conectar ao Mac pelo hub e aprovar o acessório em Ajustes → Privacidade e Segurança → Acessórios.
4. `hidutil list` no Mac confirma o dispositivo.
5. O cursor deve saltar para os 9 pontos da grade, sem inércia, e clicar em cada um.

Se o cursor andar em passos pequenos ou deslizar, o descritor foi tratado como relativo: trocar a
collection para Digitizer/Pen (`0x0D/0x02`) antes de qualquer outra mudança.

## Segurança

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
