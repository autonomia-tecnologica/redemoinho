# teach-helper

Ferramenta de aula ao vivo do Autonomia Tecnológica. Uma definição fechada de
formas de lecionar, com atalhos globais, OBS, câmera, desenho com Wacom e um
motor de mídias (slides).

## Palavra-chave

Quando a pessoa disser **“quero usar a teach-helper”** e passar definições de
animação, vídeo ou foto, é esta ferramenta. As mídias entram no pool
(`~/Videos/teach-helper/pool/`), a lesson aponta os assets e stages, e a
seleção é o motor de mídias (veja abaixo): `Ctrl+3` abre no último slide, as
setas trocam. As animações são páginas web, não arquivos de vídeo; cada lesson declara as suas na
própria pasta.

A estética é uma só: dark mode com os tons do Autonomia, cor chapada, luz
chapada e mais contraste. A caneta começa roxa. As animações usam a logo e as
cores da marca sempre que couber. Vinheta e animação são HTML/canvas servidos pelo próprio
teach-helper; nada é renderizado em vídeo. Capas e interlúdios não existem ao
vivo: vivem na edição.

## O que já está instalado

- Coleção OBS `redemoinho teach`, perfil `redemoinho teach`, 1080p60 (pedimos 60 fps à placa de captura; o que ela entregar em 1080p vale, e o OBS repete quadros se vier menos).
- `Ctrl+1..6` globais pelo Sway, sem precisar focar o OBS.
- Lousa em `http://127.0.0.1` local, aberta em kiosk na tela de trabalho.
- OBS na tela de resultado, em fullscreen, mostrando o programa.
- OBS WebSocket local em `127.0.0.1:4455`; a senha fica no config do OBS.
- Saída em `~/Videos/Autonomia Tecnológica/<lesson>/`: `recordings/` recebe as tomadas do OBS e
  `renders/` os acabamentos, uma pasta por lesson.

## Antes de gravar

1. Coloque as mídias do motor de mídias em `~/Videos/teach-helper/pool/`.
   Vale `.mp4`, `.webm`, `.mov`, `.m4v`, `.png`, `.jpg`, `.jpeg`, `.webp`,
   `.gif` e `.svg`. A ordem é alfabética.
2. Rode `redemoinho teach doctor` e confira câmera, OBS WebSocket e atalhos. Com o OBS aberto,
   o `doctor` também pergunta à fonte da câmera se ela está entregando quadros: dispositivo em
   `/dev/video*` que não entrega nada é o caso de HDMI desligado ou USB travada, não de OBS
   fechado.
3. No OBS, escolha o Fifine em `Configurações > Áudio > Mic/Aux`.
   O `Desktop Audio` já vem mutado e fora de todas as trilhas: a aula grava só o microfone.
   Se a captura HDMI estiver conectada, escolha o dispositivo em
   `Câmera (HDMI)`. Sem captura, `Ctrl+1` mostra o aviso de câmera.
4. Imprima o roteiro:

```sh
redemoinho teach script open Aleatoriedade
```

Quando a pessoa pedir edição de uma aula, a sessão já entrega o projeto do Kdenlive e solta o whisper
(`subtitles.py transcribe`) em paralelo, sem esperar pedido nem fim do projeto: a transcrição é sempre
necessária. O comando pronto é `redemoinho teach edit <lesson>` (seção "Pedido de edição").

Sem caminho, `redemoinho teach script open` usa o roteiro mais recente e abre o PDF no navegador padrão.
O PDF é A4, sans serif, até 2 páginas. 

## Visual do terminal e o `redemoinho teach`

A saída usa as cores e o banner da CLI `redemoinho` (`th_ui.py` importa `redemoinho_cli.base.colors`
e `app.banner`; não há paleta copiada). Sem a CLI por perto, ou com `NO_COLOR`, em pipe ou sem UTF-8,
tudo sai em texto puro. Em pipe, `status`, `scene` e `record` imprimem JSON e `list` imprime
`pasta<TAB>título`, para scripts e para o autocomplete. O banner aparece só na ajuda (`redemoinho teach`, `--help`, `-h`), como no `redemoinho`.
Os textos vivem em `i18n/pt-BR.json`.

`redemoinho-extension.json` declara a ferramenta como extensão `exec` da CLI (`redemoinho teach`),
então a mudança de repositório é mover a pasta e apontá-la no `commands.json`.

