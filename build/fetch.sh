#!/bin/sh
# Downloads the public lists the index is built from, into data/.
set -e
cd "$(dirname "$0")/.."
mkdir -p data/blocked
agent="site-index-build/0.1"

# Tranco: a ranking of domains, merged from several and hardened against manipulation. https://tranco-list.eu
curl -fsSL -A "$agent" -o data/tranco.zip https://tranco-list.eu/top-1m.csv.zip
unzip -o -q data/tranco.zip -d data

# The Chrome UX Report's origins by rank bucket, as kept at github.com/zakird/crux-top-lists.
curl -fsSL -A "$agent" -o data/crux.csv.gz https://raw.githubusercontent.com/zakird/crux-top-lists/main/data/global/current.csv.gz

# Where the name of a site ends and its suffix begins. https://publicsuffix.org
curl -fsSL -A "$agent" -o data/psl.dat https://publicsuffix.org/list/public_suffix_list.dat

# Phishing sites, to leave out. https://phishing.army
curl -fsSL -A "$agent" -o data/blocked/phishing-army.txt https://phishing.army/download/phishing_army_blocklist.txt

# Wikidata: the official website of things, with their English names and what else they are called.
# From QLever's copy of Wikidata, which answers the whole question at once.
ask() {
  curl -fsSL -A "$agent" -H "Accept: text/tab-separated-values" --data-urlencode "query=$1" -o "$2" https://qlever.dev/api/wikidata
}
ask 'PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wikibase: <http://wikiba.se/ontology#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
SELECT ?item ?url ?label ?links WHERE { ?item wdt:P856 ?url . ?item wikibase:sitelinks ?links . ?item rdfs:label ?label . FILTER(LANG(?label) = "en") }' data/wikidata.tsv
ask 'PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?item ?alias WHERE { ?item wdt:P856 ?url . ?item skos:altLabel ?alias . FILTER(LANG(?alias) = "en") }' data/wikidata-aliases.tsv

wc -l data/top-1m.csv data/wikidata.tsv data/wikidata-aliases.tsv
