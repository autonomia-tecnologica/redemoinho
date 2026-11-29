#!/usr/bin/env python3
"""GUI (PySide6) pra triagem dos clusters de rosto gerados por indexer.py.

Fluxo:
1. Aba "Rostos" — **fila**: aparece um rosto por vez e você clica num dos
   quatro botões: **Eu**, **Esposa**, **Apreço** (gente que você quer manter)
   ou **Ignora** (junk: rosto de jogo, banner, etc.). Clicou, avança sozinho.
   Por padrão só entra na fila quem ainda não foi marcado.
2. Aba "Resumo" — o que ficou em cada marcação, e ver/mover pra lixeira as
   fotos de um cluster.

Nada é apagado de vez: tudo vai pra uma lixeira local pra você confirmar depois.
"""
import shutil
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import db

WORKDIR = Path("/home/fulano/TEMP/google-photos-solo")
THUMB_SIZE = 140
MAX_FACES_SHOWN = 300
COL_COUNT = 6

# As marcações da triagem. "Apreço" = gente que o Fulano Exemplo quer manter; "Ignora" =
# lixo (rosto de jogo, banner, etc.). A ordem aqui é a dos botões.
ROLES = (
    ("eu", "Eu"),
    ("esposa", "Esposa"),
    ("apreco", "Apreço"),
    ("tantofaz", "Tanto faz"),
    ("remover", "Remover"),
)
ROLE_LABEL = {key: txt.upper() for key, txt in ROLES}


def cluster_label(cluster_id, name, role, count):
    prefix = f"[{ROLE_LABEL[role]}] " if role in ROLE_LABEL else ""
    label = name or f"Desconhecido #{cluster_id}"
    return f"{prefix}{label}  ({count} foto(s))"


def trash_move(paths):
    trash_dir = WORKDIR / "lixeira_local"
    trash_dir.mkdir(parents=True, exist_ok=True)
    moved = 0
    for path in paths:
        src = Path(path)
        dst = trash_dir / src.name
        n = 1
        while dst.exists():
            dst = trash_dir / f"{src.stem}_{n}{src.suffix}"
            n += 1
        try:
            shutil.move(str(src), str(dst))
            moved += 1
        except OSError as e:
            print(f"erro movendo {src}: {e}", file=sys.stderr)
    return moved, trash_dir


