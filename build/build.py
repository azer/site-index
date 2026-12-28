"""Builds the site index: one file that answers "which site is called this?".

  python3 build/build.py --out out/sites.bsi [--limit 100000]

Sources, in data/ (see build/fetch.sh): the Chrome UX Report's origins, the
Majestic Million, Wikidata's official websites, the public suffix list, a list
of adult sites, and the hand-kept files in names/. The format is described in FORMAT.md.
"""
import argparse, collections, csv, glob, gzip, heapq, io, os, struct, sys, time, unicodedata, zipfile, zlib
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
NAMES = os.path.join(HERE, "..", "names")
ROWS_PER_BLOCK = 64
KEYS_PER_BLOCK = 64
HOT = 512        # a prefix with more keys than this has its best rows kept ready
BEST = 8         # so many
MAX_KEY = 48     # bytes
MAX_WORDS = 6
INNER = 3        # a match inside a name counts as a site this many doublings less popular
EXACT = 6        # and the whole name as one so many doublings more popular
LINKED_ONLY = 300_000  # sites Chrome's list does not have are taken from so far down Majestic's
KNOWN = 10       # a Wikidata entry in fewer languages than this names a site only when it is named as the host is
WIDE = 300_000   # only so many sites are found by a later word of their name too


def normal(text):
    """The same in the reader: lower case, no accents, only letters and digits, one space between words."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(" " if not c.isalnum() else c for c in text if not unicodedata.combining(c))
    return " ".join(text.split())


class Suffixes:
    """The public suffix list: where the name of a site ends and "co.uk" begins."""
    def __init__(self, path):
        self.rules, self.wild, self.but = set(), set(), set()
        for line in open(path, encoding="utf-8"):
            line = line.split("//")[0].strip()
            if not line: continue
            if line.startswith("!"): self.but.add(line[1:])
            elif line.startswith("*."): self.wild.add(line[2:])
            else: self.rules.add(line)

    def split(self, host):
        """("news", "ycombinator", "com") -> (["news"], "ycombinator", "com"); None when the host is a suffix itself."""
        labels = host.split(".")
        for i in range(len(labels)):
            rest = ".".join(labels[i:])
            if rest in self.but: i += 1; break
            if rest in self.rules: break
            if ".".join(labels[i + 1:]) in self.wild and i + 1 < len(labels): break
        else:
            i = len(labels) - 1
        if i == 0: return None
        return labels[:i - 1], labels[i - 1], ".".join(labels[i:])


def read_linked():
    """The Majestic Million: domains by how many others link to them."""
    with open(os.path.join(DATA, "majestic.csv"), encoding="utf-8") as lines:
        next(lines)
        return {row[2]: int(row[0]) for row in csv.reader(lines)}


def read_crux():
    with gzip.open(os.path.join(DATA, "crux.csv.gz"), "rt", encoding="utf-8") as lines:
        next(lines)
        for line in lines:
            origin, rank = line.rstrip("\n").rsplit(",", 1)
            yield origin, int(rank)


def read_hosts(folder, hand):
    """Hosts from lists in a folder of data/ and from a hand-kept file: one on a line, also in the form of a hosts file."""
    blocked = set()
    for path in glob.glob(os.path.join(DATA, folder, "*.txt")) + [os.path.join(NAMES, hand)]:
        if not os.path.exists(path): continue
        for line in open(path, encoding="utf-8", errors="replace"):
            line = line.split("#")[0].strip().lower()
            if line: blocked.add(line.split()[-1])
    return blocked


def bare(host):
    return host[4:] if host.startswith("www.") else host


def literal(text):
    """"The \\"Times\\""@en -> The "Times"."""
    if not text.startswith('"'): return ""
    return text[1:text.rindex('"')].replace('\\"', '"').replace("\\\\", "\\").replace("\t", " ").strip()


def read_wikidata():
    """host -> the names of the best known thing whose official website is its front page: its name first, then what else it is called."""
    best = {}
    for line in open(os.path.join(DATA, "wikidata.tsv"), encoding="utf-8"):
        parts = line.rstrip("\n").split("\t")
        if len(parts) != 4 or not parts[0].startswith("<"): continue
        item, url, label, links = parts[0], parts[1].strip("<>"), literal(parts[2]), parts[3]
        try: where = urlsplit(url)
        except ValueError: continue
        if not label or where.path not in ("", "/") or where.query or not where.hostname: continue
        host, links = bare(where.hostname.lower()), int(links) if links.isdigit() else 0
        # "Toyota" before "Toyota GR Yaris Rally2" for toyota.com: the thing named as the site is, then the best known.
        fit = (normal(label).replace(" ", "") == host.split(".")[0].replace("-", ""), links)
        if not fit[0] and links < KNOWN: continue
        if host not in best or fit > best[host][2]: best[host] = (item, label, fit)
    owner = {item: host for host, (item, _, _) in best.items()}
    names = {host: [label] for host, (_, label, _) in best.items()}
    path = os.path.join(DATA, "wikidata-aliases.tsv")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            item, _, alias = line.rstrip("\n").partition("\t")
            host, alias = owner.get(item), literal(alias)
            # A short other name is a claim on a word many share ("mail", "x"): only what is long enough to be one's own.
            if host and len(normal(alias)) >= 3 and len(names[host]) < 6: names[host].append(alias)
    return names


def read_hand():
    """names/names.tsv: host, tab, name. Several lines for one host give it several names."""
    hand = collections.defaultdict(list)
    path = os.path.join(NAMES, "names.tsv")
    if os.path.exists(path):
        for number, line in enumerate(open(path, encoding="utf-8"), 1):
            line = line.split("#")[0].rstrip()
            if not line: continue
            host, _, name = line.partition("\t")
            if not name.strip(): sys.exit("names/names.tsv line %d: a host, a tab, a name" % number)
            hand[bare(host.strip().lower())].append(name.strip())
    return hand


def keys_of(text):
    """Every way to begin typing this name: from its start, and from each later word."""
    words = normal(text).split()[:MAX_WORDS]
    if not words: return
    first = 1 if words[0] == "the" and len(words) > 1 else 0
    for i in range(len(words)):
        yield " ".join(words[i:]), 0 if i <= first else 1
    if len(words) > 1: yield "".join(words[first:]), 0


def varblocks(items, per, encode):
    """Deflated blocks of so many items each, and where each starts."""
    blocks, offsets, at = [], [0], 0
    for i in range(0, len(items), per):
        raw = zlib.compressobj(9, zlib.DEFLATED, -15)
        block = raw.compress(encode(items[i:i + per])) + raw.flush()
        blocks.append(block); at += len(block); offsets.append(at)
    return b"".join(blocks), offsets


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=0, help="only the first so many sites")
    parser.add_argument("--date", type=int, default=int(time.strftime("%Y%m%d")))
    args = parser.parse_args()
    started = time.time()

    suffixes, tranco = Suffixes(os.path.join(DATA, "psl.dat")), read_linked()
    blocked, quiet = read_hosts("blocked", "blocked.txt"), read_hosts("quiet", "quiet.txt")
    names, hand = read_wikidata(), read_hand()

    # Which sites: where people go with Chrome (CrUX), and what the web links to most (Majestic).
    # In which order: by both together. A site only one of them knows stands far behind one both do.
    import math
    def place(bucket, rank): return math.log(bucket or 3_000_000) + 1.5 * math.log(rank or 3_000_000)
    sites, seen, homes, dropped = [], set(), set(), collections.Counter()
    def take(host, bucket):
        short = bare(host)
        if short in seen: dropped["twice"] += 1; return
        parts = suffixes.split(short)
        if parts is None: dropped["only a suffix"] += 1; return
        subs, label, suffix = parts
        home = label + "." + suffix
        if short in blocked or home in blocked: dropped["blocked"] += 1; return
        seen.add(short)
        if not subs: homes.add(home)
        # A part of a site (docs.google.com) comes after the site itself: the name is the whole site's first.
        sites.append((place(bucket, tranco.get(home)) + (3 if subs else 0), len(short), host, subs, label, home))
    for origin, bucket in read_crux():
        if not origin.startswith("https://"): dropped["not https"] += 1; continue
        host = origin[8:].lower()
        if ":" in host or host.replace(".", "").isdigit(): dropped["a port or a number"] += 1; continue
        take(host, bucket)
    for home, rank in tranco.items():
        if rank <= LINKED_ONLY and home not in homes and home.count(".") >= 1 and not home.replace(".", "").isdigit(): take(home, 0)
    sites.sort()
    if args.limit: sites = sites[:args.limit]

    # Value of a key: the row, then whether the site answers only to its whole name, then whether the key begins at a later word.
    labels = {label for _, _, _, subs, label, _ in sites if not subs}
    rows, keys, family, named, hushed = [], [], [], 0, 0
    for row, (_, _, host, subs, label, home) in enumerate(sites):
        short = bare(host)
        known = hand.get(short, []) + names.get(short, [])
        name = known[0] if known else ""
        if normal(name) == normal(label) and name.lower() == label: name = ""
        named += bool(name)
        # The host is written with a stroke before the site it is a part of: docs./google.com
        rows.append((host[:len(host) - len(home)] + "/" + home if host != home else host, name))
        family.append(home)
        hush = 2 if short in quiet or home in quiet else 0
        hushed += bool(hush)
        # Another name that is some other site's own name is not taken: "zeit" stays zeit.de though Vercel was called so.
        others = [alias for alias in known[1:] if normal(alias).replace(" ", "") not in labels or normal(alias).replace(" ", "") == label]
        # docs.google.com is "docs google" and, as people say it, "google docs".
        texts = {" ".join(subs + [label])} | ({" ".join([label] + subs)} if row < WIDE else set()) | set(known[:1] + others + hand.get(short, []))
        mine = {}
        for text in texts:
            for key, inner in keys_of(text):
                if (row < WIDE or not inner) and not (hush and inner) and len(key.encode()) <= MAX_KEY: mine[key] = min(inner, mine.get(key, 1))
        keys.extend((key.encode(), row << 2 | hush | inner) for key, inner in mine.items())
    missing = [host for host in hand if host not in seen]
    if missing and not args.limit: print("names/names.tsv: not in the index, so without effect:", ", ".join(sorted(missing)[:20]))
    keys.sort()

    # The best rows of the prefixes too common to look through.
    def worth(key, prefix, value):
        row = value >> 2
        return row << INNER if value & 1 else row >> EXACT if key == prefix else row
    counts = collections.Counter()
    for key, _ in keys:
        text = key.decode()
        for n in range(1, len(text) + 1): counts[text[:n]] += 1
    hot = {prefix: [] for prefix, count in counts.items() if count > HOT}
    del counts
    for key, value in keys:
        text = key.decode()
        for n in range(1, len(text) + 1):
            best = hot.get(text[:n])
            if best is None: break
            if value & 2 and n < len(text): continue  # only to its whole name
            best.append((worth(text, text[:n], value), value))
    hot_lines = []
    for prefix in sorted(hot, key=lambda p: p.encode()):
        chosen, rows_seen, families = [], set(), set()
        for _, value in sorted(hot[prefix]):
            row = value >> 2
            if row in rows_seen: continue
            # One row for a site and its parts, unless more than one word is typed ("google docs").
            if " " not in prefix and family[row] in families: continue
            rows_seen.add(row); families.add(family[row]); chosen.append(str(value))
            if len(chosen) == BEST: break
        hot_lines.append(prefix + "\t" + ",".join(chosen))
    raw = zlib.compressobj(9, zlib.DEFLATED, -15)
    hot_data = raw.compress(("\n".join(hot_lines) + "\n").encode()) + raw.flush()

    row_data, row_index = varblocks(rows, ROWS_PER_BLOCK, lambda some: "".join("%s\n%s\n" % pair for pair in some).encode())
    key_data, key_index = varblocks(keys, KEYS_PER_BLOCK, lambda some: b"".join(key + b"\t" + str(value).encode() + b"\n" for key, value in some))
    firsts = [keys[i][0] for i in range(0, len(keys), KEYS_PER_BLOCK)]
    first_index, at = [0], 0
    for first in firsts: at += len(first); first_index.append(at)
    first_data = b"".join(firsts)

    def table(numbers): return struct.pack("<%dI" % len(numbers), *numbers)
    sections = [table(row_index), row_data, table(key_index), table(first_index), first_data, key_data, hot_data]
    head_size = 4 + 4 * 7 + 4 * (len(sections) + 1)
    offsets, at = [], head_size
    for section in sections: offsets.append(at); at += len(section)
    offsets.append(at)
    head = b"BSI1" + struct.pack("<7I", 1, len(rows), len(keys), len(row_index) - 1, len(key_index) - 1, len(hot_lines), args.date) + table(offsets)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "wb") as out:
        out.write(head)
        for section in sections: out.write(section)

    size = os.path.getsize(args.out)
    print("%s: %d sites, %d with a name of their own, %d that answer only to their whole name, %d keys, %d ready prefixes" % (args.out, len(rows), named, hushed, len(keys), len(hot_lines)))
    print("  %.2f MB: rows %.2f, keys %.2f, first keys %.2f, ready %.2f" % (size / 1e6, len(row_data) / 1e6, len(key_data) / 1e6, (len(first_data) + 4 * len(first_index)) / 1e6, len(hot_data) / 1e6))
    print("  left out:", dict(dropped), "· %.0f s" % (time.time() - started))


main()
