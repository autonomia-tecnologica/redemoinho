import csv
import unicodedata
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser
import tkinter.font as tkfont
from collections import defaultdict

# Margem para a origem (0,0)
MARGIN = 60
# Extensao em metros padrao
DEFAULT_EXTENT_M = 20
# Escala minima em px/m
MIN_SCALE = 2
# Escala maxima em px/m
MAX_SCALE = 60
# Fator de folga para as bordas
PADDING_FACTOR = 1.08
# Azul blueprint de fundo
BG_COLOR = "#0b3a63"
# Cor da grade secundaria
GRID_MINOR_COLOR = "#2f5a85"
# Cor da grade principal
GRID_MAJOR_COLOR = "#4a7aab"
# Cor dos eixos cartesianos
AXIS_COLOR = "#7fa4c9"
# Cor dourada para o nome do comodo
LABEL_COLOR = "#f4c95d"


class Room:
    def __init__(self, name):
        self.name = name
        self.lines = []

    def edges(self):
        return [(ln["p1"], ln["p2"]) for ln in self.lines]

    def _ordered_cycle(self):
        # Ordena as paredes em um ciclo fechado e retorna os pontos em ordem
        edges = self.edges()
        if len(edges) < 3:
            return None, "aberto", "menos de 3 paredes"

        adj = defaultdict(list)
        for p1, p2 in edges:
            adj[p1].append(p2)
            adj[p2].append(p1)

        for p, neigh in adj.items():
            if len(neigh) != 2:
                return (None, "aberto", f"ponto ({p[0]:g}, {p[1]:g}) tem {len(neigh)} parede(s) conectada(s)")

        start = edges[0][0]
        order = []
        visited = set()
        prev = None
        current = start
        while True:
            order.append(current)
            visited.add(current)
            neighbors = adj[current]
            nxt = neighbors[0] if neighbors[0] != prev else neighbors[1]
            prev = current
            current = nxt
            if current == start:
                break
            if current in visited:
                return None, "aberto", "há um sub-laço que não passa por todas as paredes"
            if len(order) > len(adj) + 1:
                return None, "aberto", "estrutura inconsistente"

        if len(order) != len(adj):
            return None, "aberto", "existe mais de um grupo de paredes desconectado"

        return order, "fechado", ""

    def area_and_status(self):
        # Calcula a area e o status de fechamento do comodo
        order, status, detail = self._ordered_cycle()
        if status != "fechado":
            return 0.0, status, detail

        n = len(order)
        area2 = 0.0
        for i in range(n):
            x1, y1 = order[i]
            x2, y2 = order[(i + 1) % n]
            area2 += x1 * y2 - x2 * y1
        return abs(area2) / 2.0, "fechado", ""

    def area(self):
        return self.area_and_status()[0]

    def centroid(self):
        # Calcula o centro geometrico do comodo
        order, status, _ = self._ordered_cycle()
        if status != "fechado":
            return None

        n = len(order)
        signed_area = 0.0
        cx = 0.0
        cy = 0.0
        for i in range(n):
            x0, y0 = order[i]
            x1, y1 = order[(i + 1) % n]
            cross = x0 * y1 - x1 * y0
            signed_area += cross
            cx += (x0 + x1) * cross
            cy += (y0 + y1) * cross
        signed_area *= 0.5

        if abs(signed_area) < 1e-9:
            xs = [p[0] for p in order]
            ys = [p[1] for p in order]
            return (sum(xs) / n, sum(ys) / n)

        cx /= (6 * signed_area)
        cy /= (6 * signed_area)
        return (cx, cy)


def normalize_name(raw):
    return unicodedata.normalize("NFC", raw).strip()


class BlueprintApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Calculadora de Cômodos - Blueprint")
        self.root.configure(bg="#f0f0f0")

        self.rooms = {}
        self._resize_job = None
        self.scale = 22.0

        # Janela inicia ocupando o tamanho maximo util da tela
        self._maximize_window()

        main_frame = ttk.Frame(root, padding=8)
        main_frame.pack(fill="both", expand=True)

        canvas_frame = ttk.Frame(main_frame)
        canvas_frame.pack(side="left", fill="both", expand=True)

        self.canvas = tk.Canvas(canvas_frame, bg=BG_COLOR, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", self.on_canvas_resize)

        panel = ttk.Frame(main_frame, padding=(12, 0, 0, 0))
        panel.pack(side="right", fill="y")

        style = ttk.Style()
        style.configure("Header.TLabel", font=("Segoe UI", 11, "bold"))

        ttk.Label(panel, text="Nova Parede", style="Header.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))

        ttk.Label(panel, text="Cômodo:").grid(row=1, column=0, sticky="w")
        self.room_var = tk.StringVar()
        self.room_combo = ttk.Combobox(panel, textvariable=self.room_var, width=20)
        self.room_combo.grid(row=1, column=1, sticky="we", pady=2)

        ttk.Label(panel, text="Origem (x, y):").grid(row=2, column=0, sticky="w")
        origin_frame = ttk.Frame(panel)
        origin_frame.grid(row=2, column=1, sticky="w", pady=2)
        self.x1_var = tk.StringVar()
        self.y1_var = tk.StringVar()
        ttk.Entry(origin_frame, textvariable=self.x1_var, width=8).pack(side="left")
        ttk.Label(origin_frame, text=" , ").pack(side="left")
        ttk.Entry(origin_frame, textvariable=self.y1_var, width=8).pack(side="left")

        ttk.Label(panel, text="Fim (x, y):").grid(row=3, column=0, sticky="w")
        end_frame = ttk.Frame(panel)
        end_frame.grid(row=3, column=1, sticky="w", pady=2)
        self.x2_var = tk.StringVar()
        self.y2_var = tk.StringVar()
        ttk.Entry(end_frame, textvariable=self.x2_var, width=8).pack(side="left")
        ttk.Label(end_frame, text=" , ").pack(side="left")
        ttk.Entry(end_frame, textvariable=self.y2_var, width=8).pack(side="left")

        # Selecao de espessura e cor das paredes
        ttk.Label(panel, text="Espessura (px):").grid(row=4, column=0, sticky="w")
        self.thick_var = tk.StringVar(value="1")
        ttk.Entry(panel, textvariable=self.thick_var, width=8).grid(row=4, column=1, sticky="w", pady=2)

        ttk.Label(panel, text="Cor:").grid(row=5, column=0, sticky="w")
        color_frame = ttk.Frame(panel)
        color_frame.grid(row=5, column=1, sticky="w", pady=2)
        self.color_var = tk.StringVar(value="#ffffff")
        self.color_canvas = tk.Canvas(color_frame, width=20, height=20, bg=self.color_var.get(), highlightthickness=1)
        self.color_canvas.pack(side="left")
        self.color_canvas.bind("<Button-1>", lambda e: self.choose_color())
        ttk.Entry(color_frame, textvariable=self.color_var, width=9).pack(side="left", padx=4)

        ttk.Button(panel, text="Adicionar Parede", command=self.add_line).grid(row=6, column=0, columnspan=2, sticky="we", pady=(10, 4))
        ttk.Button(panel, text="Importar Arquivo (.txt/.csv)...", command=self.import_file).grid(row=7, column=0, columnspan=2, sticky="we", pady=(0, 4))
        ttk.Separator(panel, orient="horizontal").grid(row=8, column=0, columnspan=2, sticky="we", pady=8)
        ttk.Button(panel, text="Limpar Canvas", command=self.clear_canvas).grid(row=9, column=0, columnspan=2, sticky="we", pady=(0, 10))
        ttk.Label(panel, text="Cômodos", style="Header.TLabel").grid(row=10, column=0, columnspan=2, sticky="w")

        columns = ("nome", "area", "status")
        self.tree = ttk.Treeview(panel, columns=columns, show="headings", height=14)
        self.tree.heading("nome", text="Nome")
        self.tree.heading("area", text="Área (m²)")
        self.tree.heading("status", text="Status")
        self.tree.column("nome", width=120)
        self.tree.column("area", width=80, anchor="e")
        self.tree.column("status", width=200)
        self.tree.grid(row=11, column=0, columnspan=2, sticky="nsew", pady=(4, 0))
        self.tree.bind("<<TreeviewSelect>>", self.on_room_select)

        panel.rowconfigure(11, weight=1)
        panel.columnconfigure(1, weight=1)

    def choose_color(self):
        # Abre o seletor de cores nativo do sistema
        color = colorchooser.askcolor(initialcolor=self.color_var.get(), title="Escolha a cor da parede")
        if color[1]:
            self.color_var.set(color[1])
            self.color_canvas.config(bg=color[1])

    def _maximize_window(self):
        try:
            self.root.state("zoomed")
        except tk.TclError:
            try:
                self.root.attributes("-zoomed", True)
            except tk.TclError:
                sw = self.root.winfo_screenwidth()
                sh = self.root.winfo_screenheight()
                self.root.geometry(f"{sw}x{sh}+0+0")

    def on_canvas_resize(self, _event):
        if self._resize_job is not None:
            self.root.after_cancel(self._resize_job)
        self._resize_job = self.root.after(80, self._redraw_all)

    def _redraw_all(self):
        self._resize_job = None
        self.compute_scale()
        self.draw_grid()
        self.canvas.delete("linha")
        self.canvas.delete("label")
        self.canvas.delete("tooltip")

        wall_specs = []
        for room in self.rooms.values():
            for ln in room.lines:
                color = ln.get("color", "#ffffff")
                thick = ln.get("thickness", 1)
                wall_specs.append((ln["p1"], ln["p2"], color, thick))

        hit_ids = []
        for (x1, y1), (x2, y2), color, thick in wall_specs:
            p1 = self.to_canvas(x1, y1)
            p2 = self.to_canvas(x2, y2)
            hid = self.canvas.create_line(p1[0], p1[1], p2[0], p2[1], fill=BG_COLOR, width=thick + 8, tags="linha")
            hit_ids.append(hid)

        for ((x1, y1), (x2, y2), color, thick), hid in zip(wall_specs, hit_ids):
            p1 = self.to_canvas(x1, y1)
            p2 = self.to_canvas(x2, y2)
            length_m = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
            wid = self.canvas.create_line(p1[0], p1[1], p2[0], p2[1], fill=color, width=thick, tags="linha", capstyle="round")
            
            for item_id in (hid, wid):
                self.canvas.tag_bind(item_id, "<Enter>", lambda e, l=length_m: self.show_wall_tooltip(e, l))
                self.canvas.tag_bind(item_id, "<Motion>", lambda e, l=length_m: self.show_wall_tooltip(e, l))
                self.canvas.tag_bind(item_id, "<Leave>", lambda e: self.hide_wall_tooltip())

        for room in self.rooms.values():
            self.draw_room_label(room)

    def get_extent(self):
        max_x = 0.0
        max_y = 0.0
        for room in self.rooms.values():
            for ln in room.lines:
                for (x, y) in (ln["p1"], ln["p2"]):
                    max_x = max(max_x, x)
                    max_y = max(max_y, y)
        if max_x <= 0 and max_y <= 0:
            return DEFAULT_EXTENT_M, DEFAULT_EXTENT_M
        max_x = max(max_x, 1.0)
        max_y = max(max_y, 1.0)
        return max_x * PADDING_FACTOR, max_y * PADDING_FACTOR

    def compute_scale(self):
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        avail_w = max(w - 2 * MARGIN, 10)
        avail_h = max(h - 2 * MARGIN, 10)
        extent_x, extent_y = self.get_extent()
        scale = min(avail_w / extent_x, avail_h / extent_y)
        self.scale = max(MIN_SCALE, min(MAX_SCALE, scale))

    def draw_grid(self):
        self.canvas.delete("grid")
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w < 10 or h < 10:
            return

        max_x_m = int((w - 2 * MARGIN) // self.scale)
        max_y_m = int((h - 2 * MARGIN) // self.scale)

        # Espacamento da grade se ajusta dinamicamente
        if self.scale >= 15:
            major_step = 5
        elif self.scale >= 6:
            major_step = 10
        else:
            major_step = 20

        origin_px = self.to_canvas(0, 0)

        for m in range(0, max_x_m + 1):
            x_px = MARGIN + m * self.scale
            color = GRID_MAJOR_COLOR if m % major_step == 0 else GRID_MINOR_COLOR
            width = 1.0 if m % major_step == 0 else 0.5
            self.canvas.create_line(x_px, MARGIN, x_px, h - MARGIN, fill=color, width=width, tags="grid")

        for m in range(0, max_y_m + 1):
            y_px = h - MARGIN - m * self.scale
            color = GRID_MAJOR_COLOR if m % major_step == 0 else GRID_MINOR_COLOR
            width = 1.0 if m % major_step == 0 else 0.5
            self.canvas.create_line(MARGIN, y_px, w - MARGIN, y_px, fill=color, width=width, tags="grid")

        # Eixos em destaque discreto
        self.canvas.create_line(MARGIN, h - MARGIN, w - MARGIN, h - MARGIN, fill=AXIS_COLOR, width=1.6, tags="grid")
        self.canvas.create_line(MARGIN, MARGIN, MARGIN, h - MARGIN, fill=AXIS_COLOR, width=1.6, tags="grid")
        self.canvas.create_text(origin_px[0] - 14, origin_px[1] + 14, text="0,0", fill=AXIS_COLOR, font=("Consolas", 9), tags="grid", anchor="ne")
        self.canvas.tag_lower("grid")

    def to_canvas(self, x, y):
        h = self.canvas.winfo_height()
        px = MARGIN + x * self.scale
        py = h - MARGIN - y * self.scale
        return px, py

    def add_line(self):
        name = normalize_name(self.room_var.get())
        if not name:
            messagebox.showwarning("Cômodo obrigatório", "Informe o nome do cômodo.")
            return

        try:
            x1 = float(self.x1_var.get().replace(",", "."))
            y1 = float(self.y1_var.get().replace(",", "."))
            x2 = float(self.x2_var.get().replace(",", "."))
            y2 = float(self.y2_var.get().replace(",", "."))
        except ValueError:
            messagebox.showerror("Coordenadas inválidas", "Preencha origem e fim com números válidos.")
            return

        # Obtem a espessura atualizada da interface
        try:
            thickness = float(self.thick_var.get().replace(",", "."))
        except ValueError:
            thickness = 1

        color = self.color_var.get() or "#ffffff"

        if (x1, y1) == (x2, y2):
            messagebox.showerror("Linha inválida", "A origem e o fim da parede não podem ser iguais.")
            return

        room = self.rooms.get(name)
        if room is None:
            room = Room(name)
            self.rooms[name] = room

        room.lines.append({"p1": (x1, y1), "p2": (x2, y2), "color": color, "thickness": thickness})

        self._redraw_all()
        self.refresh_room_list()
        self.update_room_combo()
        self.room_var.set(name)

    def show_wall_tooltip(self, event, length_m):
        self.hide_wall_tooltip()
        x, y = event.x, event.y
        text_id = self.canvas.create_text(x + 16, y - 14, text=f"{length_m:.2f} m", fill="#1a1a1a", font=("Segoe UI", 9, "bold"), anchor="w", tags="tooltip")
        bbox = self.canvas.bbox(text_id)
        pad = 4
        rect_id = self.canvas.create_rectangle(bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad, fill="#fdf6e3", outline="#c9a227", tags="tooltip")
        self.canvas.tag_raise(text_id, rect_id)

    def hide_wall_tooltip(self):
        self.canvas.delete("tooltip")

    def draw_room_label(self, room):
        centroid = room.centroid()
        if centroid is None:
            return

        px, py = self.to_canvas(*centroid)

        xs = [p[0] for ln in room.lines for p in (ln["p1"], ln["p2"])]
        ys = [p[1] for ln in room.lines for p in (ln["p1"], ln["p2"])]

        max_w = max(10.0, abs((max(xs) - min(xs)) * self.scale) * 0.8)
        max_h = max(10.0, abs((max(ys) - min(ys)) * self.scale) * 0.8)

        # Ajusta dinamicamente a fonte e quebra de linhas para caber sem cortar palavras
        font_size = int(self.scale * 0.45)
        font_size = min(max(font_size, 8), 24)

        chosen_lines = [room.name]
        chosen_font = ("Segoe UI", font_size, "bold")

        for fs in range(font_size, 3, -1):
            f = tkfont.Font(family="Segoe UI", size=fs, weight="bold")
            lines = []
            words = room.name.split(' ')
            current_line = []
            possible = True

            for word in words:
                test_line = ' '.join(current_line + [word]) if current_line else word
                if f.measure(test_line) <= max_w:
                    current_line.append(word)
                else:
                    if current_line:
                        lines.append(' '.join(current_line))
                        current_line = [word]
                        if f.measure(word) > max_w:
                            possible = False
                            break
                    else:
                        possible = False
                        break
            if current_line:
                lines.append(' '.join(current_line))

            if possible:
                line_height = f.metrics("linespace")
                total_height = len(lines) * line_height
                if total_height <= max_h:
                    chosen_lines = lines
                    chosen_font = ("Segoe UI", fs, "bold")
                    break
        else:
            # Caso nao caiba de forma alguma, utiliza o tamanho minimo viavel
            f = tkfont.Font(family="Segoe UI", size=4, weight="bold")
            lines = []
            current_line = []
            for word in words:
                test_line = ' '.join(current_line + [word]) if current_line else word
                if f.measure(test_line) <= max_w:
                    current_line.append(word)
                else:
                    if current_line:
                        lines.append(' '.join(current_line))
                        current_line = [word]
                    else:
                        lines.append(word)
            if current_line:
                lines.append(' '.join(current_line))
            chosen_lines = lines
            chosen_font = ("Segoe UI", 4, "bold")

        final_text = "\n".join(chosen_lines)

        for dx, dy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            self.canvas.create_text(px + dx, py + dy, text=final_text, fill=BG_COLOR, font=chosen_font, width=max_w, justify="center", tags="label")
        self.canvas.create_text(px, py, text=final_text, fill=LABEL_COLOR, font=chosen_font, width=max_w, justify="center", tags="label")

    def import_file(self):
        path = filedialog.askopenfilename(title="Importar arquivo de paredes", filetypes=[("Texto/CSV", "*.txt *.csv"), ("Todos os arquivos", "*.*")])
        if not path:
            return

        if self.rooms:
            if not messagebox.askyesno("Importar arquivo", "Importar um novo arquivo vai apagar TODAS as paredes atuais.\nDeseja continuar?"):
                return

        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f, skipinitialspace=True)
                rows = [row for row in reader if any(cell.strip() for cell in row)]
        except OSError as exc:
            messagebox.showerror("Erro ao abrir arquivo", str(exc))
            return

        # Le as configuracoes atuais de espessura e cor definidas na interface para a importacao
        try:
            thickness = float(self.thick_var.get().replace(",", "."))
        except ValueError:
            thickness = 1
        color = self.color_var.get() or "#ffffff"

        self.rooms.clear()
        self.canvas.delete("linha")
        self.canvas.delete("label")
        self.room_var.set("")

        imported = 0
        errors = []

        for i, row in enumerate(rows, start=1):
            if len(row) < 5:
                if i == 1: continue
                errors.append(f"Linha {i}: esperado 5 colunas")
                continue

            name = normalize_name(row[0])
            try:
                x1 = float(row[1].strip().replace(",", "."))
                y1 = float(row[2].strip().replace(",", "."))
                x2 = float(row[3].strip().replace(",", "."))
                y2 = float(row[4].strip().replace(",", "."))
            except ValueError:
                if i == 1: continue
                errors.append(f"Linha {i}: coordenadas inválidas")
                continue

            if not name or (x1, y1) == (x2, y2):
                errors.append(f"Linha {i}: nome vazio ou origem igual ao fim")
                continue

            room = self.rooms.get(name)
            if room is None:
                room = Room(name)
                self.rooms[name] = room
            room.lines.append({"p1": (x1, y1), "p2": (x2, y2), "color": color, "thickness": thickness})
            imported += 1

        self._redraw_all()
        self.refresh_room_list()
        self.update_room_combo()

        msg = f"{imported} parede(s) importada(s) com sucesso."
        if errors:
            preview = "\n".join(errors[:10])
            if len(errors) > 10:
                preview += f"\n... e mais {len(errors) - 10} linha(s) com erro."
            messagebox.showwarning("Importação com avisos", f"{msg}\n\nIgnoradas:\n{preview}")
        else:
            messagebox.showinfo("Importação concluída", msg)

    def clear_canvas(self):
        if not self.rooms:
            return
        if not messagebox.askyesno("Limpar Canvas", "Isso apagará todas as paredes e cômodos. Continuar?"):
            return
        self.rooms.clear()
        self._redraw_all()
        self.refresh_room_list()
        self.update_room_combo()
        self.room_var.set("")

    def refresh_room_list(self):
        self.tree.delete(*self.tree.get_children())
        for name, room in sorted(self.rooms.items()):
            area, status, detail = room.area_and_status()
            status_text = "Fechado ✓" if status == "fechado" else (f"Aberto — {detail}" if detail else "Aberto")
            self.tree.insert("", "end", iid=name, values=(name, f"{area:.2f}", status_text))

    def update_room_combo(self):
        self.room_combo["values"] = sorted(self.rooms.keys())

    def on_room_select(self, _event):
        sel = self.tree.selection()
        if sel:
            self.room_var.set(sel[0])


def main():
    root = tk.Tk()
    app = BlueprintApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
