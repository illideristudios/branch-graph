use crate::graph::Graph;
use crate::layout::BOX;

pub fn parse(source: &str) -> Graph {
    let mut graph = Graph::new();
    for line in source.lines() {
        if let Some((id, label)) = line.split_once(':') {
            let clipped = if label.len() > BOX { &label[..BOX] } else { label };
            graph.add_node(id.trim(), clipped.trim());
        }
    }
    graph
}
