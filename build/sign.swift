import CryptoKit
import Foundation

// swift build/sign.swift <file>…     writes <file>.sig beside each: an Ed25519 signature, 64 bytes.
// The key is in SITE_INDEX_KEY, in base64. Without it nothing is signed, and that is said.
// swift build/sign.swift --new       prints a new key pair.

let arguments = Array(CommandLine.arguments.dropFirst())
if arguments == ["--new"] {
  let key = Curve25519.Signing.PrivateKey()
  print("private (keep it; SITE_INDEX_KEY):", key.rawRepresentation.base64EncodedString())
  print("public:", key.publicKey.rawRepresentation.base64EncodedString())
  exit(0)
}
guard let text = ProcessInfo.processInfo.environment["SITE_INDEX_KEY"], !text.isEmpty else {
  print("No key: the files are not signed.")
  exit(0)
}
guard let raw = Data(base64Encoded: text.trimmingCharacters(in: .whitespacesAndNewlines)), let key = try? Curve25519.Signing.PrivateKey(rawRepresentation: raw) else {
  print("SITE_INDEX_KEY is no key.")
  exit(1)
}
for path in arguments {
  let file = URL(fileURLWithPath: path)
  let signature = try key.signature(for: Data(contentsOf: file))
  try signature.write(to: file.appendingPathExtension("sig"))
  print("signed \(path) · public key \(key.publicKey.rawRepresentation.base64EncodedString())")
}
