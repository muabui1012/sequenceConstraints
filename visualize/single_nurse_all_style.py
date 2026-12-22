"""Fixed AllSAT configurations; preserve colors of the eight method families."""

from theme import METHODS

ALL_METHODS = {
    "ladder_tab": {**METHODS["ladder"], "label": "Ladder (Tab)", "marker": "o", "linestyle": "-"},
    "ladder_bc": {**METHODS["ladder"], "label": "Ladder (BC)", "marker": "s", "linestyle": "--"},
    "pblib": {**METHODS["pblib"], "label": "DE (Tab)", "linestyle": "-"},
    "pblib_bc": {**METHODS["pblib"], "label": "DE (BC)", "marker": "D", "linestyle": "--"},
    **{key: value for key, value in METHODS.items() if key not in {"ladder", "pblib"}},
}


def method_legend(ax, handles, timeout_handle):
    handles = [*handles, timeout_handle]
    order = list(range(0, len(handles), 2)) + list(range(1, len(handles), 2))
    legend = ax.legend(handles=[handles[i] for i in order], loc="upper left",
                       bbox_to_anchor=(0.005, 0.995), ncol=2, fontsize=7.6,
                       handlelength=1.25, columnspacing=0.35, handletextpad=0.35,
                       labelspacing=0.2, borderaxespad=0.15, borderpad=0.25,
                       frameon=False)
    for text in legend.get_texts():
        if text.get_text().startswith("Ladder"):
            text.set_fontweight("bold")
    ax.figure.canvas.draw()
    box, panel = legend.get_window_extent(), ax.get_window_extent()
    highest = max(ax.transData.transform((x, y))[1]
                  for line in handles[:-1] for x, y in zip(line.get_xdata(), line.get_ydata()))
    if not (panel.x0 <= box.x0 and box.x1 <= panel.x1 and box.y1 <= panel.y1 and box.y0 > highest + 4):
        raise ValueError("AllSAT legend does not fit above the C-I data")
    return legend
