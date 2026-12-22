"""Shared figure styles; keep method colors stable across manuscript sections."""

from manuscript_fonts import FONT_FAMILY, register_fonts

FONT_PROVENANCE = register_fonts()

WIDTH_IN = 6.5  # journal column text width
TIME_LABEL_MS = "Total time (ms)"
TIME_LABEL_S = "Total time (s)"
TIME_LABEL_S_LOG = "Total time (s, log scale)"

METHODS = {
    "ladder": {"label": "Ladder", "color": "#23618A", "marker": "o", "linestyle": "-", "legend_weight": "bold"},
    "pblib": {"label": "DE", "color": "#AD641F", "marker": "s", "linestyle": "--"},
    "classic": {"label": "Classic", "color": "#575F67", "marker": "^", "linestyle": "-."},
    "haddock": {"label": "HADDOCK", "color": "#247E74", "marker": "D", "linestyle": ":"},
    "cplex_cp": {"label": "CPLEX-CP", "color": "#7463A6", "marker": "v", "linestyle": "--"},
    "picat": {"label": "Picat-CP", "color": "#8C4D52", "marker": "P", "linestyle": "-."},
    "gurobi": {"label": "Gurobi", "color": "#6E7732", "marker": "X", "linestyle": ":"},
    "cplex_mip": {"label": "CPLEX-MIP", "color": "#A65E88", "marker": "h", "linestyle": "-"},
}

CLASSES = {
    1: {"label": "C-I", "color": "#264C72", "marker": "o", "offset": -1.6},
    2: {"label": "C-II", "color": "#A44F16", "marker": "s", "offset": 0.0},
    3: {"label": "C-III", "color": "#1B766E", "marker": "^", "offset": 1.6},
}

HORIZONS = (40, 50, 60, 70, 80)
HORIZON_MARKERS = dict(zip(HORIZONS, ("o", "s", "^", "D", "X")))
HORIZON_OFFSETS = dict(zip(HORIZONS, (-0.32, -0.16, 0.0, 0.16, 0.32)))

LINE_LAYOUT = {"left": 0.105, "right": 0.985, "bottom": 0.18, "top": 0.91, "wspace": 0.12}


def method_legend(ax, handles):
    """Place the common method legend in unused space above the C-I data."""
    order = [0, 2, 4, 6, 1, 3, 5, 7]  # row-major method order in two columns
    legend = ax.legend(handles=[handles[i] for i in order], loc="upper left",
                       bbox_to_anchor=(0.01, 0.995), ncol=2, fontsize=8.2,
                       handlelength=1.5, columnspacing=0.55, handletextpad=0.4,
                       labelspacing=0.18, borderaxespad=0.15, borderpad=0.3,
                       frameon=False)
    for text in legend.get_texts():
        if text.get_text() == METHODS["ladder"]["label"]:
            text.set_fontweight(METHODS["ladder"]["legend_weight"])
    ax.figure.canvas.draw()
    bbox = legend.get_window_extent()
    panel = ax.get_window_extent()
    highest_point = max(ax.transData.transform((x, y))[1]
                        for line in handles for x, y in zip(line.get_xdata(), line.get_ydata()))
    if not (panel.x0 <= bbox.x0 and bbox.x1 <= panel.x1 and bbox.y1 <= panel.y1):
        raise ValueError("Method legend extends outside C-I")
    if bbox.y0 <= highest_point + 4:
        raise ValueError("Method legend overlaps the C-I data")
    return legend

STYLE = {
    "font.family": "serif",
    "font.serif": [FONT_PROVENANCE["family"], "DejaVu Serif"],
    "mathtext.fontset": "cm",
    "font.size": 8.5,
    "axes.titlesize": 9.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 9,
    "axes.labelweight": "bold",
    "axes.linewidth": 0.65,
    "axes.edgecolor": "#87909A",
    "axes.labelcolor": "#252A30",
    "text.color": "#252A30",
    "xtick.color": "#444C55",
    "ytick.color": "#444C55",
    "xtick.labelsize": 7.8,
    "ytick.labelsize": 7.8,
    "xtick.major.size": 3,
    "ytick.major.size": 3,
    "legend.fontsize": 8.2,
    "legend.frameon": False,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.facecolor": "white",
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "svg.fonttype": "path",
    "svg.hashsalt": "sequence-among-single-nurse-one-prototype",
}
