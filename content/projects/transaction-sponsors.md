---
forward_links:
  - title: Transaction fee sponsorship
    source: Bitcoin Optech · Newsletter 116
    year: 2020
    url: https://bitcoinops.org/en/newsletters/2020/09/23/#transaction-fee-sponsorship
  - title: Improving transaction sponsor blockspace efficiency
    source: Delving Bitcoin
    year: 2024
    url: https://delvingbitcoin.org/t/improving-transaction-sponsor-blockspace-efficiency/696
title: Transaction Sponsors
shorttitle: Fee sponsorship
date: 2020-09-19
subtitle: Transaction fee sponsorship · Unnumbered BIP draft
keywords: [Fee bumping, RBF, CPFP]
proposal: https://gist.github.com/JeremyRubin/92a9fc4c6531817f66c2934282e71fdf
implementation: https://github.com/JeremyRubin/bitcoin/tree/subsidy-tx
---
I proposed Transaction Sponsors as another way to raise the fee on a pending Bitcoin transaction. A separate transaction pays the extra fee and can only confirm in a block that also includes the transactions it sponsors.

The draft has no assigned BIP number. I published a [reference implementation on the subsidy-tx branch](https://github.com/JeremyRubin/bitcoin/tree/subsidy-tx) alongside it.

- [Original Bitcoin development mailing-list discussion](https://www.learnbitcoin.com/archive/t/2020/a-replacement-for-rbf-and-cpfp-non-destructive-txid-dependencies-for-fee)
- [My Advent Calendar explanation](/bitcoin/2021/12/05/advent-8/#transaction-sponsors)
