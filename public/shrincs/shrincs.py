#!/usr/bin/env python3
"""Rebuild the tables and figures for "SHRINCS, wallet behavior and block capacity"

    python3 shrincs.py                  # self-checks, Markdown, CSVs, three PNGs
    python3 shrincs.py --tables-only    # standard library only
    python3 shrincs.py --out my-results # choose the output directory

Python 3.10+. For figures, install matplotlib (tested with 3.10.8).
All inputs are below. The script runs offline. It prices serialized lengths,
does no signing and does not need a Bitcoin node. The snapshot calculation
starts from published aggregate counts, not a scan of the UTXO set.

Sources and scope, 18 December 2026
  https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md (draft 0.2.0)
  https://bips.dev/141/, https://bips.dev/341/ and https://bips.dev/360/
  https://delvingbitcoin.org/t/waystone-bitcoin-cryptography-upgrade-proposal/3789
  https://jeremyrubin.github.io/regscript/guide/text/scoped-authorization-delegation.html
  https://gist.github.com/setherskine/54f2e227db39a0a1ad1e32d38c4f205b
"""
import argparse
import csv
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

# The stateless payload is the SLH-DSA parameter set in the draft.
# Only keys supporting both components need the SL indicator.
KEY, SHORT_KEY = 48, 32
SL, RAW = 5777, 5776
BASE = SHORT_KEY + RAW
PREMIUM = KEY + SL - BASE
TAG, INNER_DEPTH, N, RATE = 16, 8, 100, 10
# Illustrative allowance for the block header, transaction count and coinbase.
# The budget is in WU. Never round individual transaction sizes for packing.
BUDGET = 4_000_000 - 4_000

# From shrincs_policy_alive.json in the gist above. Outputs > 1,000 sats.
# Each tuple contains (slot budget, scripts over budget, outputs on those scripts).
UTXOS = 82_907_558
REUSE = [(32, 154_117, 16_754_229), (256, 7_608, 6_383_915)]


def sf(d):
    """FXMSS at actual leaf depth d. Index width is capped at four bytes."""
    if not 1 <= d <= 255:
        raise ValueError("leaf depth outside 1..255")
    index = (min(d, 32) + 7) // 8
    # Height byte, R, index, grind counter, WOTS+C chain values, Merkle path.
    return 1 + 16 + index + 2 + 32 * 16 + 16 * d


def avg(p, size):
    """Mean public key + signature bytes. p is the on-chain stateful share."""
    return KEY + p * size + (1 - p) * SL


def delta(n, dual, stateless):
    """WU saved by requiring 48-byte keys versus separate 32-byte types.

    One signature per revealed key. A dual policy needs one extra 32-byte
    sibling under the split design. A stateless signature saves one byte
    there. Counts can overlap, e.g. a dual-policy user who went stateless.
    """
    return 32 * dual - (KEY - SHORT_KEY) * n - (SL - RAW) * stateless


def cs(n):
    """Byte length of Bitcoin's CompactSize prefix."""
    if not 0 <= n < 2**64:
        raise ValueError("invalid CompactSize")
    return 1 if n < 253 else 3 if n < 2**16 else 5 if n < 2**32 else 9


def item(n):
    return cs(n) + n


def signed(sig, depth=0, key=KEY):
    """Three witness items, default sighash, no annex, one CHECKSIG."""
    script = 1 + 1 + key + 1  # direct push, type, key bytes, OP_CHECKSIG
    return cs(3) + item(sig) + item(script) + item(1 + 32 * depth)


def delegated(n, sig, key=KEY, inner=INNER_DEPTH, tag=TAG):
    """First deposit signs from inside B. Remaining inputs delegate to B.

    Every deposit root is TapBranch(B, Delegate(00 || unique_tag)).
    Only the source goes down inside B. Each delegate proves a single
    sibling and carries the one-byte selector plus its own tag.
    """
    if n < 1 or not 0 <= inner <= 127:
        raise ValueError("invalid sweep")
    follower = cs(2) + item(1 + tag) + item(1 + 32)
    return signed(sig, 1 + inner, key) + (n - 1) * follower


def weight(n, witnesses, outputs=1):
    """Full tx weight. All inputs are native witness, outputs P2MR or P2TR.
    'witnesses' is the sum of input witness sizes, excluding marker and flag.
    """
    txin = 36 + item(0) + 4
    txout = 8 + item(34)
    stripped = 4 + cs(n) + n * txin + cs(outputs) + outputs * txout + 4
    return 4 * stripped + 2 + witnesses


