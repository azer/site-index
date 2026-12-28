import Compression
import Foundation

/// Reads a site index (FORMAT.md): which sites are called what someone types.
/// The file is mapped, not loaded; a lookup opens a few small blocks of it.
public final class SiteIndex {
  public struct Site: Equatable {
    public let host: String
    /// Its name where that is more than the host says, else empty.
    public let name: String
    /// 0 is the most visited site.
    public let rank: Int
    /// What was typed is the whole of one of its names.
    public let isExact: Bool
    public var url: URL? { URL(string: "https://" + host) }
  }

  public let count: Int
  /// The day it was built, as 20261228.
  public let date: Int

  private let data: Data
  private let keyCount: Int, rowBlocks: Int, keyBlocks: Int
  private let rowIndex: Int, rowData: Int, keyIndex: Int, firstIndex: Int, firstData: Int, keyData: Int, hotData: Int, end: Int
  private var hot: [String: [Int]] = [:]
  private static let rowsPerBlock = 64, inner = 3, exact = 6

  public init?(url: URL) {
    guard let data = try? Data(contentsOf: url, options: .alwaysMapped), data.count > 64, data.prefix(4) == Data("BSI1".utf8) else { return nil }
    self.data = data
    func number(_ at: Int) -> Int { Int(data.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: at, as: UInt32.self) }.littleEndian) }
    guard number(4) == 1 else { return nil }
    (count, keyCount, rowBlocks, keyBlocks, date) = (number(8), number(12), number(16), number(20), number(28))
    let offsets = (0..<8).map { number(32 + 4 * $0) }
    guard offsets == offsets.sorted(), offsets[7] == data.count else { return nil }
    (rowIndex, rowData, keyIndex, firstIndex, keyData, hotData, end) = (offsets[0], offsets[1], offsets[2], offsets[3], offsets[5], offsets[6], offsets[7])
    firstData = offsets[4]
    for line in SiteIndex.inflate(data, from: hotData, to: end, room: 4 << 20).split(separator: 10) {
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

  private func sites(typed: String, limit: Int) -> [Site] {
    guard !typed.isEmpty, limit > 0 else { return [] }
    let prefix = Array(typed.utf8)
    // One row for a site and its parts, unless more than one word is typed ("google docs").
    let isOnePerSite = !typed.contains(" ")
    var values: [(worth: Int, value: Int)] = [], whole = Set<Int>()
    if let ready = hot[typed] {
      values = ready.enumerated().map { ($0.offset, $0.element) }
      if let first = ready.first, first & 1 == 0, isName(typed, of: first) { whole.insert(first >> 2) }
    } else {
      var block = firstBlock(for: prefix)
      scan: while block < keyBlocks {
        for line in keys(in: block).split(separator: 10) {
          guard let tab = line.lastIndex(of: 9) else { continue }
          let key = line[line.startIndex..<tab]
          if key.lexicographicallyPrecedes(prefix) { continue }
          guard key.starts(with: prefix) else { break scan }
          guard let value = Int(String(decoding: line[line.index(after: tab)...], as: UTF8.self)) else { continue }
          let row = value >> 2, isInner = value & 1 == 1, isWhole = key.count == prefix.count
          if value & 2 == 2, !isWhole { continue } // answers only to its whole name
          if !isInner && isWhole { whole.insert(row) }
          values.append((isInner ? row << SiteIndex.inner : isWhole ? row >> SiteIndex.exact : row, value))
        }
        block += 1
      }
      values.sort { ($0.worth, $0.value) < ($1.worth, $1.value) }
    }
    var seen = Set<Int>(), families = Set<String>(), found: [Site] = [], blocks: [Int: [Substring]] = [:]
    for one in values where seen.insert(one.value >> 2).inserted {
      guard let (site, family) = site(one.value >> 2, isExact: found.isEmpty && whole.contains(one.value >> 2), blocks: &blocks) else { continue }
      if isOnePerSite, !families.insert(family).inserted { continue }
      found.append(site)
      if found.count == limit { break }
    }
    return found
  }

  private func isName(_ typed: String, of value: Int) -> Bool {
    var blocks: [Int: [Substring]] = [:]
    guard let (site, _) = site(value >> 2, isExact: false, blocks: &blocks) else { return false }
    let label = site.host.hasPrefix("www.") ? String(site.host.dropFirst(4)) : site.host
    return SiteIndex.normal(site.name) == typed || SiteIndex.normal(String(label.split(separator: ".").first ?? "")) == typed
  }

  private func number(_ at: Int) -> Int { Int(data.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: at, as: UInt32.self) }.littleEndian) }

  /// The last block whose first key is not after the prefix: matches begin there or in the next.
  private func firstBlock(for prefix: [UInt8]) -> Int {
    var (low, high) = (0, keyBlocks)
    while low < high {
      let middle = (low + high) / 2
      let first = data[(firstData + number(firstIndex + 4 * middle))..<(firstData + number(firstIndex + 4 * middle + 4))]
      if first.lexicographicallyPrecedes(prefix) { low = middle + 1 } else { high = middle }
    }
    return max(0, low - 1)
  }

  private func keys(in block: Int) -> Data {
    SiteIndex.inflate(data, from: keyData + number(keyIndex + 4 * block), to: keyData + number(keyIndex + 4 * block + 4), room: 16 << 10)
  }

  /// A site and the site it is a part of.
  private func site(_ row: Int, isExact: Bool, blocks: inout [Int: [Substring]]) -> (Site, String)? {
    let block = row / SiteIndex.rowsPerBlock
    guard row < count else { return nil }
    if blocks[block] == nil {
      let text = String(decoding: SiteIndex.inflate(data, from: rowData + number(rowIndex + 4 * block), to: rowData + number(rowIndex + 4 * block + 4), room: 32 << 10), as: UTF8.self)
      blocks[block] = text.split(separator: "\n", omittingEmptySubsequences: false)
    }
    let at = (row % SiteIndex.rowsPerBlock) * 2
    guard let lines = blocks[block], at + 1 < lines.count else { return nil }
    let parts = lines[at].split(separator: "/", maxSplits: 1, omittingEmptySubsequences: false)
    let family = String(parts.last ?? "")
    return (Site(host: parts.joined(), name: String(lines[at + 1]), rank: row, isExact: isExact), family)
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
