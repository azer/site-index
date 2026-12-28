# The file

Version 2. All numbers are unsigned, 32 bits, little-endian. "Deflated" is raw DEFLATE (RFC 1951), no header.

A row is a site. Rows are sorted by their own key: the words of the host, as someone would type them. So a site is found by its host's name with no key stored for it; only its other names, and the later words of its names, are keys.

## Head

| Bytes | What |
|---|---|
| 4 | `BSI2` |
| 4 | Version, 2 |
| 4 | Sites |
| 4 | Keys |
| 4 | Row blocks |
| 4 | Key blocks |
| 4 | Ready prefixes |
| 4 | The day it was built, as 20261228 |
| 11 × 4 | Where each of the ten sections begins, and where the last ends |

## Sections, in order

| # | Section | What |
|---|---|---|
| 1 | How well known | One byte for each row: `round(8 × log2(rank + 1))`, 0 for the best known site. Padded to four bytes |
| 2 | Row index | Row blocks + 1 numbers: where each block begins in section 5 |
| 3 | First row key index | Row blocks + 1 numbers: where each block's first key begins in section 4 |
| 4 | First row keys | The key of the first row of every block, one after another |
| 5 | Rows | Blocks of 64 sites, each deflated. A site is two lines: its host, and its name or nothing |
| 6 | Key index | As 2, for section 9 |
| 7 | First key index | As 3, for section 8 |
| 8 | First keys | As 4 |
| 9 | Keys | Blocks of 64 keys, each deflated. A key is a line: the key, a tab, a number in decimal. Sorted by their bytes. The number is `row × 2`, plus 1 when the key begins at a later word of a name |
| 10 | Ready prefixes | One deflated text. A line is a prefix, a tab, and up to 8 such numbers with commas between, best first. These are the prefixes with more than 512 rows and keys |

## The host line

`github|com` is github.com. The bar stands before the public suffix. A host that is a part of a site has a stroke before that site: `docs./google|com` is `docs.google.com`, a part of `google.com`; `www./bbc|co.uk` is `www.bbc.co.uk`.

The row's own key is what stands before the bar, without a `www` part, every run of other characters than `a-z0-9` as one space: `docs google`, `bbc`, `deutsche bank`.

## Looking up

1. Make the typed text plain: lower case, accents off, everything but letters and digits to a space, single spaces.
2. If it is a ready prefix, those are the rows, in order.
3. Else find, by the first keys, where rows whose own key begins with it start, and read on until one does not. Do the same in the keys. There are at most 512 together.
4. The worth of a find is the row's byte; plus 24 when the key begins at a later word; minus 48 when the row's own key equals what was typed, minus 32 when another key does. Of two with the same worth, the row's own key comes first. The lowest are the best.
5. One row for a site and its parts, unless more than one word was typed.
6. For text with spaces, do the same with the spaces removed, and merge.

## The signature

`sites.bsi.sig` and `core.bsi.sig` are Ed25519 signatures of the whole file, 64 bytes. The public key is in the README.
