<?php
namespace Shop;

use Shop\Catalog;
use Shop\Stock;

class Cart
{
    public static function total(array $lines): int
    {
        $sum = 0;
        foreach ($lines as [$sku, $n]) {
            Stock::available($sku);
            $sum += Catalog::price($sku) * $n;
        }
        return $sum;
    }
}
