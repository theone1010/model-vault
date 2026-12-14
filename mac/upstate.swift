// upstate: report a cloud-synced file's upload state without touching the file.
// Works for any macOS File Provider (Google Drive for desktop, iCloud Drive, ...).
// Build:  swiftc -O -o upstate upstate.swift
// Prints uploaded | uploading | pending ; exit code 0 only when uploaded.
import Foundation
let u = URL(fileURLWithPath: CommandLine.arguments[1])
let v = try? u.resourceValues(forKeys: [.ubiquitousItemIsUploadedKey, .ubiquitousItemIsUploadingKey])
if v?.ubiquitousItemIsUploaded == true { print("uploaded"); exit(0) }
if v?.ubiquitousItemIsUploading == true { print("uploading"); exit(2) }
print("pending"); exit(3)
