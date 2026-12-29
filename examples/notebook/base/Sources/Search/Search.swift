import Notes
import Storage

public func find(_ store: Store, query: String) -> [Note] {
    store.notes.compactMap { id, body in
        body.contains(query) ? Note(id: id, body: body) : nil
    }
}