## Monitores e janelas

O `start` põe a lousa em tela cheia no monitor de trabalho (`window.work_output`, DP-2). No monitor do
resultado (`window.result_output`, DP-1), o OBS fica à esquerda e, **se a lesson tem `texto.md`**, o
artigo abre à direita, lado a lado. Sem artigo, o OBS ocupa a tela toda. `window.article: false` no
`config.json` desliga o artigo. A câmera não aparece na lousa: ela é uma fonte do OBS, e o dispositivo de
vídeo não pode ser aberto por dois programas ao mesmo tempo.

## Conferir o áudio de uma gravação

```sh
ffmpeg -i "arquivo.mp4" -map 0:a -af volumedetect -f null - 2>&1 | grep -E "mean_volume|max_volume"
```

`-91 dB` é silêncio digital: o OBS não recebeu o microfone. Fala normal fica perto de -25 dB de média.

## Criar uma lesson

```sh
redemoinho teach new "Introdução"
redemoinho teach start Introdução
```

Uma lesson é só uma pasta em `scripts/` com um `lesson.json`: o título e uma descrição que nasce
vazia. A CLI não gera texto; a descrição pode ser preenchida depois (`-d` na criação, ou pela sessão
de IA a partir do que foi dito no vídeo), e nada depende dela. **Roteiro e artigo são opcionais**:
para um vídeo livre, como uma introdução, nada mais é preciso, e as gravações já têm pasta própria.
Se o vídeo pedir pontos para lembrar, `redemoinho teach script new introducao` acrescenta o
`script.md` depois.

## Começar

```sh
redemoinho teach start Aleatoriedade   # ou uma lesson pelo título ou pela pasta
```

`redemoinho teach list` lista as lessons existentes (pasta e título). Em zsh, bash e fish,
`redemoinho teach start <Tab>` completa com elas: o manifesto declara `"complete": {"start": "list"}`
e o completion da CLI (`redemoinho completion install`) roda o `list` em pipe; a extensão não tem
completion própria.

O `start` mostra a lesson e a pasta onde as gravações vão cair. A lesson vem das pastas de
`scripts/`: um nome que não existe é recusado (com a lista das que existem), então um erro de
digitação nunca cria uma pasta nova. A cada `Ctrl+Enter` que começa uma gravação, o OBS é apontado
de novo para `recordings/` da lesson.

Isso sobe o servidor local, abre o OBS na tela de resultado e a lousa na tela
de trabalho, e deixa o OBS na câmera. O terminal pode continuar aberto; a lousa
só vem para a frente quando você entra no desenho ou na mídia.

Se preferir, abra pelo menu do desktop: **Teach Helper**.

## Atalhos

| tecla | ação |
|---|---|
| `Ctrl+Enter` | começa/para a gravação |
| `Ctrl+Shift+Enter` | pausa/retoma a gravação |
| `Ctrl+1` | câmera em tela cheia |
| `Ctrl+2` | desenho, com a câmera média no canto inferior direito |
| `Ctrl+3` | motor de mídias: slides, sem câmera; abre no último slide usado |
| `Ctrl+4` | vinheta, sozinha, com o morse; ao fim volta sozinha para a câmera |
| `Ctrl+5` | desktop: a tela inteira do monitor da lousa, sem câmera |
| `Ctrl+6` | pausa escura |

## Logs e recuperação

Quando algo trava, o primeiro lugar é `~/.cache/teach-helper/server.log`: cada transição vira
uma linha com data, hora, cena de origem e destino, tempos e `FALLBACK` quando algo não
respondeu. `obs.log` guarda a câmera e a captura de tela (procure `select timed out`), `board.log`
é o Chromium da lousa e `article.log` é o artigo.

O board não pode congelar a aula. Toda pintura tem prazo e a fila guarda só o estado mais novo.
Se o board não confirma a versão em 700 ms, o servidor manda a página recarregar; se ela não
volta em 2 s, a curtain abre na câmera cheia (cena segura, sem lousa) e a linha do log marca
`board offline`. A próxima tecla tenta o board de novo. Apertar a mesma tecla quando o board
ficou para trás também força a recuperação. Veja `docs/tools/teach/script/transitions.md`.

## Desktop

