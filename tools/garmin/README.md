# garmin

Garmin Connect por script (biblioteca `garminconnect`, não oficial). Python do venv em
`~/.cache/garmin-venv` (`pip install garminconnect pyyaml pydantic`).

- `garmin_client.py` — login (e-mail e senha do `dotfiles/secrets.enc.yaml`, token em `~/.cache/garmin/tokens`),
  `list` (atividades), `show <id>` (séries de uma atividade), `backup-workouts` (todos os treinos salvos em JSON).
- `push_workouts.py` — monta os treinos de força de `workouts/*.json` e envia. Treino com o mesmo nome é
  substituído no lugar (mantém o id); `--dry-run` só mostra os passos. Peso no JSON é o total em kg.
- `workouts/` — os treinos (dados). A fonte legível é `Biblioteca/Esportes/Rotina de treino.md`.
- `config.json` — caminhos e padrões.
