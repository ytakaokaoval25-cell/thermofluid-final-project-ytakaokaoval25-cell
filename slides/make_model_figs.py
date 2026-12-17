# 発表用のモデル図（計算領域・海嶺のモデル化・熱境界層）を描く．出力：slides/figures/model/*.png
#   python3 slides/make_model_figs.py
# 数値は計算条件（README.md，03_ridge/README.md）と同じ：Lx = 2H，128 × 64，x0 = Lx/4，σ = 0.1H．
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, Rectangle

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "slides", "figures", "model")
os.makedirs(OUT, exist_ok=True)
for f in ("IPAexGothic", "IPAGothic", "Noto Sans CJK JP", "Yu Gothic", "Hiragino Sans"):
    if any(f == x.name for x in font_manager.fontManager.ttflist):
        plt.rcParams["font.family"] = f
        break
plt.rcParams["mathtext.fontset"] = "cm"
NAVY, RED, BLUE, GRAY = "#41628D", "#C0392B", "#2C5AA0", "#888888"
FS = 15


def arrow(ax, p, q, c=BLUE, lw=2.2):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=16, color=c, lw=lw))


def box(ax):
    ax.add_patch(Rectangle((-1, -1), 2, 1, fill=False, lw=2.5, ec="k", zorder=3))
    ax.set_xlim(-1.45, 1.35)
    ax.set_aspect("equal")
    ax.axis("off")


def domain():
    fig, ax = plt.subplots(figsize=(10, 6.2))
    box(ax)
    # 格子（間引いて描く：実際は 128 × 64）
    for x in np.linspace(-1, 1, 33):
        ax.plot([x, x], [-1, 0], color="#dde3ea", lw=0.6, zorder=1)
    for z in np.linspace(-1, 0, 17):
        ax.plot([-1, 1], [z, z], color="#dde3ea", lw=0.6, zorder=1)
    # 上面の浮力分布
    x = np.linspace(-1, 1, 200)
    ax.plot(x, 0.17 - 0.13 * np.cos(np.pi * x), color=RED, lw=2.5)  # 上面の b の形（端で高い = 暖，中央で低い = 冷）
    ax.text(-1.0, 0.36, "暖 $b=+b^*$", color=RED, fontsize=FS)
    ax.text(-0.2, 0.1, "冷 $b=-b^*$", color=BLUE, fontsize=FS)
    ax.text(0.62, 0.36, "暖 $b=+b^*$", color=RED, fontsize=FS)
    ax.text(0.0, 0.58, r"上面：$b=-b^*\cos(2\pi x/L_x)$ に固定（熱の出入りはここだけ）", fontsize=FS, ha="center")
    # 循環
    arrow(ax, (0, -0.08), (0, -0.85))
    arrow(ax, (-0.05, -0.92), (-0.85, -0.92)); arrow(ax, (0.05, -0.92), (0.85, -0.92))
    arrow(ax, (-0.92, -0.88), (-0.92, -0.12)); arrow(ax, (0.92, -0.88), (0.92, -0.12))
    arrow(ax, (-0.88, -0.06), (-0.1, -0.06)); arrow(ax, (0.88, -0.06), (0.1, -0.06))
    ax.text(-0.5, -0.5, "循環セル", color=BLUE, fontsize=FS, ha="center")
    ax.text(0.5, -0.5, "循環セル", color=BLUE, fontsize=FS, ha="center")
    # 寸法
    ax.annotate("", (-1.12, -1), (-1.12, 0), arrowprops=dict(arrowstyle="<->", lw=1.3))
    ax.text(-1.17, -0.5, "$H=1$", fontsize=FS, ha="right", va="center")
    ax.annotate("", (-1, -1.12), (1, -1.12), arrowprops=dict(arrowstyle="<->", lw=1.3))
    ax.text(0, -1.22, "$L_x=2H$", fontsize=FS, ha="center", va="top")
    ax.text(1.05, -0.5, "側面・底：\n断熱\nfree-slip", fontsize=FS - 1, va="center")
    ax.text(1.05, -0.97, "格子\n128×64", fontsize=FS - 1, va="bottom", color=GRAY)
    ax.set_ylim(-1.38, 0.68)
    fig.savefig(os.path.join(OUT, "domain.png"), dpi=200, bbox_inches="tight", transparent=False, facecolor="white")
    plt.close(fig)


