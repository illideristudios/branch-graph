use crate::graph::Graph;

pub fn parse(source: &str) -> Graph {
    let mut graph = Graph::new();
    for line in source.lines() {
        if let Some((id, label)) = line.split_once(':') {
            graph.add_node(id.trim(), label.trim());
        }
    }
    graph
}