class PhotoReviewDialog(QDialog):
    """Grid com checkbox pra revisar e mover fotos pra lixeira local.
    Recebe uma lista de (image_id, path) já filtrada pelo chamador."""

    def __init__(self, title, rows, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(900, 650)
        self.checkboxes = []

        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        select_all_cb = QCheckBox("Selecionar todas")
        select_all_cb.stateChanged.connect(self.toggle_all)
        top.addWidget(select_all_cb)
        top.addStretch()
        top.addWidget(QLabel(f"{len(rows)} foto(s)"))
        layout.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        scroll.setWidget(grid_widget)
        layout.addWidget(scroll)

        move_btn = QPushButton("Mover selecionadas pra lixeira local")
        move_btn.clicked.connect(self.move_selected)
        layout.addWidget(move_btn)

        col_count = 5
        for idx, (_image_id, path) in enumerate(rows):
            pixmap = QPixmap(path)
            if pixmap.isNull():
                continue
            pixmap = pixmap.scaled(THUMB_SIZE, THUMB_SIZE, Qt.KeepAspectRatio, Qt.SmoothTransformation)

            cell = QWidget()
            cell_layout = QVBoxLayout(cell)
            img_label = QLabel()
            img_label.setPixmap(pixmap)
            img_label.setToolTip(path)
            img_label.mouseDoubleClickEvent = lambda e, p=path: subprocess.Popen(["xdg-open", p])
            cb = QCheckBox(Path(path).name[:18])
            cb.path = path
            self.checkboxes.append(cb)
            cell_layout.addWidget(img_label)
            cell_layout.addWidget(cb)
            grid.addWidget(cell, idx // col_count, idx % col_count)

    def toggle_all(self, state):
        checked = state != 0
        for cb in self.checkboxes:
            cb.setChecked(checked)

    def move_selected(self):
        selected = [cb.path for cb in self.checkboxes if cb.isChecked()]
        if not selected:
            QMessageBox.information(self, "Nada selecionado", "Marque pelo menos uma foto.")
            return
        confirm = QMessageBox.question(
            self, "Confirmar",
            f"Mover {len(selected)} foto(s) pra lixeira local? (não apaga de vez)",
        )
        if confirm != QMessageBox.Yes:
            return
        moved, trash_dir = trash_move(selected)
        QMessageBox.information(self, "Feito", f"{moved} foto(s) movida(s) pra {trash_dir}")
        self.accept()


class ImageViewer(QDialog):
    """Abre a foto inteira numa janela — pra entender o contexto do rosto
    antes de triar (duplo-clique no rosto)."""

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.setWindowTitle(Path(path).name)
        self.resize(1000, 760)
        layout = QVBoxLayout(self)
        label = QLabel()
        label.setAlignment(Qt.AlignCenter)
        pixmap = QPixmap(path)
        if pixmap.isNull():
            label.setText("não consegui abrir a imagem")
        else:
            label.setPixmap(pixmap.scaled(980, 720, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(label)
        layout.addWidget(scroll)


class FacesTab(QWidget):
    """Fila de triagem: um rosto por vez, quatro botões. Clicou, avançou."""

    def __init__(self, conn):
        super().__init__()
        self.conn = conn
        self.queue = []
        self.pos = 0

        layout = QVBoxLayout(self)
        self.progress = QLabel()
        layout.addWidget(self.progress)

        self.title_label = QLabel()
        self.title_label.setWordWrap(True)
        layout.addWidget(self.title_label)

        name_row = QHBoxLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Nome (opcional)")
        save_btn = QPushButton("Salvar nome")
        save_btn.clicked.connect(self.save_name)
        name_row.addWidget(self.name_edit)
        name_row.addWidget(save_btn)
        layout.addLayout(name_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        grid_widget = QWidget()
        self.faces_grid = QGridLayout(grid_widget)
        scroll.setWidget(grid_widget)
        layout.addWidget(scroll, 1)

        btn_row = QHBoxLayout()
        for key, txt in ROLES:
            btn = QPushButton(txt)
            btn.setMinimumHeight(48)
            btn.clicked.connect(lambda _=False, k=key: self.mark(k))
            btn_row.addWidget(btn)
        layout.addLayout(btn_row)

        nav_row = QHBoxLayout()
        back_btn = QPushButton("← Voltar")
        back_btn.clicked.connect(self.back)
        skip_btn = QPushButton("Pular →")
        skip_btn.clicked.connect(self.skip)
        self.include_marked = QCheckBox("incluir já marcados")
        self.include_marked.stateChanged.connect(self.rebuild_queue)
        nav_row.addWidget(back_btn)
        nav_row.addWidget(skip_btn)
        nav_row.addStretch()
        nav_row.addWidget(self.include_marked)
        layout.addLayout(nav_row)

        self.rebuild_queue()

    def rebuild_queue(self, *_):
        where = "" if self.include_marked.isChecked() else "WHERE role IS NULL"
        self.queue = [r[0] for r in self.conn.execute(
            f"SELECT id FROM clusters {where} ORDER BY face_count DESC").fetchall()]
        self.pos = 0
        self.show_current()

    def current_id(self):
        if 0 <= self.pos < len(self.queue):
            return self.queue[self.pos]
        return None

    def clear_faces_grid(self):
        """Esvazia o grid de verdade.

        Só ``setParent(None)`` deixa o QGridLayout com itens apontando pra
        widgets que o Python já libertou; no reload seguinte o
        ``itemAt().widget()`` dereferencia memória liberta e a heap estoura
        (double free). ``takeAt`` tira o item do layout e ``deleteLater`` mata
        o widget com segurança."""
        while self.faces_grid.count():
            item = self.faces_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    def show_current(self):
        self.clear_faces_grid()
        cid = self.current_id()
        if cid is None:
            self.progress.setText(f"Fila concluída — {len(self.queue)} rostos.")
            self.title_label.setText("Nada mais na fila. 🎉")
            self.name_edit.setText("")
            return
        self.progress.setText(
            f"Rosto {self.pos + 1} de {len(self.queue)}  ·  {len(self.queue) - self.pos} restam"
        )
        name, role, count = self.conn.execute(
            "SELECT name, role, face_count FROM clusters WHERE id=?", (cid,)
        ).fetchone()
        self.name_edit.setText(name or "")
        self.title_label.setText(cluster_label(cid, name, role, count))
        rows = self.conn.execute(
            "SELECT f.thumb_path, i.path FROM faces f JOIN images i ON i.id = f.image_id "
            "WHERE f.cluster_id = ? AND f.thumb_path IS NOT NULL LIMIT ?",
            (cid, MAX_FACES_SHOWN),
        ).fetchall()
        for idx, (thumb_path, image_path) in enumerate(rows):
            if not Path(thumb_path).exists():
                continue
            label = QLabel()
            label.setPixmap(QPixmap(thumb_path))
            label.setToolTip(f"{image_path}\n(duplo-clique abre a foto inteira)")
            label.mouseDoubleClickEvent = lambda _e, p=image_path: ImageViewer(p, self).exec()
            self.faces_grid.addWidget(label, idx // COL_COUNT, idx % COL_COUNT)

    def mark(self, role):
        cid = self.current_id()
        if cid is None:
            return
        # Um rosto só pode ser Eu ou Esposa: limpa a marcação anterior.
        if role in ("eu", "esposa"):
            self.conn.execute("UPDATE clusters SET role=NULL WHERE role=?", (role,))
        self.conn.execute("UPDATE clusters SET role=? WHERE id=?", (role, cid))
        self.conn.commit()
        self.pos += 1
        self.show_current()

    def back(self):
        if self.pos > 0:
            self.pos -= 1
            self.show_current()

    def skip(self):
        if self.pos < len(self.queue):
            self.pos += 1
            self.show_current()

    def save_name(self):
        cid = self.current_id()
        if cid is None:
            return
        self.conn.execute(
            "UPDATE clusters SET name=? WHERE id=?",
            (self.name_edit.text().strip() or None, cid),
        )
        self.conn.commit()
        self.show_current()


class SummaryTab(QWidget):
    """Resumo por marcação + ver/mover pra lixeira as fotos de um cluster."""

    def __init__(self, conn):
        super().__init__()
        self.conn = conn
        layout = QVBoxLayout(self)

        self.summary_label = QLabel()
        self.summary_label.setWordWrap(True)
        layout.addWidget(self.summary_label)

        refresh_btn = QPushButton("Atualizar")
        refresh_btn.clicked.connect(self.reload)
        layout.addWidget(refresh_btn)

        layout.addWidget(QLabel("Clusters por marcação:"))
        self.cluster_list = QListWidget()
        self.cluster_list.itemDoubleClicked.connect(self.view_cluster)
        layout.addWidget(self.cluster_list)

        view_btn = QPushButton("Ver fotos do cluster (e mover pra lixeira)")
        view_btn.clicked.connect(self.view_cluster)
        layout.addWidget(view_btn)

        self.reload()

    def reload(self):
        by = {r: n for r, n in self.conn.execute(
            "SELECT role, COUNT(*) FROM clusters GROUP BY role").fetchall()}
        total = self.conn.execute("SELECT COUNT(*) FROM clusters").fetchone()[0]
        nimg = self.conn.execute("SELECT COUNT(*) FROM images").fetchone()[0]
        parts = "  ·  ".join(f"{txt}: {by.get(key, 0)}" for key, txt in ROLES)
        self.summary_label.setText(
            f"{total} clusters · {nimg} fotos indexadas\n"
            f"{parts}  ·  sem marcação: {by.get(None, 0)}"
        )
        self.cluster_list.clear()
        order = "CASE role " + " ".join(
            f"WHEN '{key}' THEN {i}" for i, (key, _) in enumerate(ROLES)
        ) + " ELSE 99 END"
        rows = self.conn.execute(
            f"SELECT id, name, role, face_count FROM clusters ORDER BY {order}, face_count DESC"
        ).fetchall()
        for cluster_id, name, role, count in rows:
            item = QListWidgetItem(cluster_label(cluster_id, name, role, count))
            item.setData(Qt.UserRole, cluster_id)
            self.cluster_list.addItem(item)

    def view_cluster(self):
        item = self.cluster_list.currentItem()
        if item is None:
            QMessageBox.information(self, "Nada selecionado", "Escolha um cluster na lista.")
            return
        cluster_id = item.data(Qt.UserRole)
        rows = self.conn.execute(
            "SELECT i.id, i.path FROM images i JOIN faces f ON f.image_id = i.id "
            "WHERE f.cluster_id = ?",
            (cluster_id,),
        ).fetchall()
        dialog = PhotoReviewDialog(f"Fotos — {item.text()}", rows, self)
        dialog.exec()
        self.reload()


class MainWindow(QMainWindow):
    def __init__(self, conn):
        super().__init__()
        self.setWindowTitle("google-photos-solo")
        self.resize(1150, 750)
        tabs = QTabWidget()
        tabs.addTab(FacesTab(conn), "Rostos")
        tabs.addTab(SummaryTab(conn), "Resumo")
        self.setCentralWidget(tabs)


def main():
    conn = db.connect(WORKDIR / "faces.db")
    app = QApplication(sys.argv)
    window = MainWindow(conn)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
