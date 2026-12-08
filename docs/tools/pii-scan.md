# pii-scan

Varre um ou mais repos git atrás de dado pessoal e relata `arquivo:linha` por categoria. Nunca imprime
o valor achado: a saída traz só o lugar (caminho e linha, ou commit), a categoria e o tipo.

| varredura | como | o que pega |
|---|---|---|
| árvore | `git grep` nos arquivos rastreados | texto atual de qualquer arquivo |
| histórico | `git log -p --all` | linha acrescentada em qualquer commit, mesmo já removida |
| metadados | `git log --all` | mensagem de commit e nome/e-mail de autor e committer |
| imagem | nome de arquivo | jpg, png, gif, webp: a regex não lê imagem, então o caminho é sinalizado para revisão manual (aviso; `--strict` barra) |

O histórico entra por padrão; `--no-history` tira só o histórico e as mensagens. Os merges entram:
o `-m` faz o diff sair contra cada pai, então um conteúdo que só aparece na resolução de um merge
também é achado. Sem arquivo de config, os detectores embutidos continuam valendo (é o caso da CI e
de um clone novo).

## Os padrões ficam fora do código

O código não carrega nenhum valor real. Os padrões vêm de um JSON fora do git, na ordem:

1. `--config CAMINHO`;
2. a variável `PII_SCAN_CONFIG`;
3. `~/.config/pii-scan/patterns.json` (o mesmo padrão do `bitwarden-helper`).

Cada categoria é uma lista de entradas: texto (casamento literal, sem diferenciar maiúscula) ou
`{"regex": "..."}`. A regex deve valer em ERE (o `git grep -E`) e em Python: use `[0-9]`, não `\d`.
O modelo com valores fictícios é [`config.example.json`](../../tools/desktop/redemoinho-cli/pii-scan/config.example.json); copie para o caminho
acima e troque pelos seus valores. Não use o modelo como config real: os exemplos (domínio de teste,
nome) acusariam o próprio repo.

Categorias do modelo: `ip-tailnet`, `dominio`, `nome-email`, `uuid-disco` e `caminho-pessoal`. O
nome da categoria é livre; cada uma aparece no relatório com o seu nome.

## Detectores embutidos

Valem sem nenhum valor da pessoa, então não dependem da config. São regex com fronteira apertada e,
quando há dígito verificador, a conta é feita no código.

| categoria | o que pega | severidade |
|---|---|---|
| `cpf` | 11 dígitos com dígito verificador válido (com ou sem pontuação) | bloqueia |
| `cnpj` | 14 dígitos com dígito verificador válido | bloqueia |
| `rg` | formato com ponto e traço (`12.345.678-9`); não há dígito verificador universal | aviso |
| `cep` | `99999-999` | aviso |
| `telefone` | DDD e número, com ou sem `+55`, parênteses e o 9 inicial | aviso |
| `email` | endereço com `@` e domínio | aviso |
| `pix` | chave aleatória (UUID v4) só quando a palavra `pix` está na mesma linha | aviso |
| `placa` | placa antiga ou Mercosul só quando a palavra `placa` está na mesma linha | aviso |

CPF com a mesma sequência repetida (`111.111.111-11`) não casa: é inválido pela regra. Aviso sai com
código `0` e aparece marcado `(aviso)`; com `--strict` ele barra. A config liga ou desliga cada
embutido:

```json
{"categories": {...}, "builtin": {"email": false, "telefone": false}}
```

Nome desconhecido ou valor que não seja `true`/`false` sai com código `2`. Sem a chave `builtin`, todos
valem.

## Exceções (`allow`)

Há valores que casam uma categoria sem serem dado pessoal: o DNS do Tailscale (`192.0.2.10`) casa a
regex de `ip-tailnet`. A chave `allow` do mesmo JSON lista, por categoria, literais ou `{"regex": ...}` a
ignorar. A exceção é tirada da linha antes do casamento e só vale para a categoria indicada: uma linha com
a exceção e outro IP continua acusada. Vale nas três varreduras (árvore, histórico e metadados).

