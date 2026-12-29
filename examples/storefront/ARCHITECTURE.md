# Architecture

```import-rules
Shop.Storefront -> Shop.Checkout
Shop.Storefront -> Shop.Catalog
Shop.Checkout -> Shop.Cart
Shop.Checkout -> Shop.Payments
Shop.Cart -> Shop.Catalog
Shop.Cart -> Shop.Stock
Shop.Stock -> Shop.Catalog
Shop.Reports -> Shop.Payments
Shop.Reports -> Shop.Catalog
```
