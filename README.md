# Site index

One small file that answers "which site is called this?" with no network: someone types `github`, `new york times` or `hacker news`, and gets the address.

It is built from public lists and read by a browser as the person types. Nothing about what is typed leaves the machine.

**Status:** early (2026-12-28). It builds and is measured. The code is MIT; the built files are CC BY-SA 4.0 (`DATA.md`).

## Measured

On an M1 Pro, with the lists of 2026-12-28.

| | Full | Core |
|---|---|---|
| Sites | 1,206,309 | 50,000 |
| With a name beyond the host's | 43,033 | 7,220 |
| File | 32.1 MB | 2.7 MB |
| A lookup, in the middle | 0.07 ms | 0.08 ms |
| Of 221 names typed whole, the site is the first row | 206 (93 %) | 207 (93 %) |
| Of the same typed to half their length, it is among three rows | 167 (75 %) | 172 (77 %) |
| Time to build | 45 s | 8 s |

The names are in `test/sites.tsv`, written by hand. Most of what is left is a matter of opinion (`notion` gives notion.com, the test wants notion.so; `bmw` gives bmw.de), and a few are wrong (`mercedes` gives mercedes-benz.com.vn, `jira` a server of Adobe's).

The core does as well as the full file on names people know. The full file adds the long tail.

## What is not good yet

| What | Why | Way out |
|---|---|---|
| **The full file is 2 to 3 times larger than hoped** (10 to 15 MB) | Every way to begin a name is a key of its own, with its number beside it as text | Sort the sites by host, so that the main key is the row itself; numbers in binary. Estimated to halve it |
| **No list of harmful sites is applied** | Those that need no account forbid commercial use, or pass such terms on | A list with a free licence, or the ones a browser already ships. Until then the rankings are the only guard: a site must be visited or linked to a lot to be in |
| A country's site can stand before the one meant (`mercedes`, `bmw`) | The rankings do not know what is meant | Prefer the site Wikidata names; prefer the region of the reader |
| A part of a site can stand for the site (`wikip` gives de.wikipedia.org) | The part is visited more than the front page | Let the site itself stand for its parts |
| Gambling sites are in it like any other | Only a list of adult sites is used | A list with a clear licence |
| English names only | The query asks for English | The other languages of Wikidata, by region |
| The files are not signed | No key yet | A signature made off the build machine, checked by the reader's host |

## How it is made

```
build/fetch.sh                                   # the public lists, into data/  (about 450 MB)
python3 build/build.py --out out/sites.bsi       # the full index
python3 build/build.py --out out/core.bsi --limit 50000
```

A job builds both on the first of each month and attaches them to a release (`.github/workflows/build.yml`). It refuses to release an index that finds fewer than 85 of 100 test names.

Where the data comes from, and under which terms the built files are offered: `DATA.md`.

The rules, in short:

- **Which sites:** every https origin of Chrome's list, and the domains of Majestic's first 300,000 that Chrome's list lacks.
- **In which order:** by both rankings together, Majestic counting one and a half times. A site only one list knows stands far behind. A part of a site (`docs.google.com`) stands behind whole sites.
- **Names:** the words of the host; the name and other names of the Wikidata entry whose official website is the site's front page, when that entry is in ten languages or named as the host is; the lines in `names/names.tsv`. Another name that is some other site's own name is not taken.
- **Keys:** a name can be typed from its start, from any later word, and as one word (`stack overflow` and `stackoverflow`). The whole name counts as a site 64 times more popular; a later word as one 8 times less.
- **One row for a site and its parts**, unless more than one word is typed (`google docs`).
- **Adult sites answer only to their whole name**, never to its beginning.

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
- **A site should answer only to its whole name:** add it to `names/quiet.txt`.
- **A name leads to the wrong site:** add the name and the right site to `test/sites.tsv`. Then it is counted, and stays counted.

A line in `names/` is a claim on what people will be sent to. Each is read by a person before it is merged.