`Ctrl+5` grava o desktop: a captura de tela em quadro cheio, sem câmera, sem tinta e sem *color key*,
com a mesma transição de curtain das outras cenas. O monitor gravado é sempre o da lousa (DP-2): o
OBS o recebe do portal (`output_name` em `~/.config/xdg-desktop-portal-wlr/config`). Como a lousa fica
em tela cheia nele, ao entrar ela vai para o workspace `teach-board` e aparece o que estiver no
workspace visível do DP-2; abra ali o que for mostrar. Qualquer outra cena (menos a pausa, que não
mexe nas janelas) traz a lousa de volta. O ponteiro do mouse não aparece na gravação.

## Motor de mídias

`Ctrl+3` é o motor de mídias: uma fila de **slides**, cada um de um tipo.

| tipo | o que é |
|---|---|
| `image` | arquivo do pool: png, jpg, webp, gif, svg |
| `video` | arquivo do pool: mp4, webm, mov, m4v |
| `anim` | animação web (palco 3D) declarada na lesson (`anim:<id>`) |

A ordem é fixa: animações primeiro, depois o pool em ordem alfabética. Quem dirige
é você, à mão: `→`/`↓` avança, `←`/`↑` volta. Não há transição automática entre
slides. A caneta funciona por cima de qualquer slide. `Ctrl+3` de novo volta ao
último slide, não ao começo. O código está em `th_media.py` (tipos, ordem, URLs).

A vinheta não é um slide: vive na curtain e tem tecla própria (`Ctrl+4`). Ela
vai direto para a câmera sozinha, com o morse (`assets/morse.m4a`), e só ela. Se
a vinheta ficar na edição em vez de ao vivo, é só não usar o `Ctrl+4`.

Toda animação pertence à lesson e mora na instância; o repositório tem só o motor do palco 3D.
O `lesson.json` declara o stage (`id`, `preset` e `label`) e lista `anim:<id>` em `assets`, e o
arquivo do preset fica em `anim/presets/<preset>.js` dentro da pasta da lesson. O servidor serve
esses arquivos sob `/anim/` a partir da lesson ativa.

O palco 3D é dirigível. Com a animação na tela:

| gesto | ação |
|---|---|
| `Ctrl` + arrastar | orbita a câmera em volta do alvo |
| `Shift` + arrastar | move a câmera em linha reta |
| `Espaço` | pausa/retoma a animação |
| `Ctrl+0` | devolve a câmera ao movimento automático |

Os gestos não desenham. Caneta sem modificador continua desenhando por cima.
Tecla sozinha continua sendo caneta; nada de atalho de câmera sem modificador.

O desenho é uma camada independente, mas toda transição (cena, vinheta, mídia,
modo) limpa a tinta. A pausa não é transição, e `Z` logo após a limpeza
recupera o desenho. A barra de ferramentas só aparece na cena de desenho,
`Ctrl+2`; nas outras cenas a caneta continua funcionando, mas o menu fica
escondido.

O OBS tem uma única cena `Program` (lousa, câmera, tinta com *color key* preto e
a curtain web por cima). É a camada de tinta que faz o desenho aparecer sobre a
câmera sem o fundo da lousa. As trocas passam pela curtain (fecha, troca por
baixo, abre); veja `teach/script/transitions.md`. O menu
continua só no desenho; a tinta vale em qualquer cena.

Interlúdios (os títulos entre os blocos) não são tocados ao vivo: entram na
edição. Os títulos ficam em `lesson.json` (`interludes`), só como dado.

## Na lousa

| tecla | ação |
|---|---|
| `C` | limpa (dá para desfazer) |
| `Z` ou `Ctrl+Z` | desfaz o traço ou o último limpar |
| `[` `]` | espessura |
| `1` a `6` | cor |
| `P` | alterna fino, médio, grosso e marca-texto |
| `E` | borracha |
| `Tab` | mostra/esconde a barra |
| `H` | ajuda |
| `Espaço` | play/pause do vídeo ou da animação 3D |

A barra de ferramentas some sozinha. Passe o mouse perto do rodapé ou aperte
`Tab` para chamar.

## No fim

`Ctrl+Enter` para a gravação. O arquivo fica em `~/Videos/Autonomia Tecnológica/<lesson>/recordings/`,
com a data e a hora no nome (`AAAA-MM-DD HH-MM-SS.mp4`), um por gravação.
`Ctrl+Shift+Enter` pausa a gravação, não a aula; use quando precisar resolver
algo sem gravar.

Para fechar a lousa, o artigo e o OBS que a ferramenta abriu:

