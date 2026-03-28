from __future__ import annotations

from history import HistoryStore, TranscriptEntry
from ui_theme import apply_theme


class HistoryWindow:
	def __init__(self, i18n, history_store: HistoryStore, hotkey_text: str) -> None:
		self.i18n = i18n
		self.history_store = history_store
		self.hotkey_text = hotkey_text

	def _format_entry(self, entry: TranscriptEntry) -> tuple[str, str, str]:
		backend = entry.backend_used or "-"
		text = entry.text.strip().replace("\n", " ")
		return entry.timestamp, backend, text

	def show(self) -> None:
		import tkinter as tk
		from tkinter import messagebox, ttk

		root = tk.Tk()
		apply_theme(root)
		root.title(self.i18n.t("history.title"))
		root.geometry("860x520")

		top = ttk.Frame(root, padding=10)
		top.pack(fill=tk.BOTH, expand=True)

		search_var = tk.StringVar()
		search_entry = ttk.Entry(top, textvariable=search_var)
		search_entry.pack(fill=tk.X, pady=(0, 10))

		columns = ("timestamp", "backend", "text")
		tree = ttk.Treeview(top, columns=columns, show="headings")
		tree.heading("timestamp", text="Timestamp")
		tree.heading("backend", text="Backend")
		tree.heading("text", text="Text")
		tree.column("timestamp", width=160, anchor=tk.W)
		tree.column("backend", width=130, anchor=tk.W)
		tree.column("text", width=520, anchor=tk.W)
		tree.pack(fill=tk.BOTH, expand=True)
		item_texts: dict[str, str] = {}

		button_row = ttk.Frame(top)
		button_row.pack(fill=tk.X, pady=(10, 0))

		def refresh() -> None:
			query = search_var.get().strip()
			if query:
				entries = self.history_store.search(query)
			else:
				entries = self.history_store.list_all()

			tree.delete(*tree.get_children())
			item_texts.clear()
			if not entries:
				tree.insert("", tk.END, values=("", "", self.i18n.t("history.empty", hotkey=self.hotkey_text)))
				return

			for entry in entries:
				iid = tree.insert("", tk.END, values=self._format_entry(entry))
				item_texts[str(iid)] = entry.text

		def copy_to_clipboard(text: str) -> None:
			root.clipboard_clear()
			root.clipboard_append(text)
			root.update()

		def selected_texts() -> list[str]:
			selected = []
			for iid in tree.selection():
				text = item_texts.get(str(iid), "").strip()
				if text:
					selected.append(text)
			return selected

		def copy_selected() -> None:
			texts = selected_texts()
			if not texts:
				messagebox.showinfo("Presto", self.i18n.t("history.copy.none_selected"), parent=root)
				return
			copy_to_clipboard("\n\n".join(texts))
			messagebox.showinfo("Presto", self.i18n.t("history.copy.done", count=len(texts)), parent=root)

		def copy_all() -> None:
			texts = []
			for iid in tree.get_children():
				text = item_texts.get(str(iid), "").strip()
				if text:
					texts.append(text)
			if not texts:
				messagebox.showinfo("Presto", self.i18n.t("history.empty", hotkey=self.hotkey_text), parent=root)
				return
			copy_to_clipboard("\n\n".join(texts))
			messagebox.showinfo("Presto", self.i18n.t("history.copy.done", count=len(texts)), parent=root)

		def on_copy_shortcut(_event):  # noqa: ANN001
			copy_selected()
			return "break"

		def on_clear() -> None:
			if not messagebox.askyesno(
				self.i18n.t("settings.history.btn.clear"),
				self.i18n.t("settings.history.clear.confirm"),
				parent=root,
			):
				return
			self.history_store.clear_all()
			refresh()

		ttk.Button(
			button_row,
			text=self.i18n.t("history.btn.copy_selected"),
			command=copy_selected,
		).pack(side=tk.LEFT)
		ttk.Button(
			button_row,
			text=self.i18n.t("history.btn.copy_all"),
			command=copy_all,
		).pack(side=tk.LEFT, padx=(8, 0))
		ttk.Button(
			button_row,
			text=self.i18n.t("history.btn.clear"),
			style="Danger.TButton",
			command=on_clear,
		).pack(side=tk.LEFT)
		ttk.Button(
			button_row,
			text=self.i18n.t("history.btn.close"),
			style="Primary.TButton",
			command=root.destroy,
		).pack(side=tk.RIGHT)

		tree.bind("<Control-c>", on_copy_shortcut)
		tree.bind("<Double-1>", lambda _event: copy_selected())

		search_var.trace_add("write", lambda *_: refresh())
		refresh()
		root.mainloop()

