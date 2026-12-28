# Site index

One small file that answers "which site is called this?" with no network: someone types `github`, `new york times` or `hacker news`, and gets the address.

It is built from public lists and read by a browser as the person types. Nothing about what is typed leaves the machine.

**Status:** early (2026-12-28). The code is MIT; the built files are CC BY-SA 4.0 (`DATA.md`). [Bare](https://github.com/azer) reads it.

## Measured

On an M1 Pro, with the lists of 2026-12-28.

| | Full | Core |
|---|---|---|
| Sites | 1,142,160 | 49,807 |
| With a name beyond the host's | 43,043 | 9,250 |
| File | 17.9 MB | 2.8 MB |
| A lookup, in the middle | 0.1 ms | 0.2 ms |
| A lookup, at worst | 2.5 ms | 0.9 ms |
| Of 221 names typed whole, the site is the first row | 209 (94 %) | 208 (94 %) |
| Of the same typed to half their length, it is among three rows | 171 (77 %) | 174 (78 %) |

The names are in `test/sites.tsv`, written by hand. Most of what is left is a matter of opinion (`notion` gives notion.com, the test wants notion.so; `bmw` gives bmw.de). `test/never.tsv` holds what must lead to no adult or gambling site.

The core does as well as the full file on names people know. The full file adds the long tail.

## What is not in it

**Adult and gambling sites are left out**, and so are sites on lists of malware, phishing, scams and fraud. Each release carries `left-out.txt`: the 3,000 best-known sites that were left out, and why.

| How | What |
|---|---|
| Lists | The adult and gambling lists of [The Block List Project](https://github.com/blocklistproject/Lists), always. Its lists of harmful sites only for sites the web links to little (beyond the first 100,000 of Majestic): those lists also name many sites that are merely large |
| Names | Hosts that say what they are: `casino`, `poker`, `xxx`, a `bet` that stands alone, and the like. The rules are at the top of `build/build.py` |
| By hand | `names/blocked.txt` leaves a site out. `names/allowed.txt` keeps one in that a list or a rule got wrong |

No list is complete. A site of this kind that is in the index is a bug: open an issue, or add a line to `names/blocked.txt`.

## What is not good yet

| What | Why | Way out |
|---|---|---|
| A country's site can stand before the one meant (`bmw` gives bmw.de) | The rankings say it is visited more, and do not know who asks | The region of the reader |
| Rules by name leave out some sites wrongly, and miss others | A word in a host is a weak sign | Better lists; `names/allowed.txt` and `names/blocked.txt` meanwhile |
| Names in 15 languages, but shown in English | The name shown is the English one | The language of the reader |
| The key that signs the releases is a secret of this repository | It guards a download against being swapped on its way, not against someone who can change the repository | A key kept off the build machine |

## How it is made

```
build/fetch.sh                                   # the public lists, into data/  (about 700 MB)
python3 build/build.py --out out/sites.bsi --left-out out/left-out.txt
python3 build/build.py --out out/core.bsi --limit 50000
```

A job builds both on the first of each month, signs them and attaches them to a release (`.github/workflows/build.yml`). It refuses to release an index that finds fewer than 88 of 100 test names, or one that finds a site from `test/never.tsv`.

Where the data comes from, and under which terms the built files are offered: `DATA.md`.

The rules, in short:

- **Which sites:** every https origin of Chrome's list, and the domains of Majestic's first 300,000 that Chrome's list lacks.
- **In which order:** by both rankings together, Majestic counting one and a half times. A site only one list knows stands far behind. A name under `.com` and its like, and a site whose owner Wikidata knows, stand a little further forward. A site stands before its parts (`wikipedia.org` before `de.wikipedia.org`).
- **Names:** the words of the host; the name and other names of the Wikidata entry whose official website is the site's front page, when that entry is in ten languages or named as the host is; the names of the well-known ones in 14 more languages; the lines in `names/names.tsv`. Another name that is some other site's own name is not taken.
- **Keys:** a name can be typed from its start, from any later word, and as one word (`stack overflow` and `stackoverflow`). The whole name of the host counts as a site 64 times better known, the whole of another name as one 16 times, a later word as one 8 times less.
- **One row for a site and its parts**, unless more than one word is typed (`google docs`).

## How to read it

`reader/SiteIndex.swift` is one file with no dependency beyond Foundation and Compression. `FORMAT.md` describes the file for anyone who wants to read it elsewhere.

```
swiftc -O reader/SiteIndex.swift reader/main.swift -o out/site-index
out/site-index out/sites.bsi find new york times
out/site-index out/sites.bsi check test/sites.tsv
out/site-index out/sites.bsi none test/never.tsv
out/site-index out/sites.bsi time
```

Each released file has an Ed25519 signature beside it (`sites.bsi.sig`). The public key, in base64:

```
GeQF36sjmbFaq5xZzkqSQFBABPhhfPX+ycy55f+siGk=
```

## How to help

- **A name is missing** (`HN` for Hacker News): add a line to `names/names.tsv`. A line can name a site that is in the index; it cannot add one.
- **A site should not be there:** add it to `names/blocked.txt`, with the reason.
- **A site is left out wrongly:** add it to `names/allowed.txt`, with the reason.
- **A name leads to the wrong site:** add the name and the right site to `test/sites.tsv`. Then it is counted, and stays counted.

A line in `names/` is a claim on what people will be sent to. Each is read by a person before it is merged.