```sh
redemoinho teach stop
```

## Roteiro

O harness completo está em `teach/script/harness.md`. O roteiro é um markdown curto que sai em PDF A4
bonito, em sans serif (até 2 páginas). Só bloco (`x`) e tópico (`x.x`) levam número. Cada bullet é
uma frase técnica, com uma frase `ELI5:` opcional logo abaixo (só em aula complexa); datas e pessoas entram na frase técnica. Mídias aparecem só
numa caixa `> Mídias:` no fim do tópico, para lembrar que existem, sem dizer quando mostrar. O
artigo da aula é o `texto.md`, em prosa.

```md
# 1. Bloco
## 1.1. Tópico
- Frase técnica curta (Bayer e Diaconis, 1992).
  ELI5: A mesma ideia para uma criança.
> Mídias: anim:exemplo (nota)
> Lembrar: o que não coube na frase
```

Comandos:

```sh
redemoinho teach script print --article scripts/minha-aula/script.md   # artigo em PDF
redemoinho teach script new minha-aula
redemoinho teach script check scripts/minha-aula/script.md
redemoinho teach script print scripts/minha-aula/script.md
redemoinho teach script open scripts/minha-aula/script.md
```

O `check` recusa bullet aninhado, prosa solta, numeração fora de ordem,
mídia desconhecida e caixa no meio dos bullets. O `open` gera o PDF e abre no navegador padrão (não no dono do PDF).

## Editar a gravação

Tudo se refere pela lesson, pela pasta (`introducao`) ou pelo título (`Introdução`), nunca pelo
arquivo; a pasta é o slug do título que você escreveu (`Aleatoriedade` vira `aleatoriedade`).

```sh
redemoinho teach polish Introdução --start 9 --preview   # pequeno e rápido, com o áudio final
redemoinho teach polish Introdução --start 9             # final, 1080p60
redemoinho teach polish Introdução --project            # só o projeto do Kdenlive, com os cortes
redemoinho teach script open Introdução                  # o roteiro, em PDF
```

### Pedido de edição (`edit`)

Quando a pessoa pedir edição de uma aula, o fluxo é sempre o mesmo: o projeto do Kdenlive sai na
hora (`<output_dir>/<lesson>/edicao/<lesson>-previa.kdenlive`, com as pausas encurtadas e a vinheta) e o
whisper (`subtitles.py transcribe`) roda primeiro no mesmo comando (o corte usa as palavras), gravando as palavras em
`~/.cache/teach-helper/subtitles/<lesson>.words.json`. A transcrição é sempre necessária: ela não
espera o pedido nem o fim do projeto, e na prévia ela também manda no corte.

```sh
redemoinho teach edit Segurança                         # whisper e depois o projeto do Kdenlive
redemoinho teach edit Segurança --project-only          # só o projeto, sem soltar o whisper
```

O corte da prévia é determinístico e usa a transcrição: depois de encurtar as pausas, cada trecho
que sobrou sem nenhuma palavra transcrita toca o texto e tem até 1 s é descartado (tosse, estalo,
fiapo de ruído); trecho maior que 1 s sem palavra fica, porque pode ser uma respiração longa. A regra
é a função `keep_words` em `post/polish.py`; `--words` aponta o `words.json` e `--max-silent`
muda o limite. O `--project-only` espera o whisper terminar para usar as palavras antes de cortar
(e reaproveita o `words.json` se ele já existir).

Repetições e falsos começos saem por `instance/teach/lessons/<lesson>/cortes.json`, uma lista de
`[início, fim]` em segundos da gravação original. O `edit` passa o arquivo ao `polish.py --cuts`
quando ele existe; a sessão monta a lista lendo a transcrição e o corte só entra depois que a pessoa
confirma.

No projeto, os marcadores de animação são guias em pares: `ANIM inicio` e `ANIM fim`, com o mesmo
nome/índice; marque só o que quiser, o resto da timeline fica sem animação. Um guia no `.kdenlive` é
só posição (quadro) mais comentário, sem duração própria, por isso o par. O projeto nasce com um
guia de exemplo (`ANIM inicio (exemplo: apague e marque os seus)`) para mostrar o formato.

