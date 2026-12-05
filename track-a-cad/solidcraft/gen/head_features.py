"""Head features shared by gen_shell.py (P08 bosses) and gen_head.py (head parts): one definition of every pivot,
axis and boss, all from config. Stage 1 (D47): no head bosses yet; the hooks return nothing."""


def shell_params():
    return ["print.line_width", "shell.boss_pad", "shell.boss_pad_fillet"]


def shell_derived(SM, C):
    return []


def shell_adds(C):
    return []


def shell_add_bodies(C):
    return []


def shell_after_trim(C):
    return []


def shell_cuts(C):
    return []


def skin_allow(C, target):
    return []


def shell_checks(C):
    return []


def shell_gaps(C):
    return []


def shell_head(C):
    """Spec of the mesh checks sc_build runs on the P08 export (tools/cad/head_checks.py)."""
    return {"kind": "shell", "wall_min": "print.line_width*4", "pad_min": "shell.boss_pad",
            "overhang_max_deg": "print.overhang_max_deg", "bosses": []}
