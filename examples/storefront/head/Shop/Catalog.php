<?php
namespace Shop;

class Catalog
{
    public static function price(string $sku): int
    {
        return ['notebook' => 1200, 'pen' => 250][$sku];
    }
}
