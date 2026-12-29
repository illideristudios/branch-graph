import Notes
import Search
import Share

public func launch(query: String) -> [Note] {
    find(Store(), query: query)
}

public func shareOpen(query: String) -> String {
    share(launch(query: query))
}
