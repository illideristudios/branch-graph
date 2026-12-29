public struct Store {
    public var notes: [String: String] = [:]

    public init() {}

    public mutating func put(_ id: String, _ body: String) {
        notes[id] = body
    }
}