```json
{"categories": {...}, "allow": {"ip-tailnet": ["192.0.2.10"]}}
```

Exceção malformada sai com código `2`, sem ecoar o valor. A exceção é tirada da linha (ou do caminho,
na categoria `imagem`) antes do casamento: para liberar uma imagem, o nome dela precisa estar inteiro
na lista, `"imagem": ["logo.png"]`, porque o `.png` restante ainda casaria a extensão.

## Uso

```
redemoinho pii-scan ~/Repos/redemoinho ~/Repos/redemoinho/media ~/Repos/redemoinho/games
redemoinho pii-scan . --no-history      # só a árvore, mais rápido
redemoinho pii-scan . --config /caminho/patterns.json
redemoinho pii-scan . --strict         # aviso também barra (auditoria)
redemoinho pii-scan . --summary        # só o que barra; avisos na contagem
```

`make secrets` roda o gitleaks e, em seguida, o `make pii-gate` (pii-scan no modo gate na raiz do
repo, com `--summary`): CPF/CNPJ válidos e artefato de sops barram; e-mail, telefone, RG, CEP, PIX,
placa e imagem saem como aviso e só aparecem na contagem. `make pii` é a auditoria estrita, em que o
aviso também barra e cada ocorrência é listada. Os dois alvos rodam sempre e o `make secrets` falha
se gitleaks ou pii-scan achar. Sem o binário do gitleaks, só o pii-scan roda.

O histórico agrupa os padrões literais por categoria num único regex; sem isso, cada linha rodava
uma busca por padrão (313 no config da pessoa). O scan do repo filtrado caiu de minutos para cerca
de um minuto. O `--summary` não esconde o que barra: as ocorrências bloqueantes continuam listadas.

Saída: uma linha por ocorrência (`arvore`, `historico`, `mensagem`, `autor`, `caminho` ou
`caminho-hist`, o lugar e a categoria), `(aviso)` quando não barra, e a contagem por categoria, por
repo. Código de saída: `0` sem ocorrência que barre, `1` com ocorrência que barre, `2` erro de uso ou
de configuração (config ausente, inválida, ou pasta que não é repo git).

Limites: a árvore é só o que o `git grep` enxerga (arquivos rastreados, sem `instance/` nem os clones
ignorados); os embutidos leem os mesmos arquivos rastreados, sem binário; o nome de arquivo é impresso, então um caminho que contenha o dado aparece na saída, como
lugar. Subrepos (`media/`, `games/`) não entram na varredura do pai: rode o script em cada um.

Testes: `python3 -m unittest discover -s tools/desktop/redemoinho-cli/pii-scan/tests`. Eles criam repos git temporários e
usam valores fictícios; não leem a config real.

## Ferramenta madura antes de detector próprio

Avaliação por documentação e código público, sem instalar nem rodar nada contra dado real. O critério
é o que o `pii-scan` cobre: árvore e histórico git, detectores brasileiros com dígito verificador,
nome por NER, imagem e execução offline.

### Comparação

