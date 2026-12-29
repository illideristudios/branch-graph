use crate::graph::Graph;
use crate::layout::place;
use crate::parse::parse;

pub fn draw(source: &str) -> String {
    let graph = parse(source);
    let placed = place(&graph);
    placed
        .iter()
        .map(|(id, x, y)| format!("{id}@{x},{y}"))
        .collect::<Vec<_>>()
        .join("\n")
}

pub fn node_count(graph: &Graph) -> usize {
    graph.nodes.len()
}
