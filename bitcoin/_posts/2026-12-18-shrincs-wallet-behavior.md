---
comments: True
disqusId: e88f2f6779dd2efe744f0e631f384d706c53aff3
layout: post
title: "SHRINCS, wallet behavior and block capacity"
date: 2026-12-18
abstract: "How often do wallets need to sign statefully for SHRINCS to save block space?"
---

I wanted to evaluate the behavioral assumption behind [SHRINCS](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md). If I give you a key which can sign either statefully or statelessly, how often are you going to do each? How many payments can we fit in a block as a function of your answer?

A related question occurred to me. How often do you already know, when you generate the address, that you'll *never* sign statefully?

This reminded me of a discussion we had in 2020. I wrote [Taproot (and graftroot) complexity](https://mirror.b10c.me/lists/bitcoindev/CAH5Bsr1vZ_T_4REUriwJ-1gTMN35g3yjEAzq1RYx6xALhtT2RA@mail.gmail.com/T/) with a group of other contributors. We wrote it anonymously and Bryan Bishop was kind enough to forward it to the list for us. I've since doxxed myself as one of the authors.

One concern we had was that you could enumerate all the things you might want to do with Bitcoin, find that most have an N-of-N happy path, and then the *one* thing that doesn't winds up being wildly popular. And even for the ones that do, how often do you actually take it?

I recommend [aj's reply](https://mirror.b10c.me/lists/bitcoindev/20200210002011.lelhcdmjejmoh6xv@erisian.com.au/), including the part where he corrects our byte counting.

## What am I backing up?

As I understand [the authors' argument](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#why-combine-stateful-and-stateless-signatures), if I can sign statefully today, I ought to be able to drop my signing device in the ocean, restore from a static backup and spend statelessly tomorrow. I may have intended to do 100% of my signing statefully. It's still a pretty good idea to be able to get my coins back.

I'll call the stateful component SF and the stateless component SL. With ordinary `shrincs_keygen` in draft 0.2.0 of BIP 363 I get both. If I've lost track of which one-time keys I've used, [I have to use SL](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#on-managing-state). A copy of the counter I made when I backed up my wallet would be actively dangerous here.

I'm happy to stipulate for the sake of argument that **every SF key must come with SL recovery**. Does it follow that every SL key should come with an SF key?

E.g., suppose I have a wallet which signs on any one of several replicas and I'm unwilling to keep them in sync w.r.t. which one-time keys I've used. I'd like a 32-byte SL pubkey. I can restore it from a static backup just fine. We could give me that and give everybody else the 48-byte SHRINCS key, without ever exposing an SF-only key type to Script.

There are two different calculations I'd like to do here. How much does using SF save? And how much does *bundling* SF and SL save?

## How often do you have to sign statefully to pay for the extra 16 bytes?

By standalone SL I mean the particular SLH-DSA parameter set used in SHRINCS. If you use the size of SLH-DSA-SHA2-128s here, you've given SHRINCS credit for shrinking the stateless signature before you've even used the stateful part.

For the moment assume one revealed pubkey, one signature, same script framing, same depth in a [P2MR](https://bips.dev/360/) tree. The output commits to 32 bytes in all cases. We pay for the pubkey when we reveal the leaf.

<div class="table-scroll" markdown="1">

| Encoding | Key | Signature | Total (B) |
| --- | ---: | ---: | ---: |
| Standalone SL | 32 | 5776 | 5808 |
| SHRINCS, SL | 48 | 5777 | 5825 |
| SHRINCS, first SF | 48 | 548 | 596 |
| Standalone first SF | 32 | 548 | 580 |

</div>

Why 17 bytes? Sixteen for the other root and one for the SL indicator. Throughout the post I omit that byte wherever the key type already tells me the signature has to be SL. That's 5,776 bytes for standalone SL and 5,777 for SL under a key that accepts both. SF still needs its height byte. I'm giving SF its best case here, the first signature from an unbalanced FXMSS tree.

Let `p` be the fraction of **confirmed signatures** which are SF. Then the expected savings in witness bytes per signature over standalone SL are

```text
5808 - (596p + 5825(1-p)) = 5229p - 17
```

So you break even at **0.3251%**. One short signature buys you the overhead on another 306 stateless signatures.

How much does giving SF its best case matter? If the mean size of the SF signatures that actually confirm is `s`, I save `(5777 - s)p - 17` bytes per signature. Even if *every* SF signature is the [largest the draft allows](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md), 4,615 bytes, the break-even is `17 / (5777 - 4615)`, or **1.4630%**. I don't think you can make much of a case against *having* a stateful option on the basis of the 16 bytes.

Back to 548-byte SF signatures. Mean bytes and percentage saved count just the key and signature. For the fee column I use the one-in, two-out transaction in the next section. I [round each transaction up to whole vbytes](https://bips.dev/141/#transaction-size-calculations) before averaging the savings, then round to the nearest sat.

<div class="table-scroll" markdown="1">

| SF | SL | Mean B | Saved | Sat saved at 10 sat/vB |
| --- | ---: | ---: | ---: | ---: |
| 0.0% | 100.0% | 5,825.00 | -0.29% | -50 |
| 0.3% | 99.7% | 5,809.31 | -0.02% | -11 |
| 0.5% | 99.5% | 5,798.86 | 0.16% | +15 |
| 1.0% | 99.0% | 5,772.71 | 0.61% | +81 |
| 10.0% | 90.0% | 5,302.10 | 8.71% | +1,258 |
| 50.0% | 50.0% | 3,210.50 | 44.72% | +6,490 |
| 90.0% | 10.0% | 1,118.90 | 80.74% | +11,722 |
| 99.0% | 1.0% | 648.29 | 88.84% | +12,899 |
| 100.0% | 0.0% | 596.00 | 89.74% | +13,030 |

</div>

Standalone SL costs 1,592 vB, vs. 1,597 vB for combined SL and 289 vB for first SF. Say my SL spends are recoveries at 100 sat/vB and my SF spends are at 10. Compared with using standalone SL for each transaction at its original feerate, I pay 500 sats extra on each recovery and save 13,030 sats on each SF spend. I need `13030p > 500(1-p)`. The fee break-even for this transaction is **3.70%**.

To cut the key and signature bytes in half you need **55.86%** SF usage. And if you get all the way to 90% SF, the other 10% still take up **52.06%** of the bytes.

## How many payments fit in a block?

Let's try filling a block. Give me one 41-byte input, two 43-byte P2MR outputs, a [Waystone-style](https://delvingbitcoin.org/t/waystone-bitcoin-cryptography-upgrade-proposal/3789) one-byte key type and a single CHECKSIG. I'll assume [depth-zero script execution](https://github.com/bitcoin/bips/pull/2388), default sighash and no annex. The SHRINCS curves use 48-byte pubkeys throughout.

The script is 51 bytes. The witness is a count, a length-prefixed signature, the length-prefixed script and a length-prefixed one-byte control block. That's 606 bytes for the first SF signature and 5,835 for SL. Including the marker and flag, that works out to

```text
SF     4 × (10 + 41 + 2 × 43) + 2 +   606 = 1,156 WU
SL     4 × (10 + 41 + 2 × 43) + 2 + 5,835 = 6,385 WU
```

Out of [4,000,000 WU](https://bips.dev/141/) I'll set aside 4,000 WU for the header, tx count and coinbase. For each point I pack as many whole transactions of the indicated shape as will fit. I round the number of SL signatures across the block to the nearest integer, ties up. I don't round each transaction to vbytes. I'm only looking at weight here. A separate limit on verification work could lower these numbers.

For comparison, take a [Taproot key path spend](https://bips.dev/341/#taproot-key-path-spending-signature-validation) with the same input and output counts, default sighash and no annex. Each input has a 66-byte witness including the count and length. The outputs are still 43 bytes apiece. That's 616 WU for one input and two outputs, or **6,487 transactions per block**.

![Transactions per block as the fraction of stateless signatures increases, for three input and output counts](/public/shrincs/transactions.png)

E.g., if 10% of the signatures are SL I get 2,142 SF transactions and 238 SL transactions. For one input and two outputs that's **2,380 instead of 3,456** transactions per block, a 31% drop.

Now pay ten people in each transaction. I'm counting one output as change and each other output as a payment.

![One input with one, ten or a hundred recipient outputs and one change output, measured in payments per block](/public/shrincs/payments.png)

<div class="table-scroll" markdown="1">

| SL | 1 in, 2 out | 2 in, 2 out | 1 in, 11 out | Payments, 11 out |
| --- | ---: | ---: | ---: | ---: |
| 0% | 3,456 | 2,074 | 1,477 | 14,770 |
| 1% | 3,307 | 1,968 | 1,449 | 14,490 |
| 5% | 2,818 | 1,632 | 1,348 | 13,480 |
| 10% | 2,380 | 1,344 | 1,238 | 12,380 |
| 25% | 1,621 | 880 | 996 | 9,960 |
| 50% | 1,059 | 558 | 750 | 7,500 |
| 90% | 681 | 352 | 539 | 5,390 |
| 100% | 625 | 322 | 503 | 5,030 |

</div>

At the same 10% I can make **12,380 payments** in 1,238 transactions. In fact I can make 5,030 payments batching ten at a time with *all SL* vs. 3,456 paying one at a time with *all SF*.

Of course I've given myself an awfully convenient set of UTXOs in the second plot. Where'd I get the one coin big enough to pay 100 people? I'll come back to that. These are single blocks full of the indicated transactions, with no allowance for creating or later spending those coins.

Signature depth matters quite a bit more for capacity than it did for breaking even. With all SF, one input and two outputs, going from 548 bytes to 918 bytes (a balanced tree of depth 24) takes me from 3,456 to **2,618 transactions per block**. If I sign a bunch of replacements and mine the last one, it's the size of the last one I care about here.

## How often do you want the choice?

Now suppose we have a 32-byte SF key type and a 32-byte SL key type. If I want the option to use either at spend time, I can make a tree with two leaves. I reveal one pubkey and one 32-byte sibling. If I only want one, I reveal one pubkey.

So, ignoring the indicator for a second, I pay 32 or 64 bytes depending on which policy I picked. SHRINCS splits the difference and charges me 48.

Let `u` be the fraction of these on-chain authorizations for which I'd have put *both* leaves in the tree, and `q = 1-p` the fraction of signatures which are SL. Putting the indicator back in, the savings from having only the combined format, relative to having only the two separate formats, are

```text
32(1-u) + 64u - 48 - q = 32u - 16 - q
```

So the break-even for `u` is `(16 + q)/32`. It ranges from 50% to 53.125%. For the 90% SL case it's 52.8125%.

Here are two ways I can get you exactly the same ten SF and ninety SL signatures.

* A. A custodian has 90 coins for which they'd never permit SF. Ten coins belong to people who want to sign statefully and be able to recover from seed. All ten do an ordinary spend.
* B. All 100 coins have the latter policy. Ten get spent statefully. The other 90 get swept from a restored wallet.

<div class="table-scroll" markdown="1">

| Of 100 spends | SL only | Either | SF used | 48 B format saves |
| --- | ---: | ---: | ---: | ---: |
| A | 90 | 10 | 10 | -13.7 B/spend |
| B | 0 | 100 | 10 | +15.1 B/spend |

</div>

**Every output in both examples has an SL spending path.** In the two-leaf construction the SF-only key sits alongside a separate SL recovery leaf. Everybody can recover from seed given the wallet's derivation and tree parameters, and I can still get the answer to change signs.

If I offer the short SL key *alongside* ordinary SHRINCS, I can save the custodian the extra bytes on all 90 spends in A and leave the other ten alone. In B nothing changes. There's no break-even threshold for adding that option.

I think this is an important distinction w.r.t. [Dustin Ray's post](https://groups.google.com/g/bitcoindev/c/4jDUWQndNT8). When I restore a wallet from seed I'm very happy to have had both options. Dustin describes a custodian whose signing devices replicate, fail over and get restored as a matter of course. They'd decline the SF option up front. If the only format on offer is 48 bytes, we both wind up putting the same size SL signature on chain. I have no idea what fraction of custodians agree with Dustin.

His [point about cloning](https://mirror.b10c.me/lists/bitcoindev/b4bb636b-819b-4039-a7ee-c45886181477n@googlegroups.com/T/) is worth making separately. If I restore from seed I know I lost my state. If I restore a VM snapshot I might be quite confident that I still have it. The existence of an SL fallback does me very little good in the second case.

How seriously should you take that break-even point?

* I'm comparing two rather specific menus of key types. The arithmetic assumes the two components can share a `pk_seed`. I'll get to the case where they don't.
* The number assumes that bundling saves exactly one 32-byte Merkle level whenever I want both paths. Crossing depth 7 to 8 costs another two bytes of CompactSize. And if I want a timelock on SL recovery, a combined key by itself doesn't implement my policy in the first place.
* The BIP authors have a good point about multisig. In a 2-of-2 where either signer can independently choose SF or SL, naively expanding the four combinations into equally deep leaves costs 64 bytes of Merkle proof. Two combined keys cost 32 extra bytes. If both signers always switch together there are only two combinations, and it's a wash before the indicator bytes. You'd want to price the actual script.

## Can we estimate p?

If I had to estimate `p`, I'd ask each class of user how many signatures they'd put on chain, and what fraction of those would be SF. I'd weight the answers by the former. One exchange and one Lightning node don't get one vote apiece. And if the exchange can sweep 100 deposits with one signature, it doesn't get 100 votes either.

Here's one thing we can measure, with a fairly heroic set of assumptions.

Take the [script reuse counts published by setherskine](https://gist.github.com/setherskine/54f2e227db39a0a1ad1e32d38c4f205b) for the UTXO set at height 935,000. Restrict to the 82,907,558 outputs above 1,000 sats. Give each distinct script a brand new key with K SF slots. Spend every coin once, one signature per input, SF until you run out.

For the scripts with more than K outputs, subtract K times the number of such scripts from the number of outputs on them. That's how many SL signatures you need.

<div class="table-scroll" markdown="1">

| Slots | Scripts over budget | UTXOs on them | SL spends | SL share |
| --- | ---: | ---: | ---: | ---: |
| 32 | 154,117 | 16,754,229 | 11,822,485 | 14.26% |
| 256 | 7,608 | 6,383,915 | 4,436,267 | 5.35% |

</div>

Those are my calculations from the published counts in `shrincs_policy_alive.json`. I didn't reparse the UTXO set. This tells us something about exhaustion if we carry over that reuse distribution. It tells us very little about wallet policy. E.g., we don't know how many times someone has already signed with a key, let alone how many signatures they handed to someone privately. Please don't use a chain rescan to decide it's safe to reuse a counter.

### Lightning

Lightning is funny here. If there's *anyone* who can maintain state, you'd think it'd be a Lightning node. If I can bound the number of times a key ever signs by protocol, maybe I only want SF. Of course, remembering which commitment I'm on and knowing which one-time keys I've ever signed with are two different requirements.

Take the BIP's example of five signatures a second under a funding key. For a balanced FXMSS tree of depth `d`, you have `2^d` slots and a signature size of `531 + 16d + ceil(min(d,32)/8)` bytes.

<div class="table-scroll" markdown="1">

| Depth | SF bytes | Slots | Days at 5 sig/s |
| --- | ---: | ---: | ---: |
| 16 | 789 | 65,536 | 0.15 |
| 20 | 854 | 1,048,576 | 2.43 |
| 24 | 918 | 16,777,216 | 38.84 |
| 28 | 983 | 268,435,456 | 621.38 |
| 32 | 1047 | 4,294,967,296 | 9,942.05 |

</div>

That bottom row requires generating over four billion WOTS+C pubkeys up front. If you're going to do SF only, I'd like to know how you're rotating the key or getting out of the channel before you run out of slots, including the ones burned on failed attempts.

But consider a hypothetical PQ version of the [BOLT 2](https://github.com/lightning/bolts/blob/master/02-peer-protocol.md#committing-updates-so-far-commitment_signed) / [BOLT 3](https://github.com/lightning/bolts/blob/master/03-transactions.md#commitment-transaction) protocol with two signatures on the funding input.

1. Every signature I send you for your commitment transaction is SL. Likewise every signature you send me for mine.
2. If we cooperatively close, we both sign SF.
3. If I unilaterally close, I already have your SL signature. I add my SF signature.

Assume I still have my signer and a safe slot, and we've dealt with fees for the different witness sizes. Ignore HTLCs and subsequent spends. If the probability of a cooperative close is `c`, the SF fraction on chain is `(1+c)/2`.

We could sign a million times statelessly, sign twice statefully, and have **100% stateful usage on chain** for the funding input.

When do we want to commit to the choice? Suppose you've already given me your signature. Under [P2MR](https://bips.dev/360/#common-signature-message-construction) you've [signed for a particular leaf](https://bips.dev/342/#common-signature-message-extension). If switching from SF to SL changes the leaf, I need your signature for that leaf too. If both choices are in the same leaf and your signature doesn't commit to mine, I can decide at broadcast time. Maybe I want that flexibility. Maybe we'd rather fix the signing method up front so we can budget for fees.

## What I would actually propose

### An SL-only key alongside SHRINCS

One of the [arguments for bundling](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#why-combine-stateful-and-stateless-signatures) is that I can't accidentally give myself an SF key with no way to recover. Ordinary `shrincs_keygen` gives me that protection. But the draft also [allows a key-generation variant to disable either component](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#disabling-a-signing-component). I can set `sl_root` to 16 zero bytes and give myself exactly the footgun we were trying to avoid. Requiring 48 bytes in Script doesn't force me to have a working SL key.

Now turn that around. If I've deliberately disabled SF by setting `sf_root` to 16 zero bytes, why do I have to send you the zeroes?

My starting point would be two key types.

```text
SHRINCS_SL    pk_seed || sl_root
SHRINCS       pk_seed || sl_root || sf_root
```

For the short form I'd reject SF signatures and reconstruct the omitted SF root as a specified constant for message binding. The key type tells me to expect SL, so I can leave off the indicator too. That saves **17 bytes** on each such spend and changes nothing for ordinary SHRINCS. I get 627 transactions in the one-in, two-out block vs. 625. I can also put the short key in a descriptor and know the verifier will reject SF even if I change signing software.

This would need specification and review, including derivation, import and signature binding. Today's verifier expects 48 bytes.

I'd separately be interested in `SHRINCS_SF = pk_seed || sf_root`. E.g., I might want to express in Miniscript that I can spend immediately with SF or use an SL recovery key after a CSV delay. That would make it particularly easy to leave out the recovery branch altogether. We can consider the short SL type independently.

### One script path, two wallets

Suppose I buy a hardware wallet A for stateful signing. I already have a perfectly good stateless wallet B which I'd like to use for recovery. I'd like to take a pubkey from each wallet and put them in *one* script path. Why should I have to set them up together?

A gives me `pk_seed_A || sf_root_A` and B gives me `pk_seed_B || sl_root_B`. These are independently generated keys. `pk_seed` is public. It's the independent **secret** seeds that separate the wallets. We could design a keygen that coordinates on a common public seed. Here I'd like to use the two keys I've already got.

One way of doing this would be a 64-byte paired key, with one CHECKSIG.

```text
<PAIR || pk_seed_A || sf_root_A || pk_seed_B || sl_root_B> OP_CHECKSIG
```

`PAIR` is the one-byte type. The signature indicator tells the verifier which half to use. I'd want signatures bound to the transaction and the entire ordered pair, including both public seeds, their roles and the type. This is a proposed format. You can't just concatenate two pubkeys and feed them to `shrincs_verify`. It lets me keep the per-signer choice in a multisig without exposing an SF-only CHECKSIG.

If we do have both standalone key types there's also a pretty mundane way of doing it in one leaf.

```text
OP_IF <SL_B> OP_ELSE <SF_A> OP_ENDIF OP_CHECKSIG
```

That's 72 bytes of script, two 34-byte pushes and four opcodes. [The selector](https://bips.dev/342/) is one more serialized byte for false (SF) or two for true (SL). Here's the whole input witness and the one-in, two-out block again. Only the shared and paired keys need the SL indicator.

<div class="table-scroll" markdown="1">

| Policy | SF wit. B | SL wit. B | All SF tx/block | All SL tx/block |
| --- | ---: | ---: | ---: | ---: |
| Shared seed, 48 B | 606 | 5,835 | 3,456 | 625 |
| Independent pair, 64 B | 622 | 5,851 | 3,409 | 624 |
| Two leaves, 32 B each | 622 | 5,850 | 3,409 | 624 |
| One IF leaf, 32 B each | 628 | 5,857 | 3,392 | 623 |

</div>

The paired key and the two-leaf tree tie exactly on SF. Either I send you the other 32-byte pubkey or I send you its 32-byte leaf hash. On SL the two-leaf tree wins by the one indicator byte. The IF costs another 6 or 7 bytes over the two-leaf tree depending on the selector. Both one-leaf versions reveal both keys. With two leaves I can keep the unused key hidden.

What do I need to back up? If I drop A in the ocean, I can spend with B and a copy of the public descriptor, including A's pubkey. I don't need A's counter or secret. **B's seed by itself won't tell me what A's pubkey was.** If the requirement is that I be able to regenerate both halves from one seed and the tree parameters, ordinary SHRINCS gives me something extra here. And of course A can spend the coins by itself. Having B doesn't make reusing a one-time key on A safe.

Suppose I pair A with B in one descriptor and with C in another. How many SF counters do I get? **One**, if it's the same SF key. Every SF signature for either pair, or for ordinary SHRINCS with that same SF component, consumes a slot from the same tree. I'd use a fresh SF key per pairing if I couldn't keep all those uses under [one counter](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#on-managing-state).

### Scoped Authorization Delegation

I'd also propose we consider [Scoped Authorization Delegation](https://jeremyrubin.github.io/regscript/guide/text/scoped-authorization-delegation.html) independently of which signature schemes we adopt. This doesn't require RegScript.

Suppose I'm an exchange. I'd like to give every customer a different deposit address and sweep a bunch of them with one signature. I can make deposit i pay to

```text
TapBranch(B, Delegate(0x00 || tag_i))
```

where `tag_i` is a fresh opaque 16-byte value. The selector requests the immediate sibling. The remaining bytes are committed to by the leaf and ignored by the selector.

I spend the first deposit through B with a signature committing to all the inputs and outputs. Every subsequent deposit takes the delegation leaf and proves that its sibling is B. The earlier input actually has to have spent through B. Merely revealing B as a sibling somewhere else doesn't cut it.

Each additional witness is 53 bytes. One byte for the item count, 18 for the length-prefixed leaf, and 34 for the length-prefixed control block.

I'd better be able to recover `tag_i` too. Even spending directly through B requires the hash of the other leaf. I'd derive the tags from backed-up material and a recoverable deposit index, or back them up with the deposit records.

What if the exchange already has a third leaf for recovery? Take `TapBranch(TapBranch(B, Delegate(0x00)), R_i)`. I can bury the tag in the rarely used recovery branch `R_i`, or just use a different recovery pubkey per deposit. Both routine paths already carry the 32-byte hash of `R_i`. Making that branch unique costs **zero extra bytes** on those paths and I can drop the 16-byte tag from the delegation leaf. B stays the same across deposits.

I wouldn't add a level just to do this. With two siblings in the proof each additional witness now costs `53 - 16 + 32 = 69` bytes. I'll stick with the 53-byte version below.

If I also want to avoid signing twice with the same key, let B be a balanced P2MR subtree of 256 different signing keys. Use a fresh one per sweep or replacement while supplies last. This does mean keeping track of which keys I've used. Each of those keys can authorize any deposit in the group. Revealing B links the spends. I'd need a plan for late deposits too.

Let's price that using the same assumptions as above, with one 43-byte output back to the exchange. The first input goes down nine levels, eight inside B and one above it. That adds 290 bytes including the CompactSize change. A depth-zero SF witness is 606 bytes. A delegated SL sweep of N deposits costs `6125 + 53(N-1)` witness bytes. The witness column sums the input witnesses. The whole transaction includes the marker and flag.

<div class="table-scroll" markdown="1">

| 100 deposits | Witness B | Whole tx vB | Sat at 10 sat/vB |
| --- | ---: | ---: | ---: |
| Independent SF | 60,600 | 19,304 | 193,040 |
| Delegated SL | 11,372 | 6,997 | 69,970 |
| Delegated SF | 6,143 | 5,690 | 56,900 |
| Delegated standalone SL | 11,355 | 6,993 | 69,930 |

</div>

With the 48-byte keys on both sides, at **11 deposits** I can sign statelessly once and beat signing statefully for each deposit, even giving every independent signature the 548-byte best case. Give the independent SF keys the 32-byte encoding I just proposed and it takes **12 deposits**.

How many *payments* did we make sweeping those deposits? Zero. So let's also spend those same 100 deposits directly to 100 customers and make one change output. That's 100 inputs and 101 outputs. No conveniently pre-consolidated coin.

![Deposits consolidated per sweep-only block and recipients paid per payout-only block under three different signing policies](/public/shrincs/delegation.png)

<div class="table-scroll" markdown="1">

| Input policy | Sweeps | Deposits | Payout txs | Payments |
| --- | ---: | ---: | ---: | ---: |
| Independent SF | 51 | 5,100 | 42 | 4,200 |
| Delegated SL | 142 | 14,200 | 88 | 8,800 |
| Delegated SF | 175 | 17,500 | 100 | 10,000 |
| Delegated standalone SL | 142 | 14,200 | 88 | 8,800 |

</div>

The first two numbers on each line are for a block full of sweeps. The last two are for a separate block full of payouts. With one SL signature per payout transaction I can pay **8,800 people per block** vs. **4,200** with an independent SF signature per input. If I can do both optimizations I get 10,000.

### Back to the behavioral assumption

Go back to comparing the 48-byte format alone with the two separate 32-byte formats. I can change which one wins without convincing a single additional person to sign statefully.

Take 900 SL-only exchange deposits and 100 ordinary wallet inputs which want both paths. Of those 100, 90 spend statefully. Leave the wallets alone and vary how many deposits the exchange sweeps per signature. Give both encoding designs the same delegation rules. Each exchange sweep costs us 17 extra bytes for a combined key. The 100 wallets save `90 × 16 + 10 × 15 = 1590` bytes between them.

<div class="table-scroll" markdown="1">

| Deposits/sig | Sigs | SF share | Either share | 48 B format saves |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1,000 | 9.00% | 10.00% | -13,710 WU |
| 9 | 200 | 45.00% | 50.00% | -110 WU |
| 10 | 190 | 47.37% | 52.63% | +60 WU |
| 100 | 109 | 82.57% | 91.74% | +1,437 WU |

</div>

Going from nine deposits per signature to ten flips which format wins. At 100, the exchange is responsible for 90% of the inputs and about 8% of the signatures.

I wouldn't read too much into whether we're saving 16 bytes here or there. I *would* be pretty interested in whether the people who expect to use the 5,777-byte signatures are also the people most likely to amortize one over a few hundred inputs.

For people actually building wallets, signing devices, exchanges, Lightning nodes, etc., which of these policies would you put in your descriptors? If you expect to sign statefully, would you want recovery off the same seed or in a different wallet? How many inputs could you cover with one signature?

And for those who'd like to require every SF key to have an SL recovery path, is there a reason you'd object to also having a 32-byte SL-only key?

## Addenda: Consideration for SF-only being helpful in certain contexts.

If I lose my state I can't recover from a static backup with SF-only. Well, take the Lightning funding input above. If I lose my latest commitment and your signature, I already can't close safely on my own. Restoring my SL key doesn't get me your signature back.

What if I lose *just* my SF counter? If I still have to sign at broadcast time, SL can get me out. But suppose we each keep a complete, signed copy of our own current commitment. Now neither of us needs a fresh funding signature to close.

Suppose CHECKSIG can commit to extra data. For Alice's commitment, she sends Bob a hash of her signature. Bob signs the transaction and that hash. Script hashes the signature Alice supplies on the stack and checks both signatures. For Bob's commitment they reverse roles. Either party spending their copy has to provide the exact signature the other committed to. That's a choice of CHECKSIG semantics, independent of SHRINCS.

That won't force either of us to keep a backup. We'd also have to handle [revoked commitments](https://github.com/lightning/bolts/blob/master/02-peer-protocol.md#completing-the-transition-to-the-updated-state-revoke_and_ack) and budget two SF slots per signer per pair of commitments, plus failed attempts.

At depth 24 I save `5,777 - 918 = 4,859` bytes per signature I send you using SF instead of SL. Same saving if that signature goes on chain, holding the rest of the witness fixed. Ordinary SHRINCS already gives us that. Short SF-only keys buy us another **32 witness bytes** once on a two-key close. I can see the appeal here and still sympathize with wanting an SL fallback generally.

<details markdown="1">
<summary>Reproducing the tables and figures</summary>

[Download shrincs.py](/public/shrincs/shrincs.py). Run `python3 shrincs.py --tables-only` with Python 3.10+ for Markdown and CSVs. For the PNGs, install Matplotlib (`python3 -m pip install matplotlib==3.10.8`) and run `python3 shrincs.py`. The script includes the published reuse counts and runs offline. Outputs go in `results/`.

</details>
