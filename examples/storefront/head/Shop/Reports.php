<?php
namespace Shop;

use Shop\Catalog;
use Shop\Payments;
use Shop\Storefront;

class Reports
{
    public static function daily(string $token): array
    {
        $page = Storefront::checkoutPage([['pen', 1]], $token);
        return ['price' => Catalog::price('pen'), 'charge' => Payments::charge($page['cents'], $token)];
    }
}