O `polish.py --project` escreve o projeto no formato que o próprio Kdenlive grava (modelo: um arquivo
salvo pelo Kdenlive 26.08): os clips do bin (`take`, `vignette`) na `main_bin` junto com a sequência,
a trilha de vídeo no clip do bin e a de áudio numa cópia (`chainN`), os filtros desligados das
trilhas, as propriedades do documento completas (sonda do arquivo, tamanho e hash de cada clip) e os
trechos de vídeo e áudio agrupados. O teste `test_projeto_tem_a_mesma_estrutura_de_um_arquivo_salvo_pelo_kdenlive`
compara os elementos, atributos e propriedades do gerado com os desse arquivo
(`tests/.../teach/kdenlive_golden_keys.json`): se o Kdenlive mudar de versão e passar a gravar
algo novo, salve um projeto nele e refaça o arquivo. Dá para conferir só o carregamento com
`melt <projeto> -consumer null`; o aviso de clips corrigidos só aparece na janela do Kdenlive.

### Apoio visual marcado na timeline

Marcador solto (o comentário do guia) é um pedido de apoio visual naquele ponto; não é preciso marcar
início e fim: a animação começa no guia e dura o tamanho que o conteúdo pede. O fluxo, para toda aula:

1. A sessão lê os guias do `.kdenlive` último (o que a pessoa salvou) e a transcrição
   (`~/.cache/teach-helper/subtitles/<lesson>.words.json`) para saber o que está sendo dito no entorno
   do marcador e dimensionar cada cena.
2. Cada animação mora em `instance/teach/lessons/<lesson>/anim/`, no padrão descrito em "Apoio visual:
   padrão das próximas aulas".
3. O vídeo final sai do render em camadas (abaixo); os guias são só o pedido.

O `polish` pega a maior gravação de `recordings/` (`--take` escolhe outra pelo pedaço do nome) e
grava em `renders/`, com o horário na frente: `AAAA-MM-DD HH-MM-SS editado.mp4`, `... preview.mp4`
ou `... projeto.kdenlive`. A pasta ordena por nome, então o último é o mais recente. A edição sempre
coloca a vinheta de abertura (`assets/vignette-at-dark.mp4`; ao vivo não precisa do `Ctrl+4`),
estabiliza (`--no-stabilize`), encurta pausas acima de 1 s para 0,5 s sem mexer na velocidade (estalo
de boca e respiração ficam) e deixa o áudio com corte de graves, compressão leve e -14 LUFS.
`--start` corta o começo. `--project` não renderiza nada: escreve só o projeto do Kdenlive com os
trechos já cortados e a vinheta, apontando para a gravação original, sem filtro; você confere os
cortes na timeline e o vídeo final sai depois, quando você pedir. O motor é `post/polish.py`. O
render final leva uns 2 min por minuto de vídeo.

## Legendas

O `subtitles` transcreve o último `editado.mp4` da aula com o faster-whisper (modelo aberto, local em
`models/`) e monta o SRT com as convenções de legenda de filme: duas linhas de até 42 caracteres,
entre 0,8 s e 6 s por cue, no máximo 20 caracteres por segundo, corte em pontuação (nunca num
respiro), sem fragmento solto e com as linhas equilibradas. O SRT fica na pasta da
aula (`instance/teach/lessons/<lesson>/<lesson>.pt-BR.srt`); o cache das palavras fica em
`~/.cache/teach-helper/subtitles/`.

```sh
redemoinho teach subtitles Introdução
redemoinho teach subtitles Introdução --video "renders/....mp4" --out "instance/teach/lessons/introducao/introducao.pt-BR.srt"
redemoinho teach subtitles --check "instance/teach/lessons/introducao/introducao.pt-BR.srt"
```

A montagem dos cartões é determinística (`build` em `post/subtitles.py`): escolhe as quebras pelo menor
custo, na pontuação ou no começo de uma oração, sem fragmento solto, sem terminar em artigo ou
preposição, sem partir nomes, com as duas linhas equilibradas. A legenda é sempre feita do vídeo final:
a transcrição do render fica à parte da do take e é refeita quando o vídeo é mais novo que ela.

O `--check` confere qualquer SRT (tempo, sobreposição, linhas, CPS) sem modelo nenhum. A legenda sai
só em pt-BR, a língua original; a tradução é a automática do YouTube. A revisão do texto não fica na
CLI: é trabalho da sessão de IA, que lê o SRT, corrige e roda o `--check`. Modelos baixados ficam em
`models/` na raiz, fora do git; o
`whisper_model` do `config.json` aponta para `models/faster-whisper-medium` e o `whisper_python` para
o intérprete que tem o faster-whisper.

