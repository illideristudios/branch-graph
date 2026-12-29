<?php
namespace Shop;

use Shop\Cart;

class Checkout
{
    public static function placeOrder(array $lines): array
    {
        return ['cents' => Cart::total($lines), 'status' => 'unpaid'];
    }
}
