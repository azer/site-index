#!/bin/sh
# Downloads the public lists the index is built from, into data/.
set -e
cd "$(dirname "$0")/.."
mkdir -p data/blocked
agent="site-index-build/0.1"

# The Majestic Million: domains by how many others link to them. https://majestic.com/reports/majestic-million
curl -fsSL --retry 6 --retry-delay 30 --retry-all-errors -A "$agent" -o data/majestic.csv https://downloads.majestic.com/majestic_million.csv

# The Chrome UX Report's origins by rank bucket, as kept at github.com/zakird/crux-top-lists.
curl -fsSL --retry 6 --retry-delay 30 --retry-all-errors -A "$agent" -o data/crux.csv.gz https://raw.githubusercontent.com/zakird/crux-top-lists/main/data/global/current.csv.gz

# Where the name of a site ends and its suffix begins. https://publicsuffix.org
curl -fsSL --retry 6 --retry-delay 30 --retry-all-errors -A "$agent" -o data/psl.dat https://publicsuffix.org/list/public_suffix_list.dat

# Sites that are left out: adult, gambling, and those that did harm. https://github.com/blocklistproject/Lists
for list in porn gambling malware phishing scam fraud ransomware abuse; do
  curl -fsSL --retry 6 --retry-delay 30 --retry-all-errors -A "$agent" -o "data/blocked/$list.txt" "https://raw.githubusercontent.com/blocklistproject/Lists/master/alt-version/$list-nl.txt"
done

# Wikidata: the official website of things, their English names, what else they are called, and
# the names of the well-known ones in other languages. From QLever's copy of Wikidata, which
# answers each question at once.
ask() {
  curl -fsSL --retry 6 --retry-delay 30 --retry-all-errors -A "$agent" -H "Accept: text/tab-separated-values" --data-urlencode "query=$1" -o "$2" https://qlever.dev/api/wikidata
}
prefixes='PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wikibase: <http://wikiba.se/ontology#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> PREFIX skos: <http://www.w3.org/2004/02/skos/core#>'
ask "$prefixes SELECT ?item ?url ?label ?links WHERE { ?item wdt:P856 ?url . ?item wikibase:sitelinks ?links . ?item rdfs:label ?label . FILTER(LANG(?label) = \"en\") }" data/wikidata.tsv
sleep 20
ask "$prefixes SELECT ?item ?alias WHERE { ?item wdt:P856 ?url . ?item skos:altLabel ?alias . FILTER(LANG(?alias) = \"en\") }" data/wikidata-aliases.tsv
sleep 20
ask "$prefixes SELECT ?item ?label WHERE { ?item wdt:P856 ?url . ?item wikibase:sitelinks ?links . FILTER(?links >= 10) ?item rdfs:label ?label . FILTER(LANG(?label) IN (\"de\", \"fr\", \"es\", \"it\", \"pt\", \"nl\", \"tr\", \"pl\", \"sv\", \"ru\", \"ja\", \"zh\", \"ko\", \"ar\")) }" data/wikidata-languages.tsv

wc -l data/majestic.csv data/wikidata.tsv data/wikidata-aliases.tsv data/wikidata-languages.tsv data/blocked/*.txt