## Fluxo de um vídeo

1. `redemoinho teach start <lesson>` grava em `recordings/`.
2. `redemoinho teach polish <lesson> --project` escreve o projeto do Kdenlive em `renders/`; os cortes
   finos são feitos na timeline.
3. `redemoinho teach polish <lesson>` renderiza o `editado.mp4` em `renders/` (vinheta e áudio em
   -14 LUFS; a estabilização só entra se a câmera precisar).
4. `redemoinho teach subtitles <lesson>` transcreve o `editado.mp4` e escreve o SRT pt-BR na pasta da
   aula; a revisão do texto é da sessão de IA, fora da CLI.
5. Publique e registre a linha em `instance/teach/publications.jsonl` (aula, YouTube, vídeo, legenda,
   thumb).

O render final é um comando só (`har-211`):

```sh
redemoinho teach final <lesson> --check   # confere projeto, animações e publicacao.json
redemoinho teach final <lesson>           # vídeo, thumb, legenda e publish.md
```

`publicacao.json`, na pasta da aula, traz `titulo`, `descricao`, `tags`, `capitulos` (`[segundo, nome]`),
`thumb` (`texto`, `tempos`, `crop`) e, se houver, `rodape`; a sessão de IA o escreve antes. Os termos que o
whisper erra ficam em `assets/legenda-glossario.json`.

O vídeo fica fora da instância (`~/Videos/.../renders/`); projeto, legenda, thumb e texto de
publicação ficam na aula, em `instance/teach/lessons/<lesson>/`. O backup dos vídeos ainda não foi
decidido; o YouTube não é o arquivo.

## Estrutura

- `redemoinho-extension.json`: declaração do comando para a CLI (subcomandos, ajuda, atalhos e o
  autocomplete das lessons); a ajuda e o completion são desenhados pela CLI a partir dele.
- `teach/command.py`: entrada `teach.command:main` e os subcomandos.
- `teach/scene.py`: a tabela única de cena (câmera, tinta, lousa, curtain, janela e ack).
- `teach/server.py`: estado e OBS; `teach/web.py`: servidor HTTP local.
- `teach/board_app.py`: processo da lousa (Chromium) e o vigia que encerra a sessão quando a janela some.
- `teach/log.py`: o formato de linha com data e hora dos arquivos em `~/.cache/teach-helper/`.
- `teach/config.py`: caminhos e `config.json`; `teach/lesson.py`: `lesson.json` ativo.
- `teach/media.py`: motor de mídias (tipos de slide, ordem, URLs; animações `anim:*`).
- `teach/obs_client.py`: cliente da WebSocket do OBS.
- `teach/director.py`: transições (curtain), `teach/layout.py`: nomes da cena `Program`,
  `teach/install.py`: instala coleção e perfil (backup `.bak.<data>`) ao iniciar o OBS.
- `teach/script.py` e `teach/script_style.py`: harness e checagem da A4 numerada.
- `teach/ui.py`: linhas do terminal (ok, aviso, erro) com as cores da CLI.
- `board/`: lousa (`board.js`, `queue.js` fila de pintura, `draw.js` tinta, mídia e animações; nunca desenha a vinheta nem a pausa).
- `board/curtain.html|js|css` e `curtain-core.js`: a curtain (fonte de navegador transparente que fecha, deixa trocar tudo por baixo e abre; pausa e vinheta vivem nela, com o morse). Fases em `curtain-core.js` (puro), testes em `board/test/` (`node --test board/test/*.test.js`).
- `board/anim/`: motor do palco 3D (`stage.html`, `stage.js`, `stage3d.js`, `director.js`, `gltf.js`, `lib.js` e `engine/core/loop.js`), sem animação de lesson.
- `board/anim/vendor/`: Three.js 0.187.0 e GLTFLoader locais, sem CDN.
- Presets, cenas, GLBs e textos de animação moram na pasta `anim/` da lesson, em `instance/teach/lessons/<lesson>/`.
- `obs/`: coleção e perfil do OBS.
- `assets/`: logo, pausa, aviso de câmera e fonte.
- `script/`: contrato do roteiro.
- `sway.conf`: atalhos globais.
- `post/thumbnail.py`: thumbnail do YouTube (pós, não é da aula ao vivo).
- `vignette/`: gerador antigo da vinheta em vídeo (legado); a vinheta agora é da curtain.