def ridge():
    fig, ax = plt.subplots(figsize=(10, 5.6))
    box(ax)
    nx, nz = 128, 64
    dx, dz = 2 / nx, 1 / nz
    x0, s, h = 0.5, 0.1, 0.5
    for i in range(nx):
        xc = -1 + (i + 0.5) * dx
        zb = -1 + h * np.exp(-(xc - x0) ** 2 / (2 * s ** 2))
        k = int(np.floor((zb + 1) / dz + 0.5))  # 中心が底より下のセルを固体にする
        if k > 0:
            ax.add_patch(Rectangle((-1 + i * dx, -1), dx, k * dz, color="#7a7a7a", lw=0, zorder=2))
    xs = np.linspace(-1, 1, 400)
    ax.plot(xs, -1 + h * np.exp(-(xs - x0) ** 2 / (2 * s ** 2)), color=RED, lw=2, zorder=4)
    arrow(ax, (0, -0.08), (0, -0.85))
    arrow(ax, (0.05, -0.92), (0.33, -0.92))
    ax.text(0.33, -0.8, "?", fontsize=22, color=BLUE)
    ax.plot([x0, x0], [-1.03, -0.45], ls="--", color="k", lw=1)
    ax.text(x0, -1.08, "$x_0=L_x/4$", ha="center", va="top", fontsize=FS)
    ax.annotate("", (x0 + 0.17, -1), (x0 + 0.17, -0.5), arrowprops=dict(arrowstyle="<->", lw=1.3))
    ax.text(x0 + 0.2, -0.75, "$h$", fontsize=FS)
    ax.text(0.0, 0.08, r"$z_b(x)=-H+h\,\exp\!\left[-\dfrac{(x-x_0)^2}{2\sigma^2}\right]$,  $\sigma=0.1H$",
            fontsize=FS + 1, ha="center")
    ax.text(-0.97, -0.62, "赤線：山の形（ガウス型）\n灰色：固体にしたセル（階段状）\n固体：速度 0，表面は断熱", fontsize=FS - 3)
    ax.set_ylim(-1.25, 0.25)
    fig.savefig(os.path.join(OUT, "ridge_model.png"), dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def boundary_layer():
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.6), sharey=True)
    for ax, d, nz, title in ((axs[0], 0.06, 64, r"Ra $=10^6$：$\delta/H\approx0.06$"),
                             (axs[1], 0.03, 64, r"Ra $=10^9$：$\delta/H\approx0.03$")):
        z = np.linspace(-1, 0, 400)
        b = -0.69 + (0.4 + 0.69) * np.exp(z / d)
        ax.plot(b, z, color=RED, lw=2.5)
        for zz in np.arange(0, -0.2001, -1 / nz):
            ax.axhline(zz, color="#c8d0da", lw=0.8)
        ax.axhspan(-d, 0, color=RED, alpha=0.12)
        ax.set_ylim(-0.2, 0.005)
        ax.set_xlim(-0.8, 0.5)
        ax.set_title(title, fontsize=FS)
        ax.set_xlabel("浮力 $b/b^*$（ある $x$ での鉛直分布の例）", fontsize=FS - 2)
        ax.text(0.45, -d / 2, f"境界層\n（セル約 {d * nz:.0f} 個）", ha="right", va="center", fontsize=FS - 2)
    axs[0].set_ylabel("$z/H$（上面付近を拡大）", fontsize=FS - 2)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "boundary_layer.png"), dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    domain()
    ridge()
    boundary_layer()
    print("wrote", OUT)
