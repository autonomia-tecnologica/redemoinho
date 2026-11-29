#!/usr/bin/env python3
"""Mine everything typed into Claude Code and distill it into two things:

  1. a tone-of-voice prompt (how the user writes and wants to be answered);
  2. the "cream of the crop" recurring requests, as candidates for the
     ai-tmux-workspace prompt wheel (kept few on purpose).

Steps (each one reads the output of the previous):
  clean     history.jsonl -> <out_dir>/cleaned.jsonl + stats.json  (offline, no LLM)
  tone      cleaned -> <out_dir>/tone.md                          (one `claude -p` call)
  requests  cleaned -> <out_dir>/requests.json                    (map/reduce via `claude -p`)
  export    requests.json -> workspace settings.json["prompts"]    (explicit, capped, with backup)
  all       clean + tone + requests (never export)

Defaults live in config.json; flags override. Only the cleaned text leaves the
machine (profanity removed, emails/tokens/CPF redacted). Pasted blobs are skipped:
only what was actually typed counts.
"""
import argparse
import collections
import json
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_config(args):
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    for key in ("history", "out_dir", "model", "max_prompts"):
        if getattr(args, key, None) is not None:
            cfg[key] = getattr(args, key)
    cfg["history"] = Path(cfg["history"]).expanduser()
    out = Path(cfg["out_dir"]).expanduser()
    cfg["out_dir"] = out if out.is_absolute() else HERE / out
    cfg["out_dir"].mkdir(parents=True, exist_ok=True)
    cfg["workspace_settings"] = Path(cfg["workspace_settings"]).expanduser()
    return cfg


# ---------------------------------------------------------------- clean

def compile_all(patterns, flags=0):
    return re.compile("|".join(f"(?:{p})" for p in patterns), flags) if patterns else None


def tidy(text):
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"([,;:])\s*([,.;:!?])", r"\2", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"(^|[.!?]\s+)[,;:\s]+", r"\1", text)
    return text.strip()


def cmd_clean(cfg):
    swear = compile_all([rf"\b{p}\b" for p in cfg["profanity"]], re.I)
    redact = compile_all(cfg["redact"])
    seen, rows = set(), []
    total = skipped = swear_msgs = 0
    for line in cfg["history"].read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        total += 1
        text = (rec.get("display") or "").strip()
        project = rec.get("project", "")
        if (not text or text.startswith("/") or re.search(r"\[(Pasted text|Image|\.\.\.Truncated)", text)
                or any(x in project for x in cfg["exclude_projects"])):
            skipped += 1
            continue
        if swear and swear.search(text):
            swear_msgs += 1
            text = swear.sub("", text)
        if redact:
            text = redact.sub("[redacted]", text)
        text = tidy(text)
        key = re.sub(r"\W+", " ", text.lower()).strip()
        if not cfg["min_chars"] <= len(text) <= cfg["max_chars"] or key in seen:
            skipped += 1
            continue
        seen.add(key)
        rows.append({"ts": rec.get("timestamp"), "project": Path(project).name or project, "text": text})
    rows.sort(key=lambda r: r["ts"] or 0)
    with open(cfg["out_dir"] / "cleaned.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    words = [w for r in rows for w in re.findall(r"\w+", r["text"].lower())]
    openers = collections.Counter(" ".join(r["text"].lower().split()[:2]) for r in rows)
    stats = {
        "records": total, "kept": len(rows), "skipped": skipped,
        "swear_rate": round(swear_msgs / max(1, total - skipped), 3),
        "avg_chars": round(sum(len(r["text"]) for r in rows) / max(1, len(rows))),
        "avg_words": round(len(words) / max(1, len(rows)), 1),
        "lowercase_start_rate": round(sum(r["text"][0].islower() for r in rows) / max(1, len(rows)), 2),
        "no_final_punct_rate": round(sum(r["text"][-1] not in ".!?" for r in rows) / max(1, len(rows)), 2),
        "top_openers": openers.most_common(15),
        "top_projects": collections.Counter(r["project"] for r in rows).most_common(10),
    }
    (cfg["out_dir"] / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in stats.items() if not k.startswith("top_")}, ensure_ascii=False))
    return rows, stats


def load_cleaned(cfg):
    path = cfg["out_dir"] / "cleaned.jsonl"
    if not path.exists():
        sys.exit("run `clean` first")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    stats = json.loads((cfg["out_dir"] / "stats.json").read_text(encoding="utf-8"))
    return rows, stats


# ---------------------------------------------------------------- LLM

def ask(cfg, prompt):
    proc = subprocess.run(["claude", "-p", "--model", cfg["model"]], input=prompt,
                          capture_output=True, text=True)
    if proc.returncode:
        sys.exit(f"claude -p failed: {proc.stderr.strip()[:400]}")
    return proc.stdout.strip()


def parse_json(text):
    match = re.search(r"(\[.*\]|\{.*\})", text, re.S)
    if not match:
        sys.exit(f"no JSON in model output:\n{text[:400]}")
    return json.loads(match.group(1))


