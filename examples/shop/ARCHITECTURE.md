# Architecture

```import-rules
shop.web -> shop.checkout
shop.web -> shop.catalog
shop.checkout -> shop.cart
shop.checkout -> shop.payments
shop.cart -> shop.catalog
shop.cart -> shop.inventory
shop.admin -> shop.inventory
shop.inventory -> shop.catalog
shop.analytics -> shop.payments
shop.analytics -> shop.catalog
```
