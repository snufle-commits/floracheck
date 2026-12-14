"""Рисунки для отчёта: архитектура, конвейер, статусы, результаты оценки."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

plt.rcParams["font.family"] = "Times New Roman"
plt.rcParams["font.size"] = 12
OUT = "fig/"

INK = "#222222"
FILL_AI = "#e8f1ea"
FILL = "#f4f4f4"
FILL_EXT = "#fbf3e4"


def box(ax, x, y, w, h, text, fill=FILL, bold=False, fs=11):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fill, ec=INK, lw=1.1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", wrap=True)


def arrow(ax, x1, y1, x2, y2, text=None, both=False, off=(0, 0.12)):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="<|-|>" if both else "-|>", color=INK, lw=1.1,
                                shrinkA=0, shrinkB=0))
    if text:
        ax.text((x1 + x2) / 2 + off[0], (y1 + y2) / 2 + off[1], text, ha="center", va="bottom",
                fontsize=9.5, style="italic")


def canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


# --- Рисунок: архитектура ---------------------------------------------------------
fig, ax = canvas(10, 6.4)
box(ax, 0.2, 4.9, 2.0, 1.0, "Флорист\n(Telegram)", FILL_EXT)
box(ax, 0.2, 2.9, 2.0, 1.0, "Менеджер,\nадминистратор\n(браузер)", FILL_EXT)
box(ax, 0.2, 0.6, 2.0, 1.1, "Qwen 3 через\nOllama (локально)", FILL_AI)

box(ax, 3.1, 4.6, 3.0, 1.5, "Сервис bot\naiogram 3\nservice.py: речь → черновик\n→ правки → счёт")
box(ax, 3.1, 2.6, 2.2, 1.5, "Сервис web\naiohttp: панель,\nдоска, API,\nвход по JWT")
box(ax, 3.1, 0.5, 3.0, 1.3, "PostgreSQL 17 (db)\nзаказы, история статусов,\nсотрудники, токены")

box(ax, 7.1, 5.1, 2.7, 1.0, "Whisper small\n(faster-whisper, локально)", FILL_AI)
box(ax, 7.1, 3.75, 2.7, 1.0, "Claude (Anthropic API)\nили правила (офлайн)", FILL_AI)
box(ax, 7.1, 2.4, 2.7, 1.0, "PDF-счёт (ReportLab)\n+ Kaspi QR", FILL)
box(ax, 7.1, 0.6, 2.7, 1.0, "Клиент\n(WhatsApp, Kaspi)", FILL_EXT)

arrow(ax, 2.2, 5.4, 3.1, 5.4, "голос, текст", both=True)
arrow(ax, 2.2, 3.4, 3.1, 3.4, "HTTP", both=True)
arrow(ax, 6.1, 5.6, 7.1, 5.6)
arrow(ax, 6.1, 5.0, 7.1, 4.25)
arrow(ax, 6.1, 4.75, 7.1, 2.9)
arrow(ax, 8.45, 2.4, 8.45, 1.6)
ax.text(8.55, 2.0, "счёт, ссылка wa.me", fontsize=9.5, style="italic", va="center")
arrow(ax, 3.1, 2.75, 2.2, 1.3)
ax.text(2.0, 2.15, "сводка\nпоказателей", fontsize=9.5, style="italic", ha="center")
arrow(ax, 4.2, 4.6, 4.2, 4.1, both=True)
ax.text(4.3, 4.35, "события статусов", fontsize=9, style="italic", va="center")
arrow(ax, 4.2, 2.6, 4.2, 1.8, both=True)
arrow(ax, 5.7, 4.6, 5.7, 1.8, both=True)
ax.text(5.8, 3.2, "заказы", fontsize=9.5, style="italic", rotation=90, va="center")
fig.savefig(OUT + "arch.png", dpi=220, bbox_inches="tight")
plt.close(fig)

# --- Рисунок: конвейер обработки голосового заказа ---------------------------------
fig, ax = canvas(10.3, 2.6)
steps = [
    ("Голосовое\nсообщение\n(ogg/opus)", FILL_EXT),
    ("Распознавание\nречи Whisper\n+ словарь прайса", FILL_AI),
    ("Извлечение\nзаказа в JSON\n(Claude / правила)", FILL_AI),
    ("Сопоставление\nс прайсом,\nрасчёт суммы", FILL),
    ("Подтверждение\nили правка\nголосом", FILL_EXT),
    ("PDF-счёт\nс Kaspi QR,\nсборочный лист,\nкарточка курьера", FILL),
]
w, gap = 1.45, 0.25
for i, (t, f) in enumerate(steps):
    x = 0.1 + i * (w + gap)
    box(ax, x, 0.9, w, 1.3, t, f, fs=10)
    if i:
        arrow(ax, x - gap, 1.55, x, 1.55)
ax.annotate("", xy=(0.1 + 2 * (w + gap) + w / 2, 0.9), xytext=(0.1 + 4 * (w + gap) + w / 2, 0.9),
            arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.0, ls="--", connectionstyle="arc3,rad=-0.35"))
ax.text(0.1 + 3 * (w + gap) + w / 2, -0.05, "правка: текущий заказ + новая фраза", ha="center", fontsize=9.5, style="italic")
fig.savefig(OUT + "pipeline.png", dpi=220, bbox_inches="tight")
plt.close(fig)

# --- Рисунок: статусы заказа --------------------------------------------------------
fig, ax = canvas(10, 2.7)
names = ["Новый", "Собирается", "Готов", "У курьера", "Выполнен"]
w, gap = 1.45, 0.55
for i, n in enumerate(names):
    x = 0.1 + i * (w + gap)
    box(ax, x, 1.2, w, 0.75, n, FILL_AI if n == "Выполнен" else FILL, fs=11)
    if i:
        arrow(ax, x - gap, 1.575, x, 1.575)
box(ax, 4.1, 0.1, 1.8, 0.65, "Отменён", FILL_EXT, fs=11)
ax.annotate("", xy=(4.1, 0.43), xytext=(1.2, 1.2), arrowprops=dict(arrowstyle="-|>", color=INK, lw=1, ls="--"))
ax.text(1.25, 0.45, "из любого статуса до «Выполнен»;\nтолько менеджер или администратор", fontsize=9.5, style="italic", ha="center")
ax.annotate("", xy=(0.1 + 4 * (w + gap), 1.95), xytext=(0.1 + 2 * (w + gap) + w, 1.95),
            arrowprops=dict(arrowstyle="-|>", color=INK, lw=1, ls=":", connectionstyle="arc3,rad=-0.3"))
ax.text(7.0, 2.5, "самовывоз (нет адреса)", fontsize=9.5, style="italic", ha="center")
fig.savefig(OUT + "statuses.png", dpi=220, bbox_inches="tight")
plt.close(fig)

# --- Рисунок: результаты оценки по уровням сложности ---------------------------------
levels = ["Простой\n(6)", "Средний\n(10)", "С правками\n(4)", "Сложный\n(10)", "Весь набор\n(30)"]
text_rules = [100, 100, 75, 30, 73]
voice_rules = [100, 50, 75, 40, 60]
fig, ax = plt.subplots(figsize=(9, 4.2))
import numpy as np
x = np.arange(len(levels))
b1 = ax.bar(x - 0.2, text_rules, 0.38, label="Текст → правила", color="#5b8c6a", edgecolor=INK, lw=0.6)
b2 = ax.bar(x + 0.2, voice_rules, 0.38, label="Голос → Whisper small → правила", color="#d9b779",
            edgecolor=INK, lw=0.6)
for bars in (b1, b2):
    for r in bars:
        ax.text(r.get_x() + r.get_width() / 2, r.get_height() + 1.5, f"{int(r.get_height())}",
                ha="center", fontsize=10)
ax.set_xticks(x, levels)
ax.set_ylim(0, 112)
ax.set_ylabel("Заказ разобран полностью верно, %")
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, loc="upper right", ncol=2, bbox_to_anchor=(1, 1.08))
ax.grid(axis="y", color="#dddddd", lw=0.6)
ax.set_axisbelow(True)
fig.savefig(OUT + "eval.png", dpi=220, bbox_inches="tight")
plt.close(fig)
print("ok")
