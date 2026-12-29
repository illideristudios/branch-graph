<?php
namespace Shop;

use Shop\Catalog;
use Shop\Checkout;

class Storefront
{
    public static function checkoutPage(array $lines): array
    {
        Catalog::price('pen');
        return Checkout::placeOrder($lines);
    }
}
