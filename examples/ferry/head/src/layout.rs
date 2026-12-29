use crate::graph::Graph;

pub const BOX: usize = 24;

pub fn place(graph: &Graph) -> Vec<(String, i32, i32)> {
    graph
        .nodes
        .iter()
        .enumerate()
        .map(|(i, n)| (n.id.clone(), (i as i32) * 80, 0))
        .collect()
}
