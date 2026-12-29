use crate::graph::Graph;
use crate::parse::parse;

pub fn draw(source: &str) -> String {
    let graph = parse(source);
    graph
        .nodes
        .iter()
        .map(|n| format!("{}[{}]", n.id, n.label))
        .collect::<Vec<_>>()
        .join("\n")
}

pub fn node_count(graph: &Graph) -> usize {
    graph.nodes.len()
}
