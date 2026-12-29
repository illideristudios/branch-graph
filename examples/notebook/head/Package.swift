// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "Notebook",
    targets: [
        .target(name: "Storage"),
        .target(name: "Notes", dependencies: ["Storage"]),
        .target(name: "Search", dependencies: ["Notes", "Storage", "Share"]),
        .target(name: "Share", dependencies: ["Notes"]),
        .target(name: "App", dependencies: ["Notes", "Search", "Share"]),
    ]
)