| candidata | licença | manutenção | histórico git | BR com DV | nome por NER | imagem | offline | dependências |
|---|---|---|---|---|---|---|---|---|
| gitleaks | MIT | congelada: só correção de segurança | sim | não: regex Go/RE2, sem DV | não | não: ignora extensão de imagem | sim | binário Go |
| Betterleaks | MIT | ativa | sim | não embutido: regex Go/RE2, sem regra BR | não | não: camada de contêiner, não OCR | sim por padrão; validação e fonte remota usam rede | binário Go |
| Presidio | MIT | ativa | não: biblioteca/serviço | não embutido; plugin `tarja-presidio` | sim: spaCy/transformers | sim: OCR com Tesseract | sim por padrão; recognizer de nuvem é opt-in | Python 3.11+, spaCy, phonenumbers, pydantic, tldextract, regex, pyyaml, click; imagem: pillow, pytesseract, opencv, pydicom, matplotlib, azure-ai-formrecognizer, python-gdcm; Tesseract |
| tarja | Apache-2.0 | ativa, alpha 0.12.0 | não: CLI lê arquivo ou stdin | sim: 17 entidades, DV quando existe | não | não | sim: zero dependência de runtime, sem coletor | Python >=3.10, zero runtime; plugin Presidio opcional |
| wuming | MIT | baixa: repo pequeno, 13 issues abertas | não: biblioteca Go | sim: CPF/CNPJ/PIS/CNH com DV; telefone/CEP só formato | não | não | sim: zero dependências | Go 1.22+, stdlib |
| leakscan | sem licença declarada | muito baixa: 2 commits | sim | não: só segredo | não | não | sim | Go 1.26+, git |

### Fatos e fontes

