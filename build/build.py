"""Builds the site index: one file that answers "which site is called this?".

  python3 build/build.py --out out/sites.bsi [--limit 50000] [--left-out out/left-out.txt]

Sources, in data/ (see build/fetch.sh): the Chrome UX Report's origins, the
Majestic Million, Wikidata's official websites, the public suffix list, lists
of sites that are left out, and the hand-kept files in names/. The format is
described in FORMAT.md.
"""
import argparse, collections, csv, glob, gzip, math, os, re, struct, sys, time, unicodedata, zlib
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
STEP = 8         # classes of popularity for each doubling of the rank
INNER = 3        # a match inside a name counts as a site this many doublings less popular
EXACT = 6        # and the whole name of its host as one so many doublings more popular
ALSO = 4         # the whole of another name of it a little less: hosts are sure, names are said
LINKED_ONLY = 300_000  # sites Chrome's list does not have are taken from so far down Majestic's
WIDE = 150_000   # only so many sites are found by a later word of their name too
KNOWN = 10       # a Wikidata entry in fewer languages than this names a site only when it is named as the host is
OPEN = {"com", "org", "net", "io", "ai", "app", "dev", "co"}  # a name under these is more often the one meant than under a country's

# Hosts that say what they are, where no list has them yet. A site wrongly left out is a small loss.
ADULT = re.compile(r"porn|xxx|hentai|xvideos|xnxx|xhamster|nudes?($|[^a-z])|escorts?($|[^a-z])|camgirl|livejasmin|chaturbate|onlyfans|fuck|(^|[^a-z])milfs?($|[^a-z])|milf(s|porn|tube)|bdsm($|[^a-z])|erotic|(^|[^a-z])sex|sex(tube|cam|video|chat|hd)|(live|free|hot|hd|teen)sex|(^|[^a-z])adult(s|e)?($|[^a-z])")
GAMBLING = re.compile(r"casino|kasino|cassino|poker|(^|[^a-z])slots?|slots?($|[^a-z])|slot(gacor|online)|togel|gacor|(^|[^a-z])judi($|[^a-z])|judi(online|bola|slot|qq)|(^|[^a-z])toto($|[^a-z])|toto\d|\dtoto|totoslot|jackpot|roulette|sportsbook|xbet|lotter|lotto|betting|gambl|bahis|bookmaker|tipico|(^|[^a-z])bets?($|[^a-z])|^bet\d|\dbet|[a-z]{2,}bet$|^bet(way|fair|sson|ano|mgm|rivers|us|online|king|win|boo|clic|ika|pawa|9ja|winner|sat|turkey)")
NOT_THOSE = re.compile(r"essex|sussex|middlesex|unisex|sexton|alphabet|tibet|sorbet|diabet|hebbet|timeslot|adultswim|adulteducation|adultlearning|adultcare|youngadult|sexoffender|sexualhealth|sexed($|[^a-z])|gambleaware|gamblingtherapy|gamblingcommission|gamblersanonymous|begambleaware")
# Lists of sites that did harm name many that are only large: they are believed for sites the web links to little.
HARM = {"malware", "phishing", "scam", "fraud", "ransomware", "abuse"}
TRUSTED = 100_000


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
        """news.ycombinator.com -> (["news"], "ycombinator", "com"); None when the host is a suffix itself."""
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


def read_hosts(path):
    """One host on a line, also in the form of a hosts file; # begins a remark."""
    hosts = set()
    if os.path.exists(path):
        for line in open(path, encoding="utf-8", errors="replace"):
            line = line.split("#")[0].strip().lower()
            if line: hosts.add(bare(line.split()[-1]))
    return hosts


def bare(host):
    return host[4:] if host.startswith("www.") else host


def literal(text):
    """"The \\"Times\\""@en -> The "Times"."""
    if not text.startswith('"'): return ""
    return text[1:text.rindex('"')].replace('\\"', '"').replace("\\\\", "\\").replace("\t", " ").strip()


def read_wikidata():
    """host -> the names of the best known thing whose official website is its front page: its English name first, then what else it is called, here and in other languages."""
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
    for name, least in (("wikidata-aliases.tsv", 3), ("wikidata-languages.tsv", 2)):
        path = os.path.join(DATA, name)
        if not os.path.exists(path): continue
        for line in open(path, encoding="utf-8"):
            item, _, other = line.rstrip("\n").partition("\t")
            host, other = owner.get(item), literal(other)
            if not host: continue
            plain = normal(other)
            # A short other name is a claim on a word many share ("mail", "x"): only what is long enough to be one's own.
            if len(plain) >= least and len(names[host]) < 10 and all(normal(known) != plain for known in names[host]): names[host].append(other)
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


def keys_of(text, joined=True):
    """Every way to begin typing this name: from its start, from each later word, and as one word."""
    words = normal(text).split()[:MAX_WORDS]
    if not words: return
    first = 1 if words[0] == "the" and len(words) > 1 else 0
    for i in range(len(words)):
        yield " ".join(words[i:]), 0 if i <= first else 1
    if joined and len(words) > 1: yield "".join(words[first:]), 0