def vsize(n, witnesses, outputs=1):
    return (weight(n, witnesses, outputs) + 3) // 4


def payment_deltas():
    """Whole vB saved on SF and added on SL for one input, two outputs."""
    base = vsize(1, signed(RAW, key=SHORT_KEY), 2)
    return base - vsize(1, signed(sf(1)), 2), vsize(1, signed(SL), 2) - base


def one_leaf(sig, recovery):
    """One OP_IF leaf, two separately typed keys, SL selected by true.
    Count both pushes and all four opcodes. The branch selector is a
    separate witness item. Each key type identifies its component.
    """
    script = 4 + 2 * (1 + 1 + SHORT_KEY)
    return cs(4) + item(sig) + item(int(recovery)) + item(script) + item(1)


def block_weight(txs, inputs, recipients, sl_pct):
    """Block payload, with one signature per input and one change per tx.
    Round the SL count across the entire block to the nearest integer,
    breaking ties upward. With a constant cost per path and fixed widths
    it doesn't matter which particular transactions get the SL inputs.
    """
    count = inputs * txs
    sl_count = (count * sl_pct + 50) // 100
    short_tx = weight(inputs, inputs * signed(sf(1)), 1 + recipients)
    return short_tx * txs + sl_count * (signed(SL) - signed(sf(1)))


def taproot_capacity(inputs, recipients):
    """P2TR key path, default sighash, no annex, one change output."""
    return BUDGET // weight(inputs, inputs * (cs(1) + item(64)), recipients + 1)


def capacity(inputs, recipients, sl_pct):
    """Maximum whole txs fitting the weight budget at this requested mix.
    sl_pct is an integer percentage of signatures. Counts exclude coinbase.
    """
    if not (inputs >= 1 and recipients >= 1 and 0 <= sl_pct <= 100):
        raise ValueError("invalid workload")
    lo, hi = 0, BUDGET // weight(inputs, 0, recipients + 1) + 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if block_weight(mid, inputs, recipients, sl_pct) <= BUDGET:
            lo = mid
        else:
            hi = mid
    return lo


def crossover(key=KEY):
    """First n for which one delegated SL beats n independent SF spends."""
    first = delegated(1, SL)
    extra = delegated(2, SL) - first
    return (first - extra) // (signed(sf(1), key=key) - extra) + 1


def pct(a, b=1, places=2):
    x = 100 * D(a) / D(b)
    return str(x.quantize(D(1).scaleb(-places), rounding=ROUND_HALF_UP)) + "%"


def sweep_options(n):
    """Return labels and total input witness lengths for an n-input spend."""
    return [("Independent SF", n * signed(sf(1))),
            ("Delegated SL", delegated(n, SL)),
            ("Delegated SF", delegated(n, sf(1))),
            ("Delegated standalone SL", delegated(n, RAW, SHORT_KEY))]


