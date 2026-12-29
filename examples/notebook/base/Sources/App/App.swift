import Notes
import Search

public func launch(query: String) -> [Note] {
    find(Store(), query: query)
}
