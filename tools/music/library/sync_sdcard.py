#!/usr/bin/env python3
"""Espelha a biblioteca (a fonte) nos destinos: SD card e S24.

O sync **não altera conteúdo**. Ele compara md5 do chart e da capa da
biblioteca com o destino e copia o arquivo da biblioteca quando difere —
bytes idênticos, sem reescrever cabeçalho nem tag. Toda mudança de conteúdo
(#AUDIO, #COVER, metadados) é feita antes, na fonte.

O que ele resolve no caminho:
- acha a pasta do destino pelo nome da fonte ou pelo nome canônico;
- se o destino já tem um chart com outro nome de arquivo, sobrescreve esse
  (não cria um chart duplicado);
- relata chart citando áudio que não existe no destino (só relata);
- lista pasta que existe no destino e não está na fonte;
- `--clean-covers` (opcional) apaga capas antigas não citadas pelo chart;
- confere por md5 tudo o que enviou.

Destinos padrão: a SD card montada em /run/media/desktop/ROMS/ultrastar-songs e
o S24 via adb em /sdcard/Android/data/com.ultrastar.UltraStarPlay/files/Songs/.

Uso:
    python3 sync_sdcard.py                  # relatório dos dois destinos
    python3 sync_sdcard.py --apply          # espelha o que difere
    python3 sync_sdcard.py --apply --clean-covers
    python3 sync_sdcard.py --dest /caminho  # só uma pasta local (teste)
    python3 sync_sdcard.py --apply --no-sdcard   # só o S24
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path("/home/user/Codes/home/Biblioteca/Música/Biblioteca")
DEST = Path("/home/fulano/Músicas/Biblioteca")
STAGE_ROOT = Path("/home/fulano/Músicas/Dados/biblioteca/sync-staging")
EXTRAS = Path("/home/fulano/Músicas/Dados/biblioteca/catalogo/novos-do-celular")
SDCARD = Path("/run/media/desktop/ROMS/ultrastar-songs")
REMOTE = "/sdcard/Android/data/com.ultrastar.UltraStarPlay/files/Songs/"
AUDIO_EXT = {".mp3", ".ogg", ".opus", ".wav", ".m4a", ".flac", ".ape", ".alac"}
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
MD5_EXT = {".txt"} | IMG_EXT


def md5(b):
    return hashlib.md5(b).hexdigest()


def header_of(raw):
    h = {}
    text = raw.decode("utf-8-sig", "replace")
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        i = line.find(":")
        if i > 1:
            h[line[1:i].strip().upper()] = line[i + 1:].strip()
    return h


def shq(s):
    return "'" + s.replace("'", "'\\''") + "'"


class Local:
    tipo = "local"

    def __init__(self, root):
        self.root = Path(root)

    def disponivel(self):
        return self.root.is_dir()

    def scan(self):
        md5s, audio = {}, set()
        for p in self.root.rglob("*"):
            if not p.is_file():
                continue
            rel = str(p.relative_to(self.root))
            ext = p.suffix.lower()
            if ext in MD5_EXT:
                md5s[rel] = md5(p.read_bytes())
            elif ext in AUDIO_EXT:
                audio.add(rel)
        return md5s, audio

    def push(self, stage):
        shutil.copytree(stage, self.root, dirs_exist_ok=True)

    def remove(self, rels):
        for rel in rels:
            p = self.root / rel
            if p.is_file():
                p.unlink()

    def pull(self, rel, dest):
        shutil.copy2(self.root / rel, dest)


class Adb:
    tipo = "adb"

    def __init__(self, remote):
        self.remote = remote.rstrip("/")

    def disponivel(self):
        out = subprocess.run(["adb", "devices"], capture_output=True, text=True).stdout
        return any("\tdevice" in ln for ln in out.splitlines()[1:])

    def _shell(self, cmd):
        return subprocess.run(["adb", "shell", cmd], capture_output=True, text=True)

    def scan(self):
        base = shq(self.remote)
        expr = (r"-type f \( -name '*.txt' -o -iname '*.jpg' -o -iname '*.jpeg' "
                r"-o -iname '*.png' -o -iname '*.bmp' -o -iname '*.webp' \)")
        out = self._shell(f"cd {base} && find . {expr} -exec md5sum {{}} \\;").stdout
        md5s = {}
        for line in out.splitlines():
            m = re.match(r"^([0-9a-fA-F]{32})\s+\*?(.+)$", line.strip())
            if m:
                rel = m.group(2)
                md5s[rel[2:] if rel.startswith("./") else rel] = m.group(1).lower()
        aexpr = (r"-type f \( -iname '*.mp3' -o -iname '*.ogg' -o -iname '*.opus' "
                 r"-o -iname '*.wav' -o -iname '*.m4a' -o -iname '*.flac' \)")
        out = self._shell(f"cd {base} && find . {aexpr} -print").stdout
        audio = set()
        for x in out.splitlines():
            x = x.strip()
            if x:
                audio.add(x[2:] if x.startswith("./") else x)
        return md5s, audio

    def push(self, stage):
        subprocess.run(["adb", "push", str(stage) + "/.", self.remote + "/"], check=True)

    def remove(self, rels):
        for i in range(0, len(rels), 50):
            args = " ".join(shq(f"{self.remote}/{r}") for r in rels[i:i + 50])
            self._shell(f"rm -f {args}")

    def pull(self, rel, dest):
        subprocess.run(["adb", "pull", f"{self.remote}/{rel}", str(dest)], check=True)


ap = argparse.ArgumentParser()
ap.add_argument("--apply", action="store_true", help="copia o que difere")
ap.add_argument("--clean-covers", action="store_true",
                help="apaga capas antigas não citadas pelo chart da fonte")
ap.add_argument("--pull-extras", action="store_true",
                help="puxa chart+capa das pastas do destino fora da fonte")
ap.add_argument("--dest", action="append", metavar="PASTA",
                help="sincroniza só esta(s) pasta(s) local(is)")
ap.add_argument("--no-sdcard", action="store_true", help="não sincroniza a SD card")
ap.add_argument("--no-s24", action="store_true", help="não sincroniza o S24")
ap.add_argument("--s24", action="store_true",
                help="inclui o S24 junto com --dest")
args = ap.parse_args()

j = json.load(open(BASE / "biblioteca.json", encoding="utf-8"))

destinos = []
if args.dest:
    destinos += [(Path(p).name or str(p), Local(p)) for p in args.dest]
    if args.s24:
        destinos.append(("s24", Adb(REMOTE)))
else:
    if not args.no_sdcard:
        destinos.append(("sdcard", Local(SDCARD)))
    if not args.no_s24:
        destinos.append(("s24", Adb(REMOTE)))


def sincroniza(nome, tr):
    print(f"\n===== {nome} =====")
    if not tr.disponivel():
        print(f"  indisponível (SD card fora ou celular desconectado), pulando")
        return
    print("  lendo destino...", flush=True)
    md5s, audio = tr.scan()
    if not md5s:
        print("  nada encontrado no destino, pulando")
        return
    por_pasta, audio_pasta = {}, {}
    for rel, h in md5s.items():
        parts = rel.split("/")
        if len(parts) == 2:
            por_pasta.setdefault(parts[0], {})[parts[1]] = h
    for rel in audio:
        parts = rel.split("/")
        if len(parts) == 2:
            audio_pasta.setdefault(parts[0], set()).add(parts[1])
    pastas = set(por_pasta) | set(audio_pasta)
    print(f"  {len(pastas)} pastas, {len(md5s)} charts/capas, {len(audio)} áudios")

    stage = STAGE_ROOT / nome
    if stage.exists():
        shutil.rmtree(stage)

    plano, sem_pasta, ambiguos, sem_audio, limpar = {}, [], [], [], []
    cobertas = set()
    for m in j["musicas"]:
        pasta = m["pasta"]
        fontes = list(dict.fromkeys(m["karaoke"]["fontes"]))
        alvos = [f for f in fontes if f in pastas]
        if not alvos and pasta in pastas:
            alvos = [pasta]
        if not alvos:
            sem_pasta.append((pasta, "não achei no destino"))
            continue
        letra = DEST / pasta / ((m.get("ultrastar") or {}).get("arquivo") or m["letra"]["arquivo"])
        capa = DEST / pasta / m["capa"]["arquivo"]
        if not letra.is_file() or not capa.is_file():
            sem_pasta.append((pasta, "falta chart/capa na fonte"))
            continue
        chart_bytes = letra.read_bytes()
        cover_bytes = capa.read_bytes()
        chart_md5, cover_md5 = md5(chart_bytes), md5(cover_bytes)
        h = header_of(chart_bytes)
        ref_audio = h.get("AUDIO") or h.get("MP3") or ""
        for alvo in alvos:
            cobertas.add(alvo)
            arquivos = por_pasta.get(alvo, {})
            charts = sorted(f for f in arquivos if f.lower().endswith(".txt"))
            if len(charts) == 1:
                nome_chart = charts[0]
            elif len(charts) > 1 and letra.name in charts:
                nome_chart = letra.name
            elif len(charts) > 1:
                # destino FAT é case-insensitive: pode ser o mesmo nome em outra caixa
                nome_chart = next((c for c in charts
                                   if c.lower() == letra.name.lower()), None)
                if nome_chart is None:
                    ambiguos.append((pasta, alvo, charts))
                    continue
            else:
                nome_chart = letra.name
            # o destino é case-insensitive: se a capa já existe com outra caixa,
            # grava o conteúdo no nome que já está lá (o #COVER resolve igual)
            nome_capa = capa.name if capa.name in arquivos else next(
                (f for f in arquivos if f.lower() == capa.name.lower()), capa.name)
            # espelho puro: só copia o arquivo da fonte quando o md5 difere
            if arquivos.get(nome_chart) != chart_md5:
                plano[(alvo, nome_chart)] = chart_bytes
            if arquivos.get(nome_capa) != cover_md5:
                plano[(alvo, nome_capa)] = cover_bytes
            # relatório, sem alterar: o áudio que o chart da fonte cita existe?
            audios = audio_pasta.get(alvo, set())
            if ref_audio and ref_audio not in audios \
                    and ref_audio.lower() not in {a.lower() for a in audios}:
                sem_audio.append((pasta, alvo, ref_audio))
            citadas = {v.lower() for v in h.values()
                       if Path(v).suffix.lower() in IMG_EXT}
            for f in arquivos:
                if (f.lower().endswith(tuple(IMG_EXT))
                        and f.lower() != nome_capa.lower()
                        and f.lower() not in citadas):
                    limpar.append(f"{alvo}/{f}")

    limpar = sorted(set(limpar))
    extras = sorted(pastas - cobertas)
    charts_mudar = sum(1 for (_, n) in plano if n.lower().endswith(".txt"))
    capas_mudar = len(plano) - charts_mudar
    print(f"  charts a copiar: {charts_mudar}")
    print(f"  capas a copiar:  {capas_mudar}")
    print(f"  capas antigas (com --clean-covers): {len(limpar)}")
    print(f"  pastas no destino fora da fonte: {len(extras)}")
    print(f"  músicas sem pasta no destino: {len(sem_pasta)}")
    print(f"  charts ambíguos: {len(ambiguos)}")
    print(f"  charts citando áudio ausente: {len(sem_audio)}")
    for x in sem_pasta[:8]:
        print("    SEM PASTA", x)
    for x in ambiguos[:8]:
        print("    AMBÍGUO", x)
    for x in sem_audio[:8]:
        print("    ÁUDIO AUSENTE", x)
    for x in extras[:15]:
        print("    EXTRA", x)

    if not args.apply and not args.pull_extras:
        return
    for (alvo, arquivo), dados in plano.items():
        out = stage / alvo
        out.mkdir(parents=True, exist_ok=True)
        (out / arquivo).write_bytes(dados)
    n = sum(1 for p in stage.rglob("*") if p.is_file()) if stage.exists() else 0
    print(f"  staging: {n} arquivo(s)")

    if args.apply and n:
        print(f"  enviando...", flush=True)
        tr.push(stage)
        print("  conferindo...", flush=True)
        md5s2, _ = tr.scan()
        erros = [f"{a}/{f}" for (a, f), dados in plano.items()
                 if md5s2.get(f"{a}/{f}") != md5(dados)]
        if erros:
            print(f"  ATENÇÃO: {len(erros)} arquivo(s) não conferiram")
            for e in erros[:15]:
                print("    DIFERE", e)
        else:
            print(f"  ok: {n} arquivo(s) conferidos por md5")
        if args.clean_covers and limpar and not erros:
            print(f"  apagando {len(limpar)} capa(s) antiga(s)...")
            tr.remove(limpar)

    if args.pull_extras and extras:
        EXTRAS.mkdir(parents=True, exist_ok=True)
        for pasta in extras:
            dst = EXTRAS / pasta
            dst.mkdir(parents=True, exist_ok=True)
            for f in sorted(por_pasta.get(pasta, {})):
                if f.lower().endswith(tuple(MD5_EXT)):
                    tr.pull(f"{pasta}/{f}", dst / f)
            print(f"  puxado {pasta}")


for nome, tr in destinos:
    sincroniza(nome, tr)
