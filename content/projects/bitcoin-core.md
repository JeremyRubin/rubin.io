---
title: Bitcoin Core
date: 2016-07-11
subtitle: Selected work on validation, the mempool and RPC access
keywords: [Bitcoin Core]
---
I started contributing to Bitcoin Core in 2016. Here are a few of the changes that made it into the codebase.

## Validation

- [CuckooCache](/projects/cuckoocache/) changed how Bitcoin Core caches successful signature checks. [PR #8895](https://github.com/bitcoin/bitcoin/pull/8895)
- [Taproot validation](/bitcoin/2025/03/11/core-vuln-taproot-dos/) added a cache to avoid repeated work during CHECKSIGADD validation. [PR #24105](https://github.com/bitcoin/bitcoin/pull/24105)

## Mempool performance

- [Epoch Mempool](/projects/epoch/) describes the idea behind tracking which transactions have already been visited during an update. [PR #17925](https://github.com/bitcoin/bitcoin/pull/17925)
- Update cut-through skips work on entries about to leave the mempool. [PR #21464](https://github.com/bitcoin/bitcoin/pull/21464)

## RPC access

The RPC whitelist lets a node operator specify which commands a particular RPC user can call. [PR #12763](https://github.com/bitcoin/bitcoin/pull/12763)

[Browse my merged Bitcoin Core pull requests](https://github.com/bitcoin/bitcoin/pulls?q=is%3Apr+is%3Amerged+author%3AJeremyRubin)
