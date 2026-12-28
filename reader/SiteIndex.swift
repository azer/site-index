import Compression
import Foundation

/// Reads a site index (FORMAT.md): which sites are called what someone types.
/// The file is mapped, not loaded; a lookup opens a few small blocks of it.
public final class SiteIndex {
  public struct Site: Equatable {
    public let host: String
    /// Its name where that is more than the host says, else empty.
    public let name: String
    /// About how many sites are better known: 0 for the best known.
    public let rank: Int
    /// What was typed is the whole of one of its names.
    public let isExact: Bool
    public var url: URL? { URL(string: "https://" + host) }
  }

  public let count: Int
  /// The day it was built, as 20261228.
  public let date: Int

  private let data: Data
  private let rowBlocks: Int, keyBlocks: Int
  /// Where each section begins: how well known, then for rows and for keys the
  /// block index, the first-key index, the first keys and the blocks, then the ready prefixes.
  private let at: [Int]
  private var hot: [String: [Int]] = [:]
  private static let perBlock = 64, step = 8, inner = 3, exact = 6, also = 4

  public init?(url: URL) {
    guard let data = try? Data(contentsOf: url, options: .alwaysMapped), data.count > 76, data.prefix(4) == Data("BSI2".utf8) else { return nil }
    self.data = data
    func number(_ at: Int) -> Int { Int(data.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: at, as: UInt32.self) }.littleEndian) }
    guard number(4) == 2 else { return nil }
    (count, rowBlocks, keyBlocks, date) = (number(8), number(16), number(20), number(28))
    at = (0..<11).map { number(32 + 4 * $0) }
    guard at == at.sorted(), at[10] == data.count, at[1] - at[0] >= count else { return nil }
    for line in SiteIndex.inflate(data, from: at[9], to: at[10], room: 4 << 20).split(separator: 10) {
      let parts = line.split(separator: 9)
      guard parts.count == 2 else { continue }
      hot[String(decoding: parts[0], as: UTF8.self)] = String(decoding: parts[1], as: UTF8.self).split(separator: ",").compactMap { Int($0) }
    }
  }

  /// The same as the builder's: lower case, no accents, letters and digits, single spaces.
  public static func normal(_ text: String) -> String {
    let plain = text.lowercased().decomposedStringWithCompatibilityMapping.unicodeScalars.filter { !$0.properties.isDiacritic || $0.isASCII }
    var words: [String] = [], word = ""
    for scalar in plain {
      if scalar.properties.isAlphabetic || scalar.properties.numericType != nil { word.unicodeScalars.append(scalar) } else if !word.isEmpty { words.append(word); word = "" }
    }
    if !word.isEmpty { words.append(word) }
    return words.joined(separator: " ")
  }

  /// The best known sites whose names begin with this, or have a word that does.
  public func sites(named text: String, limit: Int = 3) -> [Site] {
    let typed = SiteIndex.normal(text)
    guard typed.contains(" ") else { return sites(typed: typed, limit: limit) }
    // "stack overflow" is also stackoverflow: names of sites are often written as one word.
    let apart = sites(typed: typed, limit: limit), joined = sites(typed: typed.replacingOccurrences(of: " ", with: ""), limit: limit)
    var seen = Set<String>()
    let all = (apart.filter(\.isExact) + joined.filter(\.isExact) + (apart + joined).filter { !$0.isExact }.sorted { $0.rank < $1.rank })
    return Array(all.filter { seen.insert($0.host).inserted }.prefix(limit))
  }

  private typealias Blocks = [Int: [Substring]]

  private func sites(typed: String, limit: Int) -> [Site] {
    guard !typed.isEmpty, limit > 0 else { return [] }
    let prefix = Array(typed.utf8)
    var rows: Blocks = [:], values: [Int] = [], whole = Set<Int>()
    if let ready = hot[typed] {
      values = ready
      if let first = ready.first, first & 1 == 0, isName(typed, of: first >> 1, in: &rows) { whole.insert(first >> 1) }
    } else {
      var found: [(worth: Int, value: Int)] = []
      // Twice the class, plus one for a key that is not the row's own: of two as well known, the site named so comes first.
      func take(_ row: Int, isInner: Bool, isWhole: Bool, isOwn: Bool) {
        guard row < count else { return }
        if isWhole, !isInner { whole.insert(row) }
        let change = isInner ? SiteIndex.step * SiteIndex.inner : isWhole ? -SiteIndex.step * (isOwn ? SiteIndex.exact : SiteIndex.also) : 0
        found.append((2 * (Int(data[at[0] + row]) + change) + (isOwn ? 0 : 1), row << 1 | (isInner ? 1 : 0)))
      }
      // The rows themselves, by the words of their hosts.
      var block = firstBlock(for: prefix, index: at[2], keys: at[3], count: rowBlocks)
      scan: while block < rowBlocks {
        let lines = self.rows(block, in: &rows)
        for place in stride(from: 0, to: lines.count - 1, by: 2) {
          let key = SiteIndex.key(of: lines[place])
          if key.lexicographicallyPrecedes(prefix) { continue }
          guard key.starts(with: prefix) else { break scan }
          take(block * SiteIndex.perBlock + place / 2, isInner: false, isWhole: key.count == prefix.count, isOwn: true)
        }
        block += 1
      }
      // Their other names, and later words.
      block = firstBlock(for: prefix, index: at[6], keys: at[7], count: keyBlocks)
      scan: while block < keyBlocks {
        for line in SiteIndex.inflate(data, from: at[8] + number(at[5] + 4 * block), to: at[8] + number(at[5] + 4 * block + 4), room: 16 << 10).split(separator: 10) {
          guard let tab = line.lastIndex(of: 9) else { continue }
          let key = line[line.startIndex..<tab]
          if key.lexicographicallyPrecedes(prefix) { continue }
          guard key.starts(with: prefix) else { break scan }
          guard let value = Int(String(decoding: line[line.index(after: tab)...], as: UTF8.self)) else { continue }
          take(value >> 1, isInner: value & 1 == 1, isWhole: key.count == prefix.count, isOwn: false)
        }
        block += 1
      }
      found.sort { ($0.worth, $0.value) < ($1.worth, $1.value) }
      values = found.map(\.value)
    }
    // One row for a site and its parts, unless more than one word is typed ("google docs").
    let isOnePerSite = !typed.contains(" ")
    var seen = Set<Int>(), families = Set<String>(), found: [Site] = []
    for value in values where seen.insert(value >> 1).inserted {
      guard let (site, family) = site(value >> 1, isExact: found.isEmpty && whole.contains(value >> 1), in: &rows) else { continue }
      if isOnePerSite, !families.insert(family).inserted { continue }
      found.append(site)
      if found.count == limit { break }
    }
    return found
  }

  private func isName(_ typed: String, of row: Int, in blocks: inout Blocks) -> Bool {
    let lines = rows(row / SiteIndex.perBlock, in: &blocks), place = (row % SiteIndex.perBlock) * 2
    guard place + 1 < lines.count else { return false }
    return SiteIndex.key(of: lines[place]) == Array(typed.utf8) || SiteIndex.normal(String(lines[place + 1])) == typed
  }

  /// The words of a host as they are typed: "docs./google|com" is "docs google", "www./bbc|co.uk" is "bbc".
  private static func key(of line: Substring) -> [UInt8] {
    let name = line.prefix { $0 != "|" }
    let parts = name.split(separator: "/", maxSplits: 1, omittingEmptySubsequences: false)
    var labels: [Substring] = parts.count == 2 ? parts[0].split(separator: ".").filter { $0 != "www" } : []
    labels.append(parts.last ?? "")
    var key: [UInt8] = []
    for byte in labels.joined(separator: " ").utf8 {
      let isPart = (byte >= 97 && byte <= 122) || (byte >= 48 && byte <= 57)
      if isPart { key.append(byte) } else if key.last != 32, !key.isEmpty { key.append(32) }
    }
    if key.last == 32 { key.removeLast() }
    return key
  }

  private func number(_ at: Int) -> Int { Int(data.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: at, as: UInt32.self) }.littleEndian) }

  /// The last block whose first key is before the prefix: matches begin there or in the next.
  private func firstBlock(for prefix: [UInt8], index: Int, keys: Int, count: Int) -> Int {
    var (low, high) = (0, count)
    while low < high {
      let middle = (low + high) / 2
      let first = data[(keys + number(index + 4 * middle))..<(keys + number(index + 4 * middle + 4))]
      if first.lexicographicallyPrecedes(prefix) { low = middle + 1 } else { high = middle }
    }
    return max(0, low - 1)
  }

  /// The lines of a block of rows: a host and a name for each.
  private func rows(_ block: Int, in blocks: inout Blocks) -> [Substring] {
    if let lines = blocks[block] { return lines }
    guard block < rowBlocks else { return [] }
    let text = String(decoding: SiteIndex.inflate(data, from: at[4] + number(at[1] + 4 * block), to: at[4] + number(at[1] + 4 * block + 4), room: 32 << 10), as: UTF8.self)
    let lines = text.split(separator: "\n", omittingEmptySubsequences: false)
    blocks[block] = lines
    return lines
  }

  /// A site and the site it is a part of.
  private func site(_ row: Int, isExact: Bool, in blocks: inout Blocks) -> (Site, String)? {
    guard row < count else { return nil }
    let lines = rows(row / SiteIndex.perBlock, in: &blocks), place = (row % SiteIndex.perBlock) * 2
    guard place + 1 < lines.count else { return nil }
    let parts = lines[place].split(separator: "/", maxSplits: 1, omittingEmptySubsequences: false)
    let family = String(parts.last ?? "")
    let host = parts.joined().replacingOccurrences(of: "|", with: ".")
    let rank = Int(pow(2, Double(data[at[0] + row]) / Double(SiteIndex.step))) - 1
    return (Site(host: host, name: String(lines[place + 1]), rank: rank, isExact: isExact), family)
  }

  private static func inflate(_ data: Data, from: Int, to: Int, room: Int) -> Data {
    guard to > from else { return Data() }
    var size = room
    while true {
      var out = Data(count: size)
      let written = out.withUnsafeMutableBytes { target in
        data.withUnsafeBytes { source in
          compression_decode_buffer(target.bindMemory(to: UInt8.self).baseAddress!, size, source.bindMemory(to: UInt8.self).baseAddress! + from, to - from, nil, COMPRESSION_ZLIB)
        }
      }
      if written < size { out.count = written; return out }
      size *= 4
    }
  }
}