def tables():
    """Rows are used verbatim for both the post's Markdown and the CSVs."""
    yield "sizes", ["Encoding", "Key", "Signature", "Total (B)"], [
        [label, key, sig, key + sig] for label, key, sig in [
            ("Standalone SL", SHORT_KEY, RAW), ("SHRINCS, SL", KEY, SL),
            ("SHRINCS, first SF", KEY, sf(1)), ("Standalone first SF", SHORT_KEY, sf(1))]]

    sf_saved, sl_extra = payment_deltas()
    rows = []
    for bp in [0, 30, 50, 100, 1000, 5000, 9000, 9900, 10000]:
        p = D(bp) / 10000
        cost = avg(p, sf(1))
        saving = RATE * (p * sf_saved - (1 - p) * sl_extra)
        sats = saving.quantize(D(1), rounding=ROUND_HALF_UP)
        rows.append([pct(p, places=1), pct(1 - p, places=1), f"{cost:,.2f}",
                     pct(BASE - cost, BASE), f"{sats:+,}"])
    yield "usage", ["SF", "SL", "Mean B", "Saved", f"Sat saved at {RATE} sat/vB"], rows

    rows = []
    for q in (0, 1, 5, 10, 25, 50, 90, 100):
        batch = capacity(1, 10, q)
        rows.append([f"{q}%", f"{capacity(1, 1, q):,}", f"{capacity(2, 1, q):,}",
                     f"{batch:,}", f"{10 * batch:,}"])
    yield "capacity", ["SL", "1 in, 2 out", "2 in, 2 out", "1 in, 11 out",
                       "Payments, 11 out"], rows

    # PAIR needs the indicator. Separate leaves and the IF script use raw SL.
    rows = []
    for name, a, b in [
        ("Shared seed, 48 B", signed(sf(1)), signed(SL)),
        ("Independent pair, 64 B", signed(sf(1), 0, 64), signed(SL, 0, 64)),
        ("Two leaves, 32 B each", signed(sf(1), 1, SHORT_KEY), signed(RAW, 1, SHORT_KEY)),
        ("One IF leaf, 32 B each", one_leaf(sf(1), False), one_leaf(RAW, True))]:
        rows.append([name, f"{a:,}", f"{b:,}", f"{BUDGET // weight(1, a, 2):,}",
                     f"{BUDGET // weight(1, b, 2):,}"])
    yield "wallets", ["Policy", "SF wit. B", "SL wit. B", "All SF tx/block",
                      "All SL tx/block"], rows

    # Both cases have exactly ten SF and ninety SL signatures.
    yield "policies", ["Of 100 spends", "SL only", "Either", "SF used",
                       "48 B format saves"], [
        [name, 100 - dual, dual, 10, f"{delta(100, dual, 90) / 100:+.1f} B/spend"]
        for name, dual in [("A", 10), ("B", 100)]]

    rows = []
    for k, scripts, outputs in REUSE:
        # Sum max(n_i - k, 0) using only scripts for which n_i > k.
        lost = outputs - scripts * k
        rows.append([k, f"{scripts:,}", f"{outputs:,}", f"{lost:,}", pct(lost, UTXOS)])
    yield "reuse", ["Slots", "Scripts over budget", "UTXOs on them", "SL spends", "SL share"], rows

    # Both commitment copies together cost each signer two slots if fully presigned.
    yield "lightning", ["Depth", "SF bytes", "Slots", "Days at 5 sig/s"], [
        [d, sf(d), f"{2**d:,}", f"{2**d / (5 * 86400):,.2f}"] for d in (16, 20, 24, 28, 32)]

    rows = []
    for name, w in sweep_options(N):
        v = vsize(N, w)
        rows.append([name, f"{w:,}", f"{v:,}", f"{v * RATE:,}"])
    yield "sweep", [f"{N} deposits", "Witness B", "Whole tx vB", f"Sat at {RATE} sat/vB"], rows

    # Contrast one internal output with 100 customer outputs + change.
    # Both transactions have 100 inputs. The sweep contributes zero payments.
    rows = []
    for name, w in sweep_options(N):
        sweeps = BUDGET // weight(N, w)
        pays = BUDGET // weight(N, w, N + 1)
        rows.append([name, sweeps, f"{sweeps*N:,}", pays, f"{pays*N:,}"])
    yield "withdrawals", ["Input policy", "Sweeps", "Deposits", "Payout txs",
                          "Payments"], rows

    rows = []
    for batch in (1, 9, 10, 100):
        # 900 SL-only deposits, 100 unbatched dual users, 90 of those sign SF.
        sources = (900 + batch - 1) // batch
        count = 100 + sources
        rows.append([batch, f"{count:,}", pct(90, count), pct(100, count),
                     f"{delta(count, 100, sources + 10):+,} WU"])
    yield "population", ["Deposits/sig", "Sigs", "SF share", "Either share",
                         "48 B format saves"], rows


