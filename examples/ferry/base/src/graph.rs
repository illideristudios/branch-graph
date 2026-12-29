pub struct Node {
    pub id: String,
    pub label: String,
}

pub struct Edge {
    pub src: String,
    pub dst: String,
}

pub struct Graph {
    pub nodes: Vec<Node>,
    pub edges: Vec<Edge>,
}

impl Graph {
    pub fn new() -> Self {
        Self { nodes: Vec::new(), edges: Vec::new() }
    }

    pub fn add_node(&mut self, id: &str, label: &str) {
        self.nodes.push(Node { id: id.into(), label: label.into() });
    }
}
