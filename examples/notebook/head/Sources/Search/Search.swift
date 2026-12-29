import Notes
import Share
import Storage

public func find(_ store: Store, query: String) -> [Note] {
    store.notes.compactMap { id, body in
        body.contains(query) ? Note(id: id, body: body) : nil
    }
}

public func shareHits(_ store: Store, query: String) -> String {
    share(find(store, query: query))
}
