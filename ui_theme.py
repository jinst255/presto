from __future__ import annotations


def _font_stack() -> tuple[str, int]:
	# DejaVu Sans is available on most Linux desktops and keeps the UI readable.
	return ("DejaVu Sans", 10)


PALETTE = {
	"bg": "#F2F6F5",
	"surface": "#FFFFFF",
	"surface_alt": "#E5EFED",
	"border": "#C7D6D2",
	"text": "#132224",
	"muted": "#4B6166",
	"primary": "#0F766E",
	"primary_hover": "#0B5E58",
	"danger": "#B42318",
	"danger_hover": "#8F1D14",
	"warning": "#92400E",
	"selection": "#CFE7E3",
}


def apply_theme(root) -> None:
	import tkinter as tk
	from tkinter import ttk

	style = ttk.Style(root)
	try:
		style.theme_use("clam")
	except tk.TclError:
		pass

	root.configure(bg=PALETTE["bg"])
	font = _font_stack()

	style.configure(".", background=PALETTE["bg"], foreground=PALETTE["text"], font=font)
	style.configure("TFrame", background=PALETTE["bg"])
	style.configure("Card.TFrame", background=PALETTE["surface"])

	style.configure("TLabel", background=PALETTE["bg"], foreground=PALETTE["text"], font=font)
	style.configure("Card.TLabel", background=PALETTE["surface"], foreground=PALETTE["text"], font=font)
	style.configure(
		"Title.TLabel",
		background=PALETTE["surface"],
		foreground=PALETTE["text"],
		font=(font[0], 14, "bold"),
	)
	style.configure("Step.TLabel", background=PALETTE["surface"], foreground=PALETTE["muted"], font=(font[0], 9))
	style.configure("Muted.TLabel", background=PALETTE["surface"], foreground=PALETTE["muted"], font=font)
	style.configure("Warning.TLabel", background=PALETTE["surface"], foreground=PALETTE["warning"], font=font)

	style.configure(
		"TLabelframe",
		background=PALETTE["bg"],
		bordercolor=PALETTE["border"],
		relief="solid",
	)
	style.configure(
		"TLabelframe.Label",
		background=PALETTE["bg"],
		foreground=PALETTE["muted"],
		font=(font[0], 10, "bold"),
	)

	style.configure(
		"TEntry",
		fieldbackground=PALETTE["surface"],
		foreground=PALETTE["text"],
		insertcolor=PALETTE["text"],
		bordercolor=PALETTE["border"],
	)
	style.configure(
		"TCombobox",
		fieldbackground=PALETTE["surface"],
		foreground=PALETTE["text"],
		bordercolor=PALETTE["border"],
		selectforeground=PALETTE["text"],
		selectbackground=PALETTE["selection"],
	)
	style.map(
		"TCombobox",
		fieldbackground=[("readonly", PALETTE["surface"]), ("!readonly", PALETTE["surface"])],
		foreground=[("readonly", PALETTE["text"]), ("!readonly", PALETTE["text"])],
		selectforeground=[("readonly", PALETTE["text"])],
		selectbackground=[("readonly", PALETTE["selection"])],
	)

	style.configure(
		"TCheckbutton",
		background=PALETTE["bg"],
		foreground=PALETTE["text"],
	)
	style.configure(
		"TRadiobutton",
		background=PALETTE["bg"],
		foreground=PALETTE["text"],
	)

	style.configure(
		"TButton",
		background=PALETTE["surface_alt"],
		foreground=PALETTE["text"],
		bordercolor=PALETTE["border"],
		padding=(10, 6),
	)
	style.map(
		"TButton",
		background=[("active", "#DAE7E4"), ("pressed", "#CCDCD8")],
	)

	style.configure(
		"Primary.TButton",
		background=PALETTE["primary"],
		foreground="#FFFFFF",
		bordercolor=PALETTE["primary"],
	)
	style.map(
		"Primary.TButton",
		background=[("active", PALETTE["primary_hover"]), ("pressed", "#084742")],
		foreground=[("active", "#FFFFFF"), ("pressed", "#FFFFFF")],
	)

	style.configure(
		"Danger.TButton",
		background=PALETTE["danger"],
		foreground="#FFFFFF",
		bordercolor=PALETTE["danger"],
	)
	style.map(
		"Danger.TButton",
		background=[("active", PALETTE["danger_hover"]), ("pressed", "#701710")],
		foreground=[("active", "#FFFFFF"), ("pressed", "#FFFFFF")],
	)

	style.configure("TNotebook", background=PALETTE["bg"], borderwidth=0)
	style.configure(
		"TNotebook.Tab",
		background=PALETTE["surface_alt"],
		foreground=PALETTE["muted"],
		padding=(12, 7),
	)
	style.map(
		"TNotebook.Tab",
		background=[("selected", PALETTE["surface"]), ("active", "#D6E6E3")],
		foreground=[("selected", PALETTE["text"]), ("active", PALETTE["text"])],
	)

	style.configure(
		"Treeview",
		background=PALETTE["surface"],
		fieldbackground=PALETTE["surface"],
		foreground=PALETTE["text"],
		rowheight=24,
	)
	style.configure(
		"Treeview.Heading",
		background=PALETTE["surface_alt"],
		foreground=PALETTE["text"],
		font=(font[0], 10, "bold"),
	)
	style.map(
		"Treeview",
		background=[("selected", PALETTE["selection"])],
		foreground=[("selected", PALETTE["text"])],
	)

	style.configure(
		"Horizontal.TProgressbar",
		background=PALETTE["primary"],
		troughcolor=PALETTE["surface_alt"],
		bordercolor=PALETTE["border"],
	)
