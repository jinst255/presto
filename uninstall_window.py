from __future__ import annotations

from ui_theme import apply_theme


def show_uninstall_dialog(i18n) -> tuple[bool, bool, bool] | None:
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:
        return None

    result: tuple[bool, bool, bool] | None = None

    root = tk.Tk()
    apply_theme(root)
    root.title(i18n.t("uninstall.title"))
    root.geometry("560x360")

    frame = ttk.Frame(root, padding=12)
    frame.pack(fill=tk.BOTH, expand=True)

    ttk.Label(frame, text=i18n.t("uninstall.body"), wraplength=520, justify=tk.LEFT).pack(anchor=tk.W)

    cfg_var = tk.BooleanVar(value=True)
    hist_var = tk.BooleanVar(value=True)
    models_var = tk.BooleanVar(value=False)

    ttk.Checkbutton(frame, text=i18n.t("uninstall.option.config"), variable=cfg_var).pack(anchor=tk.W, pady=(12, 2))
    ttk.Checkbutton(frame, text=i18n.t("uninstall.option.history"), variable=hist_var).pack(anchor=tk.W, pady=2)
    ttk.Checkbutton(
        frame,
        text=i18n.t("uninstall.option.models", size="large models"),
        variable=models_var,
    ).pack(anchor=tk.W, pady=2)

    ttk.Label(frame, text=i18n.t("uninstall.warning")).pack(anchor=tk.W, pady=(10, 0))

    buttons = ttk.Frame(frame)
    buttons.pack(fill=tk.X, pady=(16, 0))

    def cancel() -> None:
        root.destroy()

    def confirm() -> None:
        nonlocal result
        result = (cfg_var.get(), hist_var.get(), models_var.get())
        root.destroy()

    ttk.Button(buttons, text=i18n.t("uninstall.btn.cancel"), command=cancel).pack(side=tk.RIGHT)
    ttk.Button(buttons, text=i18n.t("uninstall.btn.confirm"), style="Danger.TButton", command=confirm).pack(side=tk.RIGHT, padx=(0, 8))

    root.mainloop()
    return result