TONE_PROMPT = """Abaixo estão mensagens reais que uma pessoa digitou para um assistente de código (palavrões já removidos).
Estatísticas: {stats}

Escreva um PROMPT DE TOM DE VOZ em pt-BR, na segunda pessoa dirigida à IA, para ser colado como instrução fixa.
Ele deve descrever: como a pessoa escreve (tamanho, pontuação, informalidade, jargão, abreviações), o que ela espera
da resposta (concisão, formato, quando perguntar, quando agir sem perguntar), o que a irrita e o que ela valoriza.
Regras: no máximo 250 palavras; só padrões que aparecem de forma consistente, sem inventar; sem citar mensagens
literais nem dados pessoais; sem palavrões; devolva só o prompt.

MENSAGENS:
{sample}"""


def cmd_tone(cfg):
    rows, stats = load_cleaned(cfg)
    random.seed(7)
    sample = random.sample(rows, min(cfg["tone_sample"], len(rows)))
    body = "\n".join(f"- {r['text']}" for r in sample)
    stats = {k: v for k, v in stats.items() if not k.startswith("top_projects")}
    result = ask(cfg, TONE_PROMPT.format(stats=json.dumps(stats, ensure_ascii=False), sample=body))
    (cfg["out_dir"] / "tone.md").write_text(result + "\n", encoding="utf-8")
    print(f"{cfg['out_dir'] / 'tone.md'} ({len(result.split())} words)")


MAP_PROMPT = """Mensagens reais que uma pessoa digitou para um assistente de código (ordem cronológica, projeto entre colchetes).
Extraia os PEDIDOS RECORRENTES: instruções que ela repete, com variações, e que valem em qualquer projeto.
Ignore pedidos específicos de uma tarefa, de um arquivo ou de um momento. Devolva JSON puro, lista de objetos
{{"request": "instrução reutilizável em pt-BR, 1 a 3 frases, imperativa, sem depender de contexto",
  "count": nº aproximado de vezes que aparece neste trecho, "projects": nº de projetos distintos}}.
No máximo 10 itens, só os mais repetidos e mais importantes.

MENSAGENS:
{chunk}"""

REDUCE_PROMPT = """Candidatos a prompt reutilizável, extraídos de trechos do histórico de uma pessoa (JSON):
{items}

Funda os duplicados e escolha o CREME DE LA CREME: no máximo {n} prompts (menos se não houver {n} bons).
Critérios, todos obrigatórios: aparece muito e em vários projetos; funciona colado sem contexto; é algo que a pessoa
cansa de digitar; tem verbo de ação claro; cabe em até 3 frases; não duplica outro da lista. Na dúvida, fora.
Devolva JSON puro, lista ordenada do mais valioso ao menos: {{"prompt": "...", "why": "uma linha", "count": n}}."""


def chunks(rows, size):
    buf, used = [], 0
    for r in rows:
        line = f"[{r['project']}] {r['text']}"
        if used + len(line) > size and buf:
            yield "\n".join(buf)
            buf, used = [], 0
        buf.append(line)
        used += len(line) + 1
    if buf:
        yield "\n".join(buf)


def cmd_requests(cfg):
    rows, _ = load_cleaned(cfg)
    items = []
    parts = list(chunks(rows, cfg["chunk_chars"]))
    for i, chunk in enumerate(parts, 1):
        print(f"map {i}/{len(parts)}", file=sys.stderr)
        items += parse_json(ask(cfg, MAP_PROMPT.format(chunk=chunk)))
    print("reduce", file=sys.stderr)
    final = parse_json(ask(cfg, REDUCE_PROMPT.format(
        items=json.dumps(items, ensure_ascii=False), n=cfg["max_prompts"])))[: cfg["max_prompts"]]
    (cfg["out_dir"] / "requests.json").write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")
    for n, it in enumerate(final, 1):
        print(f"{n}. {it['prompt']}\n   ({it.get('why', '')})")


def cmd_export(cfg):
    path = cfg["out_dir"] / "requests.json"
    if not path.exists():
        sys.exit("run `requests` first")
    new = [it["prompt"] for it in json.loads(path.read_text(encoding="utf-8"))]
    ws = cfg["workspace_settings"]
    settings = json.loads(ws.read_text(encoding="utf-8"))
    current = [p for p in settings.get("prompts", []) if isinstance(p, str)]
    room = cfg["workspace_prompts_cap"] - len(current)
    add = [p for p in new if p not in current][: max(0, room)]
    if not add:
        sys.exit(f"nothing to add (cap {cfg['workspace_prompts_cap']}, current {len(current)})")
    shutil.copy2(ws, ws.with_suffix(".json.bak-prompt-mining"))
    settings["prompts"] = current + add
    ws.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"added {len(add)} prompt(s) to {ws} (backup kept)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["clean", "tone", "requests", "export", "all"])
    ap.add_argument("--history")
    ap.add_argument("--out-dir", dest="out_dir")
    ap.add_argument("--model")
    ap.add_argument("--max-prompts", dest="max_prompts", type=int)
    args = ap.parse_args()
    cfg = load_config(args)
    steps = ["clean", "tone", "requests"] if args.step == "all" else [args.step]
    for s in steps:
        {"clean": cmd_clean, "tone": cmd_tone, "requests": cmd_requests, "export": cmd_export}[s](cfg)


if __name__ == "__main__":
    main()
