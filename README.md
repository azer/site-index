# Site index

One small file that answers "which site is called this?" with no network: someone types `github`, `new york times` or `hacker news`, and gets the address.

It is built from public lists and read by a browser as the person types. Nothing about what is typed leaves the machine.

**Status:** a prototype (2026-12-28). It builds, it is measured, and it is not yet used by anything.

## Measured

On an M1 Pro, with the lists of 2026-12-28.

| | Full | Core |
|---|---|---|
| Sites | 1,292,026 | 100,000 |
| With a name beyond the host's | 93,353 | 14,833 |
| File | 36.8 MB | 4.6 MB |
| A lookup, in the middle | 0.07 ms | 0.08 ms |
| A lookup, at worst | 1.7 ms | 0.7 ms |
| Of 221 names typed whole, the site is the first row | 204 (92 %) | 205 (92 %) |
| Of the same typed to half their length, it is among three rows | 161 (72 %) | 163 (73 %) |
| Time to build | 51 s | 10 s |

The names are in `test/sites.tsv`, written by hand before the index was tuned on them. Most of what is left is a matter of opinion (`notion` gives notion.com, the test wants notion.so; `bmw` gives bmw.de) and a few are wrong (`zeit` gives vercel.com, after a former name of Vercel).

## What is not good yet

| What | Why | Way out |
|---|---|---|
| **The file is 2 to 3 times larger than planned** (10 to 15 MB were hoped for) | Every way to begin a name is stored as a key of its own, and its number beside it as text | Sort the sites by host, so that the main key is the row itself; numbers in binary. Estimated to halve it |
| Some names shown are wrong (`toyota.com` is "Toyota GR Yaris Rally2") | Several things in Wikidata claim one website, and the best known is not always the owner | Show a name only when it fits the host, or when a person confirmed it in `names/` |
| Parts of one site crowd the rows (`goo` gives Google, Google One, Google Docs) | Each origin is a site here | One row for a site, unless the part itself is typed |
| A site Chrome's list ranks high can stand before the one meant (`mercedes` gives mercedes-benz.com.vn) | The two rankings disagree, and neither knows what is meant | Prefer the site Wikidata names; prefer the region of the reader |
| Adult and gambling sites are in it like any other | No list of them is used yet | A list at build time, and a rule that they only answer to their whole name |
| Only phishing sites are left out | The one blocklist that needs no account | The malware lists a browser already ships |
| English names only | The first query asked for English | The other languages of Wikidata, by region |

## How it is made

```
build/fetch.sh                                   # the public lists, into data/  (about 400 MB)
python3 build/build.py --out out/sites.bsi       # the full index
python3 build/build.py --out out/core.bsi --limit 100000
```

| Source | What it gives | Licence, to be confirmed before anything ships |
|---|---|---|
| [Chrome UX Report](https://developer.chrome.com/docs/crux), by way of [crux-top-lists](https://github.com/zakird/crux-top-lists) | The origins people visit with Chrome, in rank buckets | CC BY-SA 4.0 |
| [Tranco](https://tranco-list.eu) | A ranking of a million domains | Free to use, asks to be cited |
| [Wikidata](https://www.wikidata.org), by way of [QLever](https://qlever.dev) | The official website of things, and what they are called | CC0 |
| [Public Suffix List](https://publicsuffix.org) | Where a site's name ends | MPL 2.0 |
| [Phishing Army](https://phishing.army) | Sites to leave out | CC BY-NC 4.0: **not for commercial use, so it must be replaced or cleared** |

The rules, in short:

- **Which sites:** every https origin of Chrome's list, and the domains of Tranco's first 500,000 that Chrome's list lacks.
- **In which order:** by both rankings together, Tranco counting one and a half times. A site only one list knows stands far behind. A part of a site (`docs.google.com`) stands behind whole sites.
- **Names:** the words of the host; the name and other names of the Wikidata entry whose official website is the site's front page; the lines in `names/names.tsv`.
- **Keys:** a name can be typed from its start, from any later word, and as one word (`stack overflow` and `stackoverflow`). The whole name counts as a site 64 times more popular; a later word as one 8 times less.

## How to read it

`reader/SiteIndex.swift` is one file with no dependency beyond Foundation and Compression. `FORMAT.md` describes the file for anyone who wants to read it elsewhere.

```
swiftc -O reader/SiteIndex.swift reader/main.swift -o out/site-index
out/site-index out/sites.bsi find new york times
out/site-index out/sites.bsi check test/sites.tsv
out/site-index out/sites.bsi time
```

## How to help

- **A name is missing** (`HN` for Hacker News): add a line to `names/names.tsv`. A line can name a site that is in the index; it cannot add one.
- **A site should not be there:** add it to `names/blocked.txt`, with the reason.
- **A name leads to the wrong site:** add the name and the right site to `test/sites.tsv`. Then it is counted, and stays counted.

A line in `names/` is a claim on what people will be sent to. Each is read by a person before it is merged.
