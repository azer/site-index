import Foundation

// site-index <file> find <words…>      the sites of that name
// site-index <file> check <tests.tsv>  how many of the names lead to their site
// site-index <file> none <never.tsv>  that what must not be there is not
// site-index <file> time               how long a lookup takes

let arguments = CommandLine.arguments
guard arguments.count >= 3, let index = SiteIndex(url: URL(fileURLWithPath: arguments[1])) else {
  print("usage: site-index <file> find <words…> | check <tests.tsv> | time")
  exit(2)
}
func host(_ site: SiteIndex.Site) -> String { site.host.hasPrefix("www.") ? String(site.host.dropFirst(4)) : site.host }

switch arguments[2] {
case "find":
  for site in index.sites(named: arguments.dropFirst(3).joined(separator: " "), limit: 8) {
    print("\(site.rank)\t\(site.host)\t\(site.name)\(site.isExact ? "\t(the whole name)" : "")")
  }
case "check":
  let lines = try! String(contentsOfFile: arguments[3], encoding: .utf8).split(separator: "\n").filter { !$0.hasPrefix("#") }
  var (whole, half, wrong, misses) = (0, 0, 0, [String]())
  for line in lines {
    let parts = line.split(separator: "\t").map(String.init)
    guard parts.count == 2 else { continue }
    let (name, wanted) = (parts[0], parts[1])
    let found = index.sites(named: name)
    if found.first.map(host) == wanted { whole += 1 } else {
      misses.append("\(name) -> \(found.first.map(host) ?? "nothing"), wanted \(wanted)")
      if found.first?.isExact == true { wrong += 1 }
    }
    if index.sites(named: String(name.prefix(max(2, (name.count + 1) / 2)))).contains(where: { host($0) == wanted }) { half += 1 }
  }
  let all = lines.count
  print("\(all) names · typed whole, the site is first: \(whole) (\(whole * 100 / all) %) · typed half, it is among three: \(half) (\(half * 100 / all) %) · another site claims the whole name: \(wrong)")
  misses.forEach { print("  " + $0) }
  if arguments.count > 4, let least = Int(arguments[4]), whole * 100 / all < least { exit(1) }
case "none":
  // What is typed, a tab, and a word that no host among its rows may contain.
  var bad: [String] = []
  for line in try! String(contentsOfFile: arguments[3], encoding: .utf8).split(separator: "\n") where !line.hasPrefix("#") {
    let parts = line.split(separator: "\t").map(String.init)
    guard parts.count == 2 else { continue }
    for site in index.sites(named: parts[0], limit: 8) where site.host.contains(parts[1]) { bad.append("\(parts[0]) -> \(site.host)") }
  }
  print(bad.isEmpty ? "none of the sites that must not be there is there" : "THERE, AND MUST NOT BE: " + bad.joined(separator: ", "))
  if !bad.isEmpty { exit(1) }
case "time":
  let words = ["g", "go", "git", "github", "new york", "hacker news", "amaz", "wikipedia", "zzz", "the", "b", "bank of", "you", "x", "stack overflow", "reddit", "net", "a", "s", "open"]
  var times: [Double] = []
  for _ in 0..<50 { for word in words { let start = DispatchTime.now().uptimeNanoseconds; _ = index.sites(named: word); times.append(Double(DispatchTime.now().uptimeNanoseconds - start) / 1e6) } }
  times.sort()
  print(String(format: "%d sites of %d · a lookup takes %.3f ms in the middle, %.3f ms at the 99th of 100, %.3f ms at worst", index.count, index.date, times[times.count / 2], times[times.count * 99 / 100], times.last!))
default: exit(2)
}
