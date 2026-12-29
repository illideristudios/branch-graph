# Architecture

```import-rules
ferry -> ferry.render
ferry.parse -> ferry.graph
ferry.render -> ferry.graph
ferry.render -> ferry.parse
ferry.render -> ferry.layout
ferry.layout -> ferry.graph
```