**gitleaks** — [repositório](https://github.com/gitleaks/gitleaks), [config padrão](https://github.com/gitleaks/gitleaks/blob/master/config/gitleaks.toml).
- Licença MIT; `gitleaks git` varre o histórico.
- O README declara o projeto "feature complete": não entram features novas, só correção de segurança.
- Regras são regex Go (RE2), sem lookaround; não há etapa de dígito verificador.
- O allowlist padrão ignora `bmp`, `gif`, `jpeg`, `jpg`, `png`, `svg` e `tiff`; não há OCR.
- Roda local, sem rede, como binário Go.

**Betterleaks** — [repositório](https://github.com/betterleaks/betterleaks), [guia de varredura](https://github.com/betterleaks/betterleaks/blob/main/docs/scanning.md).
- Licença MIT; `betterleaks git` varre o histórico; é o sucessor ativo do gitleaks.
- A detecção não valida credencial por padrão; `-v`/`-a` e fonte remota usam rede.
- As regras são regex Go/RE2; a documentação descreve scanner de segredo, sem detector brasileiro de
  PII nem validação de DV.
- "Container image" é camada de imagem de contêiner; não é OCR de foto.
- Binário Go, sem dependência de runtime.

**Presidio** — [repositório](https://github.com/data-privacy-stack/presidio), [analyzer](https://github.com/data-privacy-stack/presidio/tree/main/presidio-analyzer), [image redactor](https://github.com/data-privacy-stack/presidio/tree/main/presidio-image-redactor).
- Licença MIT; `microsoft/presidio` redireciona para `data-privacy-stack/presidio`; projeto ativo.
- O analyzer usa spaCy/transformers e reconhecedores; `PERSON` sai por NER.
- O image redactor faz OCR com Tesseract e cobre a região na imagem.
- Não há reconhecedor de Brasil na lista `country_specific`; o plugin `tarja-presidio` adiciona CPF,
  CNPJ e outros identificadores brasileiros.
- Não tem fonte git: recebe texto ou imagem; varrer repo e histórico exige wrapper.
- Dependências pesadas: Python 3.11+, spaCy, phonenumbers, pydantic, tldextract, regex, pyyaml,
  click; imagem: pillow, pytesseract, opencv, pydicom, matplotlib, azure-ai-formrecognizer,
  python-gdcm; Tesseract e modelo spaCy.

**tarja** — [repositório](https://github.com/macmaia/tarja), [entidades](https://github.com/macmaia/tarja/tree/main/spec/entities), [pyproject](https://github.com/macmaia/tarja/blob/main/pyproject.toml).
- Licença Apache-2.0; alpha 0.12.0; foco em identificadores brasileiros.
- 17 entidades em `spec/entities`, incluindo CPF, CNPJ alfanumérico, CNS, CNJ, CNH, CEP, telefone,
  placa, PIX e título; valida DV quando existe.
- O CLI `tarja scan` lê arquivo ou stdin; não varre árvore nem histórico git.
- Sem nome por NER, e-mail, RG ou imagem.
- Zero dependência de runtime; não tem coletor, não enriquece e não chama serviço externo; o plugin
  Presidio é opcional.

**wuming** — [repositório](https://github.com/taoq-ai/wuming), [CPF](https://github.com/taoq-ai/wuming/blob/main/adapter/detector/br/cpf.go), [CNPJ](https://github.com/taoq-ai/wuming/blob/main/adapter/detector/br/cnpj.go).
- Licença MIT; biblioteca Go, sem CLI de repo; zero dependências.
- Detectores BR: CPF, CNPJ, PIS/PASEP e CNH com mod-11; telefone e CEP só formato.
- Não cobre RG, PIX, placa, nome, imagem nem histórico git; não tem detector de pessoa.
- Repositório pequeno (4 estrelas, 13 issues abertas) e com uma série curta de releases; manutenção
  baixa.

**leakscan** — [repositório](https://github.com/rezmoss/leakscan).
- Sem arquivo `LICENSE` e sem licença no GitHub; sem licença declarada, o uso não é autorizado por
  padrão.
- Scanner de segredo em Go: `leakscan git` varre o histórico; as regras são só de chave, token e
  senha.
- 2 commits e 2 estrelas; manutenção muito baixa.
- Roda local; Go 1.26+ e `git`; sem dependência de terceiros.

### Leitura

Nenhuma candidata cobre o conjunto. Há duas famílias: scanner de segredo (gitleaks, Betterleaks,
leakscan) varre histórico git, mas não entende PII brasileira, nome ou imagem; biblioteca de PII
(Presidio, tarja, wuming) detecta texto, mas não varre árvore nem histórico por si.

- gitleaks já é usado no `make secrets`; está congelado e não substitui o `pii-scan`.
- Betterleaks é o sucessor ativo do gitleaks, mas continua sendo scanner de segredo; trocar o
  gitleaks por ele é decisão separada deste item.
- leakscan não tem licença e é imaturo; não serve.
- Presidio é a única opção madura para NER e imagem, mas não tem Brasil nativo, é pesado e não varre
  git.
- tarja tem a melhor cobertura brasileira com zero dependência, mas é alpha e não cobre nome,
  e-mail, RG, imagem nem git.
- wuming cobre menos que o `pii-scan` atual e tem manutenção baixa.

### Recomendação

Manter o próprio nesta rodada. O `pii-scan` é o único que cobre árvore, histórico, metadados e
imagem por caminho numa passada offline; nenhuma candidata o substitui. Adotar uma delas não
removeria o scanner, só acrescentaria dependência. Base: item 5 do `MANIFESTO.md` (código externo só
com aprovação e finalidade declarada) e `ARCH.md` (freios de dado pessoal e `deps/` só com pacote
aprovado).

Compor faz sentido se o objetivo for nome por NER, conteúdo de imagem ou cobertura brasileira maior
(CNS, CNJ, CNH e outros), que o detector próprio não cobre. Nesse caso o `pii-scan` continua dono da
árvore, do histórico, dos metadados e do caminho de imagem; Presidio (analyzer e image-redactor)
entra para `PERSON` e OCR; `tarja-presidio` entra para os identificadores brasileiros com DV; RG e
e-mail continuam no detector próprio, porque o tarja não os cobre.

Isso é dependência nova e precisa da aprovação do arquiteto antes de qualquer código. A aprovação
cobre: pacotes Python `presidio-analyzer`, `presidio-image-redactor`, `tarja` e `tarja-presidio`;
modelo spaCy de português (`pt_core_news_md` ou `lg`); pacotes de sistema `tesseract` e
`tesseract-data-por`. O `presidio-image-redactor` puxa ainda `opencv-python`, `pydicom`,
`matplotlib`, `azure-ai-formrecognizer` e `python-gdcm`. A declaração fica em `deps/`: entradas em
`deps/arch/core.txt` (ou outro `deps/arch/<assunto>.txt`) para o que tiver pacote Arch, ou um
`deps/python/pii.txt` novo para o que só existir no PyPI, cada linha com a finalidade. O risco é o tamanho da instalação, a superfície
de dependência (incluindo o cliente Azure não usado) e a precisão de NER/OCR; nada disso foi testado
com dado real.

### Não confirmado

- Betterleaks: não há evidência de validação de DV por regra; não confirmado que um filtro Expr
  resolva sem código próprio.
- Presidio: não confirmado o comportamento de rede de todos os recognizers opcionais; os de nuvem
  são opt-in e não foram testados.
- Nenhuma candidata foi executada; a avaliação é de documentação e código, não de resultado contra
  fixture.
## Reescrita do histórico público (ensaio do item 423)

O roteiro `tools/desktop/redemoinho-cli/pii-scan/filter_public_history.py` ensaia a reescrita num clone descartável, nunca
no checkout, no remoto ou na instância. Ele lê os valores sensíveis de um JSON fora do repo, roda
`git filter-repo` e grava o mapa de commits antigo→novo fora do repo.

```sh
git clone --no-local ~/Repos/redemoinho /tmp/pii/filtro/repo
python3 tools/desktop/redemoinho-cli/pii-scan/filter_public_history.py /tmp/pii/filtro/repo \
    --values /caminho/fora-do-repo/valores.json \
    --map-out /tmp/pii/filtro/commit-map
```

O JSON tem `authors` (nome e e-mail a anonimizar), `replace` (texto a substituir, como o caminho
pessoal) e, opcionalmente, `messages` (substituições extras em mensagem de commit):

```json
{
  "authors": [{"name": "nome real", "email": "e-mail real"}],
  "replace": [{"find": "caminho pessoal", "replace": "/home/exemplo"}],
  "messages": []
}
```

O roteiro remove do histórico, por caminho, a foto de pessoa de `tools/photo-to-ascii/` (jpg, png e
pdf) e o dicionário e o `hiddenFalsePositives.pt-BR` do ltex. O `.zshrc` não está mais na lista: ele é
versionado em `dotfiles/home/.zshrc` e publicado sanitizado (`$HOME` no lugar do nome de usuário). Mapeia
autor e committer para `redemoinho <redemoinho@users.noreply.github.com>` e substitui o nome, o
e-mail e o caminho pessoal também no conteúdo e nas mensagens. A saída mostra só contagem: commits
antes e depois, identidades anonimizadas, textos remanescentes e caminhos removidos ainda presentes.
O código de saída é `1` se sobrar algum valor ou caminho.

No ensaio com o histórico atual: os commits passam de 1097 para 1096 (um commit ficou vazio ao
remover só caminho pessoal), as duas identidades viram a genérica, nenhum texto sensível e nenhum
caminho removido sobram. O `gitleaks` encontra uma fixture de chave AWS falsa em
`at/tests/test_hooks.py` porque a impressão do `.gitleaksignore` muda de commit com a reescrita;
regerada a impressão no clone filtrado, o `gitleaks git` fica limpo. A regeneração do
`.gitleaksignore` é do item 426.

O `pii-scan` na árvore filtrada ainda acusa fixtures e assets (`cpf`, `email`, `imagem`, `rg`,
`telefone`, `cep`); é o allow por caminho que o 437/322 decide, não dado pessoal do histórico. O
ensaio não empurra, não apaga o repo antigo e não roda no checkout real: o push e a recriação do
remoto são da pessoa (379/424).

O roteiro nunca imprime valor; o JSON de valores fica fora do repo e a checagem de vazamento é por
comparação, sem ecoar o achado. Teste: `python3 -m unittest discover -s tools/desktop/redemoinho-cli/pii-scan/tests`; ele
pula se o `git-filter-repo` não estiver instalado.
