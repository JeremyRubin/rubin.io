---
comments: True
disqusId: 76739220bf6262375b717210fb86703cb63af838
layout: post
title: "SHRINCS: How to 'Splain your RandGen"
date: 2026-12-18
abstract: "A hardware wallet can recover a derivation path from a SHRINCS public key without adding witness bytes."
---

Suppose I hand my hardware wallet a PSBT with one of my SHRINCS public keys, but the key origin information is missing. How did I generate that key?

I'd like my wallet to be able to tell me “account 7, change, child 42, unbalanced tree of depth 31” with one AES decryption. It should then take one SHRINCS key generation to check the answer.

Following [the discussion of deriving SHRINCS keys from a BIP39 seed](https://delvingbitcoin.org/t/deriving-shrincs-keys-from-a-bip39-seed-phrase/3583), I think we can get that reverse lookup for zero additional witness bytes. The trick is to make part of the randomness we feed into key generation explain where it came from.

## Encrypt the path

In the [SHRINCS draft, v0.2.0](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#shrincs-keys), the caller supplies three 16-byte seeds. One of them, `pk_seed`, gets copied verbatim into the public key.

```text
seed = sk_seed || sk_prf  || pk_seed
pk   = pk_seed || sl_root || sf_root
```

`pk_seed` is exactly one AES block. Use AES as a keyed permutation and put the ciphertext directly in `pk_seed`. There's no IV or additional field to serialize. I'll use AES-256, which has the same block size as AES-128.

Derive two 256-bit keys, `K_loc` and `K_sign`, from the wallet master secret with separate KDF labels. Scope both to the network, wallet policy and encoding version. For concreteness, pack a path and the two FXMSS structure bytes into an eight-byte string `d`, most significant bit first.

<div class="table-scroll" markdown="1">

| Field | Bits |
|---|---:|
| Account | 16 |
| Receive (0) or change (1) | 1 |
| Child index | 31 |
| FXMSS shape | 8 |
| FXMSS depth | 8 |

</div>

```text
pk_seed           = AES256_EncryptBlock(K_loc, d || zeros(8))
sk_seed || sk_prf = HMAC_SHA256(K_sign, d)
sk, pk            = shrincs_keygen(sk_seed || sk_prf || pk_seed, d[6:8])
```

Here `zeros(8)` means eight zero bytes. I include the tree structure in both derivations because changing the tree changes which key I'm asking for. The reverse lookup takes the first 16 bytes of the public key.

```text
d || check = AES256_DecryptBlock(K_loc, pk[0:16])
if check != zeros(8): skip this key
```

**Determinism is the point.** Given the same wallet secrets and path, I can always regenerate the same key. Under one `K_loc`, two distinct paths cannot produce the same `pk_seed`. A truncated HMAC would give me determinism too, but I'd have to try candidate paths or maintain an index. AES gives me the inverse.

[Zcash ZIP 32](https://zips.z.cash/zip-0032) uses a similar trick to permute 88-bit diversifier indices. They need format-preserving encryption to fit 88 bits. We happen to have 128.

## What can I recover?

<div class="table-scroll" markdown="1">

| What I give my wallet | What it can do |
|---|---|
| The path `d` | Regenerate the key pair using the wallet secrets. |
| The public key | Decrypt the first 16 bytes, recover a candidate path, regenerate and check the full key. |
| Only `H(d)` | Try plausible paths and compare hashes. The digest can't be substituted for `d`. |
| Only a P2MR output | Derive candidate scripts and compare Merkle roots, or consult a wallet index. |

</div>

This last part is familiar from [BIP32](https://github.com/bitcoin/bips/blob/master/bip-0032.mediawiki) wallets. A [P2WPKH output](https://github.com/bitcoin/bips/blob/master/bip-0141.mediawiki#p2wpkh) contains a public-key hash. A [Taproot output](https://github.com/bitcoin/bips/blob/master/bip-0341.mediawiki) contains a tweaked output key. Neither tells you the BIP32 path. Likewise, [P2MR](https://github.com/bitcoin/bips/blob/master/bip-0360.mediawiki#script-validation) commits to the script tree. Its Merkle root isn't the encrypted path.

So this helps when I have a script in a PSBT, a saved public key, or a revealed leaf. It doesn't eliminate gap limits or give me an xpub.

One further distinction is critical for SHRINCS. **Recovering a path tells me nothing about how many times I've signed.** A missing counter must never mean “start at zero.” If I lose the state, the [draft's state management rules](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#on-managing-state) require me to use the stateless path.

## Why waste 64 bits on zeroes?

When I decrypt an unrelated public seed I want to reject it before doing a keygen. The [draft's cost table](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#key-generation) puts UXMSS depth 31 at 309,054 SHA-256 compressions and BXMSS depth 12 at 2,430,462. Even if I can afford one, I'd rather skip a million.

I wondered whether I'd do better by using a checksum. Let `m` be a payload of `128 − c` bits. Compare these two AES plaintexts.

```text
m || c zero bits
m || first_c_bits(SHA256(m))
```

**They're exactly tied.** For every possible `m`, each rule accepts exactly one suffix. Each therefore accepts `2^(128 − c)` out of `2^128` blocks. AES decryption permutes those blocks, so a uniformly random unrelated seed passes either test with probability **2⁻ᶜ**. The hash needn't even be collision resistant for this argument. The first rule is just a constant checksum.

The wallet can pick the tradeoff when defining its encoding.

<div class="table-scroll" markdown="1">

| Check bits | Available payload bits | Expected false positives per million unrelated seeds |
|---:|---:|---:|
| 8 | 120 | 3,906 |
| 16 | 112 | 15.26 |
| 24 | 104 | 0.060 |
| 32 | 96 | 0.000233 |
| 64 | 64 | 5.42 × 10⁻¹⁴ |

</div>

Those are extra candidates before any path or policy checks. If I keep my 64-bit path, use a 16-bit checksum and also require the remaining 48 bits to be zero, I still have 64 check bits. I get the 16-bit rate if I let those other 48 bits vary freely. For example, I could use them to encode additional derivation levels.

I'd use zeroes. They're cheaper to check. Either way, anyone can copy a valid `pk_seed` onto two unrelated roots. Validate the account and tree parameters against local limits **before** keygen, compare all 48 public-key bytes, then check the spending policy before treating an output as change.

## Can we reduce this to AES security?

The [specified keygen](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#shrincs_keygen) asks for 48 bytes from a cryptographically secure RNG. This wallet convention changes how those bytes are generated. Verification stays exactly the same. What if someone could forge more often because I generated 16 of those bytes by encrypting a path?

Give me a black box `O` that implements either AES-256 under a secret random key or a uniformly random permutation of 128-bit blocks. I'll run the alleged forger against a wallet that uses

```text
pk_seed = O(d || zeros(8))
```

I can generate the other 32 bytes myself, build both trees, answer signing requests and check for a valid signature on a fresh message under one of the generated keys. I never need the AES key. If the forger succeeds more often in the AES world, I guess AES on a successful forgery and a random permutation otherwise. **The difference in success probabilities is my distinguishing advantage.** I don't have to decrypt an arbitrary ciphertext or recover the AES key.

Here's the reduction sketch for one wallet. Assume independent uniform secret keys to start with, classical derivation and signing queries, and at most `q` distinct valid paths. Compare against ordinary multi-key SHRINCS using the same tree choices and signing limits. In every experiment, requesting a path twice returns the same key with the same ongoing signing state.

1. Replace HMAC-SHA256 with a random function. Any change in success distinguishes HMAC from a random function (the PRF experiment). Now each new path gets 32 independent random secret bytes.
2. Replace AES with a random permutation using the argument above. Each new path now gets a uniform 16-byte public seed **without replacement**. The forger can even choose valid paths adaptively, since the pseudorandom permutation (PRP) experiment lets me choose the inputs to `O`.
3. Ordinary random keygen draws public seeds **with replacement**. By the [PRP/PRF switching lemma](https://web.cs.ucdavis.edu/~rogaway/classes/227/spring05/book/main.pdf#page=79), the difference in success is at most `q(q−1)/2^129`.

For forgery there's a slightly nicer bound. Imagine sampling a list of `q` independent public seeds up front and using the next one for each new path. Call the event that the list has no repeats `D`. Conditioning on `D` gives exactly the without-replacement experiment, even if the forger stops early. For the event `F` that a forgery succeeds,

```text
Pr[F | D] ≤ Pr[F] / Pr[D]
Pr[D]     ≥ 1 − q(q−1)/2^129
```

So, writing `p_random` for the ordinary multi-key forgery probability, we get

```text
p_wallet ≤ Adv_PRF(HMAC) + Adv_PRP(AES) + p_random / Pr[D]
```

At a million paths the correction to `p_random` is a factor of about 1 + 1.47 × 10⁻²⁷. Only the two computational distinguishing advantages are additive in this version.

This is an argument about the extra forgery risk of the derivation. It assumes the KDF gives us effectively independent keys, which costs its own distinguishing term if we start from a single master seed. It also assumes the forger sees public keys and signatures. I can't use this forward-only simulation if the device reports the results of decrypting arbitrary seeds or if I hand out `K_loc`. A holder of `K_loc` can read paths, link keys and manufacture seeds that pass the filter. I'd keep it private.

## Test vector

For account 7, change index 42, UXMSS depth 31, I get the following using the draft's keygen. All values are hex.

```text
K_loc     = 000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f
K_sign    = 202122232425262728292a2b2c2d2e2f303132333435363738393a3b3c3d3e3f
AES input = 00078000002a001f0000000000000000

pk_seed   = 1ab250a243d74fba9aef96153159fa4f
sl_root   = 9cd3b4dd32210d7f3fec3faef516ed1e
sf_root   = cb81c303c08dbf52909a626d648a64d5
```

## Two tempting variations

I originally considered encrypting an arbitrary 16-byte message for Bob in `pk_seed`. If Bob knows the key and can specify the message, he can pick the public seed outright. Even without the key, repeated messages force repeats. For disclosure I'd generate my key independently and derive a document encryption key from a separate shared secret and the public key, e.g. `HMAC_SHA256(K_AB, "SHRINCS/document/v1" || pk)`. Bob can decrypt as soon as he sees the public key, possibly in a PSBT before broadcast.

The draft also [allows replacing a disabled component's root](https://github.com/SHRINCS/shrincs-bip/blob/main/SHRINCS.md#disabling-a-signing-component). I'd be more cautious about putting ciphertext there. The verifier still accepts a signature that reconstructs that root. For an independently fixed target this is a preimage-like problem. An arbitrary collision doesn't suffice. If someone else gets to select the resulting root, how do I know they don't already have a signing key for it? The reduction above keeps both roots honestly generated.

I'd be curious which fields other wallet authors would spend the 128 bits on. How often do you find yourself with the public key but missing its origin, and how many extra key generations could your signer tolerate when scanning?