def deflate(data):
    raw = zlib.compressobj(9, zlib.DEFLATED, -15)
    return raw.compress(data) + raw.flush()


def blocks(items, per, encode, first):
    """Deflated blocks of so many items each, where each starts, and the key each begins with."""
    data, offsets, at, firsts = [], [0], 0, []
    for i in range(0, len(items), per):
        block = deflate(encode(items[i:i + per]))
        data.append(block); at += len(block); offsets.append(at); firsts.append(first(items[i]))
    first_offsets, at = [0], 0
    for one in firsts: at += len(one); first_offsets.append(at)
    return offsets, first_offsets, b"".join(firsts), b"".join(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=0, help="only the first so many sites")
    parser.add_argument("--date", type=int, default=int(time.strftime("%Y%m%d")))
    parser.add_argument("--left-out", help="write here which well-known sites were left out, and why")
    args = parser.parse_args()
    started = time.time()

    suffixes, linked = Suffixes(os.path.join(DATA, "psl.dat")), read_linked()
    names, hand = read_wikidata(), read_hand()
    allowed = read_hosts(os.path.join(NAMES, "allowed.txt"))
    lists = {os.path.basename(path)[:-4]: read_hosts(path) for path in sorted(glob.glob(os.path.join(DATA, "blocked", "*.txt")))}
    lists["by hand"] = read_hosts(os.path.join(NAMES, "blocked.txt"))

    def why_not(short, home, words):
        """Why a site is left out, or nothing."""
        if short in allowed or home in allowed: return None
        for name, hosts in lists.items():
            if name in HARM and linked.get(home, TRUSTED + 1) <= TRUSTED: continue
            if short in hosts or home in hosts: return name
        if NOT_THOSE.search(words): return None
        if ADULT.search(words): return "its name: adult"
        if GAMBLING.search(words): return "its name: gambling"
        return None

    # Which sites: where people go with Chrome (CrUX), and what the web links to most (Majestic).
    # In which order: by both together. A site only one of them knows stands far behind one both do.
    def place(bucket, rank): return math.log(bucket or 3_000_000) + 1.5 * math.log(rank or 3_000_000)
    sites, seen, homes, dropped, left = {}, set(), set(), collections.Counter(), []
    def take(host, bucket):
        short = bare(host)
        if short in seen: dropped["twice"] += 1; return
        parts = suffixes.split(short)
        if parts is None: dropped["only a suffix"] += 1; return
        subs, label, suffix = parts
        home = label + "." + suffix
        score = place(bucket, linked.get(home))
        why = why_not(short, home, " ".join(subs + [label]))
        if why:
            dropped[why] += 1; left.append((score, short, why)); return
        seen.add(short)
        if not subs: homes.add(home)
        # A part of a site (docs.google.com) comes after whole sites. A name under .com, or one Wikidata
        # knows the owner of, is more often the one meant.
        score += (3 if subs else 0) - (0.7 if suffix in OPEN else 0) - (1 if short in names else 0)
        sites[short] = [score, host, subs, label, suffix, home]
    for origin, bucket in read_crux():
        if not origin.startswith("https://"): dropped["not https"] += 1; continue
        host = origin[8:].lower()
        if ":" in host or host.replace(".", "").isdigit(): dropped["a port or a number"] += 1; continue
        take(host, bucket)
    for home, rank in linked.items():
        if rank <= LINKED_ONLY and home not in homes and home.count(".") >= 1 and not home.replace(".", "").isdigit(): take(home, 0)
    # A site stands before its parts, however much more one of them is visited: "wikipedia" is wikipedia.org.
    for site in sites.values():
        if site[2] and site[5] in sites and sites[site[5]][0] >= site[0]: sites[site[5]][0] = site[0] - 0.001
    ranked = sorted(sites.values(), key=lambda site: (site[0], len(site[1])))
    if args.limit: ranked = ranked[:args.limit]

    # A row is a site. Rows are in the order of their own key, the words of the host: so a row is found
    # by its name with no key stored for it. How well known it is, is a number beside it.
    made = []
    for rank, (_, host, subs, label, suffix, home) in enumerate(ranked):
        words = [sub for sub in subs if sub != "www"] + [label]
        own = normal(" ".join(words))
        if not own or len(own.encode()) > MAX_KEY: dropped["no name to type"] += 1; continue
        short = bare(host)
        line = (".".join(subs) + "./" if subs else ("www./" if host.startswith("www.") else "")) + label + "|" + suffix
        made.append((own.encode(), rank, line, short, words, home))
    made.sort(key=lambda one: (one[0], one[1]))

    labels = {one[4][-1] for one in made if len(one[4]) == 1}
    rows, classes, family, keys, named = [], bytearray(), [], [], 0
    for row, (own, rank, line, short, words, home) in enumerate(made):
        known = hand.get(short, []) + names.get(short, [])
        name = known[0] if known else ""
        if name.lower() == words[-1] and len(words) == 1: name = ""
        named += bool(name)
        rows.append((own, line, name))
        classes.append(min(255, round(STEP * math.log2(rank + 1))))
        family.append(home)
        wide = rank < WIDE
        # Another name that is some other site's own name is not taken: "zeit" stays zeit.de though Vercel was called so.
        others = [other for other in known[1:] if normal(other).replace(" ", "") not in labels or normal(other).replace(" ", "") == words[-1]]
        # docs.google.com is "docs google" and, as people say it, "google docs".
        # The words of a host with parts are not said as one word: "docsgoogle" is nobody's name.
        texts = [(" ".join(words), len(words) == 1)] + ([(" ".join(words[-1:] + words[:-1]), False)] if wide and len(words) > 1 else []) + [(text, True) for text in known[:1] + others + hand.get(short, [])]
        mine = {}
        for text, joined in texts:
            for key, inner in keys_of(text, joined):
                if (wide or not inner) and len(key.encode()) <= MAX_KEY: mine[key] = min(inner, mine.get(key, 1))
        mine.pop(own.decode(), None)  # the row itself says this one
        keys.extend((key.encode(), row << 1 | inner) for key, inner in mine.items())
    missing = [host for host in hand if host not in sites]
    if missing and not args.limit: print("names/names.tsv: not in the index, so without effect:", ", ".join(sorted(missing)[:20]))
    keys.sort()

    # The best rows of the prefixes too common to look through.
    # Twice the class, plus one for a key that is not the row's own: of two as well known, the site named so comes first.
    def worth(key, prefix, value, own):
        change = STEP * INNER if value & 1 else -STEP * (EXACT if own else ALSO) if key == prefix else 0
        return 2 * (classes[value >> 1] + change) + (0 if own else 1)
    def every():
        for row, (own, _, _) in enumerate(rows): yield own.decode(), row << 1, True
        for key, value in keys: yield key.decode(), value, False
    counts = collections.Counter()
    for text, _, _ in every():
        for n in range(1, len(text) + 1): counts[text[:n]] += 1
    hot = {prefix: [] for prefix, count in counts.items() if count > HOT}
    del counts
    for text, value, own in every():
        for n in range(1, len(text) + 1):
            best = hot.get(text[:n])
            if best is None: break
            best.append((worth(text, text[:n], value, own), value))
    hot_lines = []
    for prefix in sorted(hot, key=lambda p: p.encode()):
        chosen, rows_seen, families = [], set(), set()
        for _, value in sorted(hot[prefix]):
            row = value >> 1
            if row in rows_seen: continue
            # One row for a site and its parts, unless more than one word is typed ("google docs").
            if " " not in prefix and family[row] in families: continue
            rows_seen.add(row); families.add(family[row]); chosen.append(str(value))
            if len(chosen) == BEST: break
        hot_lines.append(prefix + "\t" + ",".join(chosen))
    hot_data = deflate(("\n".join(hot_lines) + "\n").encode())

    row_index, row_first_index, row_first, row_data = blocks(rows, ROWS_PER_BLOCK, lambda some: "".join("%s\n%s\n" % (line, name) for _, line, name in some).encode(), lambda one: one[0])
    key_index, key_first_index, key_first, key_data = blocks(keys, KEYS_PER_BLOCK, lambda some: b"".join(key + b"\t" + str(value).encode() + b"\n" for key, value in some), lambda one: one[0])

    def table(numbers): return struct.pack("<%dI" % len(numbers), *numbers)
    padded = bytes(classes) + b"\0" * (-len(classes) % 4)
    sections = [padded, table(row_index), table(row_first_index), row_first, row_data, table(key_index), table(key_first_index), key_first, key_data, hot_data]
    head_size = 4 + 4 * 7 + 4 * (len(sections) + 1)
    offsets, at = [], head_size
    for section in sections: offsets.append(at); at += len(section)
    offsets.append(at)
    head = b"BSI2" + struct.pack("<7I", 2, len(rows), len(keys), len(row_index) - 1, len(key_index) - 1, len(hot_lines), args.date) + table(offsets)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "wb") as out:
        out.write(head)
        for section in sections: out.write(section)

    size = os.path.getsize(args.out)
    print("%s: %d sites, %d with a name of their own, %d more keys, %d ready prefixes" % (args.out, len(rows), named, len(keys), len(hot_lines)))
    print("  %.2f MB: rows %.2f, how well known %.2f, keys %.2f, first keys %.2f, ready %.2f" % (size / 1e6, len(row_data) / 1e6, len(padded) / 1e6, len(key_data) / 1e6, (len(row_first) + len(key_first) + 4 * (len(row_first_index) + len(key_first_index))) / 1e6, len(hot_data) / 1e6))
    print("  left out:", dict(dropped), "· %.0f s" % (time.time() - started))
    if args.left_out:
        left.sort()
        with open(args.left_out, "w") as out:
            for _, short, why in left[:3000]: out.write("%s\t%s\n" % (short, why))


main()