## Notas

- A captura HDMI ainda não está conectada; `Ctrl+1` mostra o aviso. A câmera
  interna da Nikon não entra no OBS sem a placa.
- O OBS WebSocket é uma porta local; não a exponha na internet.
- O código é a extensão `tools/desktop/redemoinho-cli/teach/`, versionada; as lessons e as animações
  próprias delas moram na instância, em `instance/teach/lessons/<lesson>/`.
- A coleção e o perfil do OBS, o cache (`~/.cache/teach-helper`) e o pool
  (`~/Videos/teach-helper/pool`) mantêm o nome antigo `teach-helper`: são estado já instalado e só
  mudam com plano de migração.

## Apoio visual: padrão das próximas aulas

- Marcador solto no `.kdenlive` (comentário do guia) vira uma cena que começa ali; a duração sai do
  conteúdo e da transcrição, não de um par de guias. As batidas dentro da cena seguem a fala.
- O padrão das aulas novas é o **estilo plano** (sem brilho, degradê nem sombra; só as cores da marca),
  descrito com todas as decisões em `docs/tools/teach-animacao.md` (o harness de animação, válido para
  qualquer LLM). O vídeo de Segurança segue só como histórico do estilo antigo.
- Animação é canvas 2D, função pura do tempo, com profundidade quando ajudar. O motor é
  `post/anim/engine.js`; a aula só escreve `anim/canvas/scenes.js`. `post/anim/render.py <lesson>/anim`
  gera `anim/clips/<nº>-<name>.webm` (VP9 `yuva420p`, 1920x1080 30 fps, fundo transparente) e recusa
  relógio e sorteio do navegador, para a mesma cena sair sempre igual. `--stills folha.png cena:3,9`
  mostra quadros antes do render.
- Paleta da marca (`#1a1a1a`, violeta `#7c3aed`, branco), Quicksand e JetBrains Mono; cabeça da cena no
  canto superior esquerdo; entrada com mola, saída suave. `post/anim/beats.py` converte fala em timeline.
- Texto inserido (citação, fonte, correção) não é animação sobre o vídeo: é um cartão escuro no canto
  inferior esquerdo que sobe, fica e desce, com a câmera nítida. Correção de um dito se chama
  **Checagem de fatos**. Citação só entre aspas depois de conferida na fonte.
- A checagem de fatos é uma frase curta, acrescentada depois da gravação: a pessoa não refaz o vídeo por
  causa de um dito impreciso. A sessão confere os fatos citados na transcrição e propõe os cartões.
- Gesto que a pessoa não quer no vídeo, sem como cortar sem perder a fala, fica atrás de uma cena com
  fundo de interlúdio sobre o conceito dito naquele trecho.
- A lista de cenas e cartões, com o segundo da timeline de cada um, fica em `anim/edicao.json`.

### Imagem da câmera

O render final aplica um preset de cor à câmera (vem do Lumetri da pessoa), descrito em
`docs/tools/teach-imagem.md`. Sempre ligado; `--no-grade` desliga. A gravação no OBS não muda.

### Thumbnail

O padrão do canal é o painel roxo com logo e título à esquerda e a foto à direita, 1280x720. As
dependências das cenas e da thumbnail estão em `deps/arch/teach.txt`.

```sh
python3 post/thumbnail.py "Linha um|linha dois" <lesson>/thumb.png --video <gravação> --at T1,T2,T3 \
    --crop X,Y,L,A --panel left   # três opções; a pessoa escolhe o número
```

### Render final em camadas

```sh
cd instance/teach/lessons/<lesson>/anim
python3 <repo>/tools/desktop/redemoinho-cli/teach/post/render_final.py <previa>.kdenlive edicao.json \
    <saida>.mp4 --clips clips --preview   # 480p para revisar; sem --preview, 1080p60
```

De baixo para cima: o take cortado (os cortes vêm do projeto do Kdenlive, vinheta incluída); durante as
animações, o fundo de interlúdio (`assets/interlude-at-dark.png`: `#1a1a1a` com o símbolo AT cortado no canto) com a câmera
do trecho desfocada (`gblur` sigma 55 em 1080p), dessaturada e a 30%, com fade de 0,6 s; os clipes com
alfa; e o áudio com a mesma cadeia do `polish` (-14 LUFS). A câmera nunca é embutida no clipe, então não
desalinha. O render não altera o projeto do Kdenlive.
