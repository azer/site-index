# The file

All numbers are unsigned, 32 bits, little-endian. "Deflated" is raw DEFLATE (RFC 1951), no header.

## Head

| Bytes | What |
|---|---|
| 4 | `BSI1` |
| 4 | Version, 1 |
| 4 | Sites |
| 4 | Keys |
| 4 | Row blocks |
| 4 | Key blocks |
| 4 | Ready prefixes |
| 4 | The day it was built, as 20261228 |
| 8 × 4 | Where each of the seven sections begins, and where the last ends |

## Sections, in order

| # | Section | What |
|---|---|---|
| 1 | Row index | Row blocks + 1 numbers: where each block begins in section 2 |
| 2 | Rows | Blocks of 64 sites, each deflated. A site is two lines: its host, and its name or nothing. A host that is a part of a site has a stroke before that site: `docs./google.com` is the host `docs.google.com` of the site `google.com`. Sites are in order of rank; the row number is the rank |
| 3 | Key index | Key blocks + 1 numbers: where each block begins in section 6 |
| 4 | First key index | Key blocks + 1 numbers: where each block's first key begins in section 5 |
| 5 | First keys | The first key of every block, one after another, for the binary search |
| 6 | Keys | Blocks of 64 keys, each deflated. A key is a line: the key, a tab, a number in decimal. Keys are sorted by their bytes. The number is `row × 4`, plus 2 when the site answers only to its whole name, plus 1 when the key begins at a later word of the name |
| 7 | Ready prefixes | One deflated text. A line is a prefix, a tab, and up to 8 numbers of the same kind with commas between, best first. These are the prefixes with more than 512 keys |

## Looking up

1. Make the typed text plain: lower case, accents off, everything but letters and digits to a space, single spaces.
2. If it is a ready prefix, those are the rows.
3. Else find the last block whose first key is not after it, and read keys until one does not begin with it. There are at most 512.
4. Leave out a key of a site that answers only to its whole name, unless the key equals what was typed.
5. A key's worth is its row; shifted left by 3 when it begins at a later word; shifted right by 6 when it equals what was typed. The lowest are the best.
6. One row for a site and its parts, unless more than one word was typed.
7. For text with spaces, do the same with the spaces removed, and merge.
