import os
import re
from pathlib import Path


def is_chord_line(line: str) -> bool:
    stripped_line = line.strip()
    if not stripped_line:
        return False

    # Regex para identificar acordes musicais
    chord_regex = re.compile(
        r'^[A-G][b#]?(m|maj|min|dim|aug|add|sus|M|º|°|\+)?\d*(?:\([^)]+\))?(?:\/[A-G][b#]?)?$'
    )

    tokens = stripped_line.split()
    chord_count = 0

    for token in tokens:
        clean_token = token.strip('|:()[]{}')
        if not clean_token:
            continue
        if chord_regex.match(clean_token):
            chord_count += 1

    return (chord_count / len(tokens)) >= 0.5


def convert_cifras_current_dir(input_folder: str = "./in", output_folder: str = "./out") -> None:
    input_path = Path(input_folder)
    output_path = Path(output_folder)

    # Busca todos os arquivos .txt na pasta atual
    txt_files = [f for f in input_path.iterdir() if f.is_file() and f.suffix.lower() == '.txt']

    if not txt_files:
        print(f"⚠️  Nenhum arquivo .txt foi encontrado em:")
        print(f"   {input_path.resolve()}")
        print("Coloque o script na mesma pasta onde estão os arquivos .txt e execute-o novamente.")
        return

    print(f"📁 Encontrados {len(txt_files)} arquivo(s) .txt na pasta atual. Convertendo...\n")

    for file_path in txt_files:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as file:
            lines = file.readlines()

        processed_lines = []
        for line in lines:
            line_content = line.rstrip("\r\n")

            if is_chord_line(line_content):
                processed_lines.append(f"<b>{line_content}</b>\n")
            else:
                processed_lines.append(f"{line_content}\n")

        markdown_content = "<pre>\n" + "".join(processed_lines) + "</pre>\n"
        output_file_path = output_path / f"{file_path.stem}.md"

        with open(output_file_path, "w", encoding="utf-8") as file:
            file.write(markdown_content)

        print(f"  ✅ Convertido: {file_path.name} ➡️  {output_file_path.name}")

    print(f"\n🎉 Concluído! Arquivos .md salvos em:")
    print(f"   {output_path.resolve()}")


if __name__ == "__main__":
    # "." indica a pasta atual onde o script está rodando
    convert_cifras_current_dir(input_folder="./in", output_folder="./out")