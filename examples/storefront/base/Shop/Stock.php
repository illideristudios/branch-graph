<?php
namespace Shop;

use Shop\Catalog;

class Stock
{
    public static function available(string $sku): int
    {
        Catalog::price($sku);
        return 8;
    }
}