def figures(out):
    # Only the plots need Matplotlib. Use its bundled font and no GUI.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter, StrMethodFormatter

    ink, green, orange, gray = "#172F3A", "#006E65", "#AF451C", "#607481"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12,
                         "text.color": ink, "axes.labelcolor": ink,
                         "xtick.color": gray, "ytick.color": gray})

    def plot(title, xlabel, ylabel):
        fig, ax = plt.subplots(figsize=(9, 5.25), layout="constrained")
        ax.set_title(title, loc="left", fontsize=16, fontweight="bold", pad=15)
        ax.set_xlabel(xlabel, labelpad=9)
        ax.set_ylabel(ylabel, labelpad=10)
        ax.grid(axis="y", color="#DFE6E9")
        ax.set_axisbelow(True)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=7)
        return fig, ax

    def save(fig, name):
        fig.savefig(out / name, dpi=180, facecolor="white")
        plt.close(fig)

    def comparison(fig, ax, shapes, payments=False):
        fig.set_size_inches(9, 7)
        grid = fig.add_gridspec(2, 1, height_ratios=[3, 1])
        ax.set_subplotspec(grid[0])
        footer = fig.add_subplot(grid[1])
        footer.axis("off")
        rows = []
        for i, k, color, _ in shapes:
            scale = k if payments else 1
            counts = [taproot_capacity(i, k)] + [capacity(i, k, q) for q in (0, 10, 100)]
            rows.append([f"{i} in, {k+1} out"] + [f"{scale*n:,}" for n in counts])
        table = footer.table(cellText=rows, cellLoc="center", bbox=[0, 0, 1, 1],
                             colLabels=["Per block", "Taproot key path", "SHRINCS 0%",
                                        "SHRINCS 10%", "SHRINCS 100%"], edges="horizontal")
        table.auto_set_font_size(False)
        table.set_fontsize(11)
        for (r, c), cell in table.get_celld().items():
            cell.set_edgecolor("#DFE6E9")
            if r == 0 or c == 1:
                cell.get_text().set_weight("bold")
            if r and c == 0:
                cell.get_text().set_color(shapes[r-1][2])

    def labels(ax):
        ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
        ax.legend(loc="upper right", frameon=False, fontsize=11)

    # Keep the first two charts on the same horizontal scale. At a given
    # SL share the first counts transactions and the second counts recipients.
    qs = list(range(101))
    fig, ax = plot("Transactions per block", "Stateless share of signatures",
                   "Transactions")
    shapes = [(1, 1, green, "-"), (2, 1, orange, "--"),
              (1, 10, ink, "-.")]
    for inputs, payees, color, style in shapes:
        ys = [capacity(inputs, payees, q) for q in qs]
        ax.plot(qs, ys, color=color, ls=style, lw=2.6,
                label=f"{inputs} in, {payees+1} out")
    for x, xy in [(0, (10, 3510)), (10, (23, 2630)), (100, (79, 1130))]:
        y = capacity(1, 1, x)
        ax.scatter(x, y, color=green, zorder=4)
        ax.annotate(f"{y:,}", (x, y), xy, color=green, weight="bold",
                    arrowprops=dict(arrowstyle="-", color=green))
    ax.xaxis.set_major_formatter(PercentFormatter(100))
    ax.set(xlim=(-1, 101), ylim=(0, 3800), xticks=range(0, 101, 10))
    labels(ax)
    comparison(fig, ax, shapes)
    save(fig, "transactions.png")

    fig, ax = plot("Recipient payments per block", "Stateless share of signatures",
                   "Payments, excluding change")
    # One input, k paid recipients, one further output for change.
    shapes = [(1, 100, orange, "--"), (1, 10, ink, "-."), (1, 1, green, "-")]
    for _, k, color, style in shapes:
        ys = [k * capacity(1, k, q) for q in qs]
        ax.plot(qs, ys, color=color, ls=style, lw=2.7)
        ax.text(97, ys[57] + 740, f"{k} recipient" + ("s" if k > 1 else "") +
                f" per tx   ·   {ys[-1]:,}", color=color, ha="right", weight="bold")
        ax.text(1, ys[0] + 800, f"{ys[0]:,}", color=color, weight="bold")
    ax.xaxis.set_major_formatter(PercentFormatter(100))
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set(xlim=(0, 100), ylim=(0, 24500), xticks=range(0, 101, 10))
    comparison(fig, ax, shapes, payments=True)
    save(fig, "payments.png")

    fig, ax = plot("Spending 100 deposits per transaction",
                   "Per block, with 100 inputs per transaction", "")
    # Solid bars are paid recipients in a payout block. Light bars are
    # internal deposits consolidated in a separate, sweep-only block.
    cases = sweep_options(N)[:3]
    for offset, outputs, color, label in [
            (.18, 1, "#93AABB", "Deposits consolidated"),
            (-.18, N + 1, green, "Recipients paid")]:
        x = [N * (BUDGET // weight(N, w, outputs)) for _, w in cases]
        bars = ax.barh([i + offset for i in range(3)], x, .32, color=color, label=label)
        ax.bar_label(bars, labels=[f"{v:,}" for v in x], padding=6, fontsize=11)
    ax.set_yticks(range(3), labels=[name for name, _ in cases])
    ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set(xlim=(0, 20600), xticks=range(0, 20001, 5000), ylim=(-.55, 2.7))
    ax.grid(False)
    ax.legend(loc="upper left", bbox_to_anchor=(-.02, 1.04), ncol=2,
              frameon=False, fontsize=11)
    save(fig, "delegation.png")


def check():
    """Regression checks on the article's fixed examples and prefix boundaries."""
    assert taproot_capacity(1, 1) == BUDGET // 616
    assert payment_deltas() == (1303, 5)
    assert BUDGET // weight(1, signed(sf(24)), 2) == 2618
    assert [sf(d) for d in (1, 8, 9, 20, 32, 255)] == [548, 660, 677, 854, 1047, 4615]
    assert (cs(252), cs(253), cs(65535), cs(65536)) == (1, 3, 3, 5)
    assert signed(SL, 8) - signed(SL, 7) == 34
    assert signed(sf(1)) == 606 and signed(SL, 9) == 6125
    assert delegated(100, SL) == 6125 + 99 * 53 == 11372
    assert vsize(100, 11372) == 6997
    assert [delta(n, 100, n - 90) for n in (1000, 200, 190, 109)] == [-13710, -110, 60, 1437]
    assert weight(1, signed(sf(1)), 2) == 1156
    assert weight(1, signed(SL), 2) == 6385
    assert signed(SL, 0, 64) == signed(RAW, 1, SHORT_KEY) + 1 == 5851
    assert BUDGET // weight(1, signed(RAW, key=SHORT_KEY), 2) == 627
    assert (one_leaf(sf(1), False), one_leaf(RAW, True)) == (628, 5857)
    assert [capacity(1, 1, q) for q in (0, 10, 100)] == [3456, 2380, 625]
    assert 10 * capacity(1, 10, 10) == 12380
    for i, k in [(1, 1), (2, 1), (1, 10), (1, 100)]:
        for q in range(101):
            n = capacity(i, k, q)
            assert block_weight(n, i, k, q) <= BUDGET < block_weight(n + 1, i, k, q)
    for key, k in [(KEY, 11), (SHORT_KEY, 12)]:
        assert crossover(key) == k
        unit = signed(sf(1), key=key)
        assert delegated(k - 1, SL) >= (k - 1) * unit and delegated(k, SL) < k * unit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--tables-only", action="store_true")
    args = parser.parse_args()
    check()
    args.out.mkdir(parents=True, exist_ok=True)
    blocks = []
    for name, headers, rows in tables():
        with (args.out / (name + ".csv")).open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([headers, *rows])
        lines = [headers, ["---"] + ["---:"] * (len(headers) - 1), *rows]
        table = "\n".join("| " + " | ".join(map(str, line)) + " |" for line in lines)
        blocks.append("## " + name + "\n\n" + table)
    (args.out / "tables.md").write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    # Raw chart points, including each transaction count before multiplying.
    with (args.out / "capacity-curves.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["sl_percent", "inputs", "recipients", "transactions", "payments"])
        for q in range(101):
            for i, k in [(1, 1), (2, 1), (1, 10), (1, 100)]:
                n = capacity(i, k, q)
                writer.writerow([q, i, k, n, n * k])
    gap = SL - sf(1)
    print("SF break-even vs standalone SL:", pct(PREMIUM, gap, 4))
    print("Largest SF signature break-even:", pct(PREMIUM, SL - sf(255), 4))
    print("Depth-24 SF transactions per block:", BUDGET // weight(1, signed(sf(24)), 2))
    print("SF share for half the bytes saved:", pct(PREMIUM + BASE // 2, gap))
    sf_saved, sl_extra = payment_deltas()
    print("Break-even with SL at 10x the SF feerate:", pct(10 * sl_extra, sf_saved + 10 * sl_extra))
    print("Share of bytes when 10% sign SL:", pct(KEY + SL, 9 * (KEY + sf(1)) + KEY + SL))
    print("SL share for half the bytes consumed:", pct(KEY + sf(1), KEY + sf(1) + KEY + SL))
    print("First cheaper delegated SL sweep:", crossover(), "or", crossover(SHORT_KEY))
    print("Bytes saved per SL signature replaced at depth 24:", SL - sf(24))
    print("Short SF keys save on a two-key close:", 2 * (KEY - SHORT_KEY))
    # c percent cooperative closes each use 2 SF, the remainder use 1 SF.
    for c in (0, 50, 80, 100):
        print(f"{c}% cooperative closes, SF share:", pct(2 * c + (100 - c), 200))
    if not args.tables_only:
        figures(args.out)
    print("Wrote", args.out.resolve())


if __name__ == "__main__":
    main()
