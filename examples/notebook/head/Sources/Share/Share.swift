import Notes

public func share(_ notes: [Note]) -> String {
    notes.map(\.body).joined(separator: "\n")
}
