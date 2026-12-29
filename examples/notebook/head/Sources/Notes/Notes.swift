import Storage

public struct Note {
    public var id: String
    public var body: String
}

public func open(_ store: Store, id: String) -> Note? {
    store.notes[id].map { Note(id: id, body: $0) }
}
