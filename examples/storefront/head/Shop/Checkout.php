<?php
namespace Shop;

use Shop\Cart;
use Shop\Payments;

class Checkout
{
    public static function placeOrder(array $lines, string $token): array
    {
        $cents = Cart::total($lines);
        $receipt = Payments::charge($cents, $token);
        return ['cents' => $cents, 'status' => $receipt['status']];
    }
}
