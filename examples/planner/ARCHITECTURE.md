# Architecture

```import-rules
app -> board
app -> store
app -> sync
board -> format
board -> store
store -> api
sync -> api
sync -> store
api -> api.client
```
